"""
Upload running workouts to Garmin Connect from YAML definitions.

Usage:
    python upload_workout.py                     # load all workouts/*.yaml files
    python upload_workout.py workouts/week4.yaml # load a specific file
    python upload_workout.py file1.yaml file2.yaml

First run will prompt for credentials and save tokens to .garminconnect/.
Subsequent runs reuse the saved tokens.
"""

import argparse
import getpass
import re
import sys
from datetime import date
from pathlib import Path

import yaml
from garminconnect import Garmin
from garminconnect.workout import (
    ConditionType,
    ExecutableStep,
    RepeatGroup,
    RunningWorkout,
    StepType,
    TargetType,
    WorkoutSegment,
)

TOKEN_DIR = Path(".garminconnect").expanduser()
WORKOUTS_DIR = Path("workouts")

# ============================================================
# Garmin Connect authentication
# ============================================================


def login() -> Garmin:
    """Login to Garmin Connect, reusing saved tokens if available."""
    token_file = TOKEN_DIR / "oauth1_token.json"

    if token_file.exists():
        print("Found saved tokens, attempting to resume session...")
        client = Garmin()
        client.login(str(TOKEN_DIR))
        print("Logged in successfully (from saved tokens).")
        return client

    print("No saved tokens found. Please enter your Garmin Connect credentials.")
    email = input("Email: ")
    password = getpass.getpass("Password: ")

    client = Garmin(email, password)
    client.login()
    client.garth.dump(str(TOKEN_DIR))
    print(f"Logged in successfully. Tokens saved to {TOKEN_DIR}")
    return client


def schedule_workout(client: Garmin, workout_id: int | str, date_str: str) -> dict:
    """Schedule a workout on a specific date in the Garmin calendar.

    Args:
        client: Authenticated Garmin instance.
        workout_id: The workout ID returned by upload_workout().
        date_str: Date in YYYY-MM-DD format.
    """
    url = f"/workout-service/schedule/{workout_id}"
    return client.garth.post(
        "connectapi", url, json={"date": date_str}, api=True
    ).json()


# ============================================================
# Value parsers (duration, distance, pace)
# ============================================================

_DURATION_RE = re.compile(r"^(?:(\d+)h)?(?:(\d+)min)?(?:(\d+)s)?$")


def parse_duration(value: str) -> float:
    """Parse a duration string into seconds.

    Supported formats: 15s, 15min, 1min30s, 1h, 1h30min
    """
    value = value.strip()
    m = _DURATION_RE.match(value)
    if not m or not any(m.groups()):
        raise ValueError(
            f"Invalid duration: '{value}'. Use formats like 15s, 15min, 1min30s, 1h, 1h30min"
        )
    hours = int(m.group(1) or 0)
    minutes = int(m.group(2) or 0)
    seconds = int(m.group(3) or 0)
    return float(hours * 3600 + minutes * 60 + seconds)


_DISTANCE_RE = re.compile(r"^(\d+(?:\.\d+)?)(m|km)$")


def parse_distance(value: str) -> float:
    """Parse a distance string into meters.

    Supported formats: 400m, 1km, 4.5km
    """
    value = value.strip()
    m = _DISTANCE_RE.match(value)
    if not m:
        raise ValueError(
            f"Invalid distance: '{value}'. Use formats like 400m, 1km, 4.5km"
        )
    num = float(m.group(1))
    unit = m.group(2)
    return num * 1000 if unit == "km" else num


def _is_distance(value: str) -> bool:
    """Check if a value string represents a distance (vs a duration)."""
    return bool(_DISTANCE_RE.match(value.strip()))


def pace_to_ms(minutes: int, seconds: int) -> float:
    """Convert min:sec/km pace to m/s."""
    return 1000 / (minutes * 60 + seconds)


_PACE_RE = re.compile(r"^(\d+):(\d{2})$")
_PACE_RANGE_RE = re.compile(r"^(\d+):(\d{2})-(\d+):(\d{2})$")

PACE_RANGE_SECONDS = 10  # +/- seconds for auto pace range


def parse_pace(value: str) -> tuple[float, float]:
    """Parse a pace string into (fast_ms, slow_ms).

    Formats:
        5:25      -> auto range +/-10s -> fast=5:15, slow=5:35
        3:40-4:30 -> explicit range
    """
    value = value.strip()

    # Explicit range: 3:40-4:30
    m = _PACE_RANGE_RE.match(value)
    if m:
        fast_min, fast_sec = int(m.group(1)), int(m.group(2))
        slow_min, slow_sec = int(m.group(3)), int(m.group(4))
        return pace_to_ms(fast_min, fast_sec), pace_to_ms(slow_min, slow_sec)

    # Single pace: 5:25 -> auto +/-10s range
    m = _PACE_RE.match(value)
    if m:
        mins, secs = int(m.group(1)), int(m.group(2))
        total = mins * 60 + secs
        fast_total = total - PACE_RANGE_SECONDS
        slow_total = total + PACE_RANGE_SECONDS
        return pace_to_ms(fast_total // 60, fast_total % 60), pace_to_ms(
            slow_total // 60, slow_total % 60
        )

    raise ValueError(f"Invalid pace: '{value}'. Use formats like 5:25 or 3:40-4:30")


# ============================================================
# Garmin step builders (returning typed Pydantic models)
# ============================================================

_NO_TARGET = {
    "workoutTargetTypeId": TargetType.NO_TARGET,
    "workoutTargetTypeKey": "no.target",
    "displayOrder": 1,
}

_PACE_TARGET = {
    "workoutTargetTypeId": TargetType.OPEN,
    "workoutTargetTypeKey": "pace.zone",
    "displayOrder": 6,
}


def _make_step_type(step_type_id: int, step_type_key: str) -> dict:
    return {
        "stepTypeId": step_type_id,
        "stepTypeKey": step_type_key,
        "displayOrder": step_type_id,
    }


def _make_end_condition(condition_id: int, condition_key: str) -> dict:
    displayable = condition_key in ("time", "distance")
    return {
        "conditionTypeId": condition_id,
        "conditionTypeKey": condition_key,
        "displayOrder": condition_id,
        "displayable": displayable,
    }


def make_warmup_step(step_order: int, seconds: float) -> ExecutableStep:
    return ExecutableStep(
        stepOrder=step_order,
        stepType=_make_step_type(StepType.WARMUP, "warmup"),
        endCondition=_make_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_cooldown_step(step_order: int, seconds: float) -> ExecutableStep:
    return ExecutableStep(
        stepOrder=step_order,
        stepType=_make_step_type(StepType.COOLDOWN, "cooldown"),
        endCondition=_make_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_interval_step(
    step_order: int,
    child_step_id: int | None,
    *,
    distance_m: float | None = None,
    time_sec: float | None = None,
    pace_fast_ms: float | None = None,
    pace_slow_ms: float | None = None,
    description: str | None = None,
) -> ExecutableStep:
    """Build an interval step. Provide either distance_m or time_sec."""
    if distance_m is not None:
        end_condition = _make_end_condition(ConditionType.DISTANCE, "distance")
        end_value = distance_m
    else:
        end_condition = _make_end_condition(ConditionType.TIME, "time")
        end_value = time_sec

    target = _PACE_TARGET if pace_fast_ms is not None else _NO_TARGET

    # Extra fields (targetValueOne, targetValueTwo, description) are accepted
    # at runtime by ExecutableStep's Config(extra="allow").
    extra: dict = {}
    if pace_fast_ms is not None:
        extra["targetValueOne"] = pace_fast_ms
    if pace_slow_ms is not None:
        extra["targetValueTwo"] = pace_slow_ms
    if description is not None:
        extra["description"] = description

    return ExecutableStep(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_make_step_type(StepType.INTERVAL, "interval"),
        endCondition=end_condition,
        endConditionValue=end_value,
        targetType=target,
        **extra,
    )


def make_rest_step(
    step_order: int, child_step_id: int | None, seconds: float
) -> ExecutableStep:
    return ExecutableStep(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_make_step_type(StepType.REST, "rest"),
        endCondition=_make_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_recovery_step(
    step_order: int, child_step_id: int | None, seconds: float
) -> ExecutableStep:
    return ExecutableStep(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_make_step_type(StepType.RECOVERY, "recovery"),
        endCondition=_make_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_repeat_group(
    step_order: int,
    child_step_id: int | None,
    iterations: int,
    sub_steps: list[ExecutableStep | RepeatGroup],
    skip_last_rest: bool = False,
) -> RepeatGroup:
    # skipLastRestStep is an extra field accepted by RepeatGroup's Config(extra="allow").
    extra: dict = {}
    if skip_last_rest:
        extra["skipLastRestStep"] = True

    return RepeatGroup(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_make_step_type(StepType.REPEAT, "repeat"),
        numberOfIterations=iterations,
        endCondition={
            "conditionTypeId": ConditionType.ITERATIONS,
            "conditionTypeKey": "iterations",
            "displayOrder": ConditionType.ITERATIONS,
            "displayable": False,
        },
        endConditionValue=float(iterations),
        workoutSteps=sub_steps,
        smartRepeat=False,
        **extra,
    )


# ============================================================
# YAML -> Garmin workout parser
# ============================================================

_STEP_TYPES = {"warmup", "cooldown", "interval", "recovery", "rest", "repeat"}

_REPEAT_RE = re.compile(r"^(\d+)x(?:\s+(skip_last_rest))?$")


class _StepOrderCounter:
    """Mutable counter for step ordering across recursive calls."""

    def __init__(self) -> None:
        self.value = 1

    def next(self) -> int:
        v = self.value
        self.value += 1
        return v


def _detect_step_type(step_dict: dict) -> str:
    """Detect which step type key is present in a step mapping."""
    found = [k for k in step_dict if k in _STEP_TYPES]
    if len(found) != 1:
        raise ValueError(
            f"Each step must have exactly one type key ({', '.join(_STEP_TYPES)}), "
            f"found: {found} in {step_dict}"
        )
    return found[0]


def _parse_interval_value(raw: str) -> dict:
    """Parse an interval value string like '4km @ 5:25' into components.

    Returns dict with keys: distance_m or time_sec, and optionally pace_fast_ms, pace_slow_ms.
    """
    result = {}

    # Split on ' @ ' to separate duration/distance from pace
    if " @ " in raw:
        dur_part, pace_part = raw.split(" @ ", 1)
        fast_ms, slow_ms = parse_pace(pace_part)
        result["pace_fast_ms"] = fast_ms
        result["pace_slow_ms"] = slow_ms
    else:
        dur_part = raw.strip()

    # Determine if distance or duration
    if _is_distance(dur_part):
        result["distance_m"] = parse_distance(dur_part)
    else:
        result["time_sec"] = parse_duration(dur_part)

    return result


def _parse_step(
    step_dict: dict, counter: _StepOrderCounter, child_step_id: int | None
) -> ExecutableStep | RepeatGroup:
    """Parse a single YAML step dict into a typed Garmin step model."""
    step_type = _detect_step_type(step_dict)
    raw_value = str(step_dict[step_type])
    label = step_dict.get("label")

    if step_type == "warmup":
        seconds = parse_duration(raw_value)
        return make_warmup_step(counter.next(), seconds)

    elif step_type == "cooldown":
        seconds = parse_duration(raw_value)
        return make_cooldown_step(counter.next(), seconds)

    elif step_type == "interval":
        parts = _parse_interval_value(raw_value)
        return make_interval_step(
            counter.next(),
            child_step_id,
            description=label,
            **parts,
        )

    elif step_type == "recovery":
        seconds = parse_duration(raw_value)
        return make_recovery_step(counter.next(), child_step_id, seconds)

    elif step_type == "rest":
        seconds = parse_duration(raw_value)
        return make_rest_step(counter.next(), child_step_id, seconds)

    elif step_type == "repeat":
        m = _REPEAT_RE.match(raw_value)
        if not m:
            raise ValueError(
                f"Invalid repeat value: '{raw_value}'. Use format like '4x' or '6x skip_last_rest'"
            )
        iterations = int(m.group(1))
        skip_last = m.group(2) is not None

        sub_step_defs = step_dict.get("steps")
        if not sub_step_defs:
            raise ValueError(f"Repeat group must have a 'steps' list, got: {step_dict}")

        # The child_step_id for sub-steps references this repeat group.
        # We use the current counter value as the group's ID reference.
        group_id = (
            counter.value
        )  # peek at what the group's order will be after sub-steps

        # First parse all sub-steps (they get ordered before the repeat group itself)
        sub_steps = []
        for sub_def in sub_step_defs:
            sub_steps.append(_parse_step(sub_def, counter, child_step_id=group_id))

        return make_repeat_group(
            counter.next(), child_step_id, iterations, sub_steps, skip_last
        )

    else:
        raise ValueError(f"Unknown step type: '{step_type}'")


def _estimate_duration(steps: list[ExecutableStep | RepeatGroup]) -> int:
    """Estimate total workout duration in seconds by summing time-based steps.

    Distance-based steps contribute 0 since we don't know the pace here.
    Repeat groups multiply their inner step durations by the iteration count.
    """
    total = 0
    for step in steps:
        if isinstance(step, RepeatGroup):
            inner = _estimate_duration(step.workoutSteps)
            total += inner * step.numberOfIterations
        else:
            cond_key = (step.endCondition or {}).get("conditionTypeKey")
            if cond_key == "time" and step.endConditionValue is not None:
                total += int(step.endConditionValue)
    return total


def parse_workout(workout_def: dict) -> tuple[RunningWorkout, str | None]:
    """Parse a YAML workout definition into a typed RunningWorkout model.

    Args:
        workout_def: A dict with keys: name, description (optional), date (optional), steps.

    Returns:
        Tuple of (RunningWorkout, date_str_or_none).
    """
    name = workout_def.get("name")
    if not name:
        raise ValueError("Workout must have a 'name' field")

    step_defs = workout_def.get("steps")
    if not step_defs:
        raise ValueError(f"Workout '{name}' must have a 'steps' list")

    description = workout_def.get("description", "")
    date_value = workout_def.get("date")

    # Convert date to string if it's a date object (YAML auto-parses dates)
    date_str = None
    if date_value is not None:
        if isinstance(date_value, date):
            date_str = date_value.isoformat()
        else:
            date_str = str(date_value)

    # Parse all steps
    counter = _StepOrderCounter()
    steps: list[ExecutableStep | RepeatGroup] = []
    for step_def in step_defs:
        steps.append(_parse_step(step_def, counter, child_step_id=None))

    sport_type = {"sportTypeId": 1, "sportTypeKey": "running", "displayOrder": 1}

    # description is an extra field accepted by BaseWorkout's Config(extra="allow").
    extra: dict = {}
    if description:
        extra["description"] = description

    workout = RunningWorkout(
        workoutName=name,
        estimatedDurationInSecs=_estimate_duration(steps),
        workoutSegments=[
            WorkoutSegment(
                segmentOrder=1,
                sportType=sport_type,
                workoutSteps=steps,
            )
        ],
        **extra,
    )

    return workout, date_str


def load_workouts_from_file(filepath: Path) -> list[tuple[RunningWorkout, str | None]]:
    """Load and parse all workouts from a YAML file.

    Returns list of (RunningWorkout, date_str_or_none) tuples.
    """
    with open(filepath) as f:
        data = yaml.safe_load(f)

    if data is None:
        return []

    if isinstance(data, dict):
        data = [data]

    if not isinstance(data, list):
        raise ValueError(
            f"Expected a list of workouts in {filepath}, got {type(data).__name__}"
        )

    results = []
    for workout_def in data:
        results.append(parse_workout(workout_def))

    return results


def load_workouts(paths: list[Path]) -> list[tuple[RunningWorkout, str | None, Path]]:
    """Load workouts from multiple files.

    Returns list of (RunningWorkout, date_str_or_none, source_file) tuples.
    """
    all_workouts = []
    for path in paths:
        try:
            workouts = load_workouts_from_file(path)
            for w, d in workouts:
                all_workouts.append((w, d, path))
        except Exception as e:
            print(f"Error loading {path}: {e}", file=sys.stderr)
    return all_workouts


# ============================================================
# Display helpers
# ============================================================


def print_workout_summary(workout: RunningWorkout, date_str: str | None = None):
    """Print a human-readable summary of the workout."""
    print(f"\nWorkout: {workout.workoutName}")
    extra = workout.model_extra or {}
    if extra.get("description"):
        print(f"Description: {extra['description']}")
    if date_str:
        print(f"Scheduled: {date_str}")
    print("-" * 50)
    _print_steps(workout.workoutSegments[0].workoutSteps, indent=2)
    print("-" * 50)


def _print_steps(steps: list[ExecutableStep | RepeatGroup], indent: int):
    for step in steps:
        prefix = " " * indent
        if isinstance(step, RepeatGroup):
            extra = step.model_extra or {}
            skip = " (skip last rest)" if extra.get("skipLastRestStep") else ""
            print(f"{prefix}Repeat {step.numberOfIterations}x{skip}:")
            _print_steps(step.workoutSteps, indent + 2)
        else:
            step_type_key = (step.stepType or {}).get("stepTypeKey", "")
            duration = _format_duration(step)
            pace = _format_pace(step)
            extra = step.model_extra or {}
            desc = extra.get("description") or ""
            line = f"{prefix}{step_type_key}: {duration} {pace}"
            if desc and desc not in line:
                line += f"  [{desc}]"
            print(line.rstrip())


def _format_duration(step: ExecutableStep) -> str:
    end_cond = (step.endCondition or {}).get("conditionTypeKey")
    val = step.endConditionValue
    if end_cond == "time" and val is not None:
        secs = int(val)
        if secs >= 60:
            return f"{secs // 60}'{secs % 60:02d}\""
        return f'{secs}"'
    elif end_cond == "distance" and val is not None:
        return f"{int(val)}m" if val < 1000 else f"{val / 1000:.0f}km"
    return "lap button"


def _format_pace(step: ExecutableStep) -> str:
    target_key = (step.targetType or {}).get("workoutTargetTypeKey")
    if target_key != "pace.zone":
        return ""
    extra = step.model_extra or {}
    fast_ms = extra.get("targetValueOne")
    slow_ms = extra.get("targetValueTwo")
    if fast_ms is None or slow_ms is None:
        return ""
    fast_sec = round(1000 / fast_ms)
    slow_sec = round(1000 / slow_ms)
    return f"@ {fast_sec // 60}:{fast_sec % 60:02d}-{slow_sec // 60}:{slow_sec % 60:02d}/km"


# ============================================================
# CLI
# ============================================================


def select_workouts(
    all_workouts: list[tuple[RunningWorkout, str | None, Path]],
) -> list[tuple[RunningWorkout, str | None]]:
    """Display menu and let user select which workouts to upload."""
    print("\nAvailable workouts:")
    print("-" * 60)
    for i, (w, d, src) in enumerate(all_workouts, 1):
        sched = f"  [{d}]" if d else ""
        print(f"  {i}. {w.workoutName}{sched}  ({src.name})")
    print("  A. Upload ALL workouts")
    print("-" * 60)

    choice = input(
        "\nSelect workout(s) (comma-separated numbers, or A for all): "
    ).strip()

    if choice.upper() == "A":
        return [(w, d) for w, d, _ in all_workouts]

    selected = []
    for part in choice.split(","):
        part = part.strip()
        if part.isdigit():
            idx = int(part) - 1
            if 0 <= idx < len(all_workouts):
                w, d, _ = all_workouts[idx]
                selected.append((w, d))
            else:
                print(f"  Warning: #{part} is out of range, skipping.")
        else:
            print(f"  Warning: '{part}' is not a valid choice, skipping.")

    return selected


def main():
    parser = argparse.ArgumentParser(
        description="Upload running workouts to Garmin Connect from YAML files."
    )
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="YAML workout files to load (default: all files in workouts/)",
    )
    args = parser.parse_args()

    # Determine which files to load
    if args.files:
        paths = args.files
    elif WORKOUTS_DIR.is_dir():
        paths = sorted(WORKOUTS_DIR.glob("*.yaml")) + sorted(WORKOUTS_DIR.glob("*.yml"))
        if not paths:
            print(f"No YAML files found in {WORKOUTS_DIR}/", file=sys.stderr)
            sys.exit(1)
    else:
        print(
            f"No files specified and {WORKOUTS_DIR}/ directory not found.",
            file=sys.stderr,
        )
        print(
            "Usage: python upload_workout.py [file1.yaml file2.yaml ...]",
            file=sys.stderr,
        )
        sys.exit(1)

    # Load all workouts
    all_workouts = load_workouts(paths)
    if not all_workouts:
        print("No workouts loaded.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(all_workouts)} workout(s) from {len(paths)} file(s).")

    # Select workouts
    selected = select_workouts(all_workouts)
    if not selected:
        print("No workouts selected. Exiting.")
        return

    # Show summaries
    for w, d in selected:
        print_workout_summary(w, d)

    # Confirm upload
    confirm = input(f"\nUpload {len(selected)} workout(s) to Garmin Connect? [y/N] ")
    if confirm.lower() != "y":
        print("Cancelled.")
        return

    # Login and upload
    client = login()

    for w, d in selected:
        result = client.upload_workout(w.to_dict())
        workout_id = result.get("workoutId", "unknown")
        print(f"  Uploaded: {w.workoutName} -> ID: {workout_id}")
        print(f"    https://connect.garmin.com/modern/workout/{workout_id}")

        # Schedule if date is provided
        if d:
            try:
                schedule_workout(client, workout_id, d)
                print(f"    Scheduled on: {d}")
            except Exception as e:
                print(f"    Warning: Failed to schedule on {d}: {e}", file=sys.stderr)

    print(f"\nDone! {len(selected)} workout(s) uploaded successfully.")


if __name__ == "__main__":
    main()
