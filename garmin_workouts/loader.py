"""Load and parse running workout definitions from YAML files."""

import re
import sys
from datetime import date
from pathlib import Path

import yaml
from garminconnect.workout import (
    ExecutableStep,
    RepeatGroup,
    RunningWorkout,
    WorkoutSegment,
)

from .config import SPORT_TYPE_RUNNING, VALID_STEP_TYPES
from .parsers import is_distance, parse_distance, parse_duration, parse_pace
from .steps import (
    make_cooldown_step,
    make_interval_step,
    make_recovery_step,
    make_repeat_group,
    make_rest_step,
    make_warmup_step,
)

# ---------------------------------------------------------------------------
# Module-level constants
# ---------------------------------------------------------------------------

_REPEAT_RE = re.compile(r"^(\d+)x(?:\s+(skip_last_rest))?$")


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


class _StepOrderCounter:
    """Mutable counter for assigning sequential step-order values across recursive calls."""

    def __init__(self) -> None:
        self.value = 1

    def next(self) -> int:
        v = self.value
        self.value += 1
        return v


def _detect_step_type(step_dict: dict) -> str:
    """Return the single step-type key present in *step_dict*, or raise."""
    found = [k for k in step_dict if k in VALID_STEP_TYPES]
    if len(found) != 1:
        raise ValueError(
            f"Each step must have exactly one type key ({', '.join(VALID_STEP_TYPES)}), "
            f"found: {found} in {step_dict}"
        )
    return found[0]


def _parse_interval_value(raw: str) -> dict:
    """Parse an interval value string such as ``'4km @ 5:25'`` into keyword args.

    Returns a dict with keys ``distance_m`` or ``time_sec``, and optionally
    ``pace_fast_ms`` / ``pace_slow_ms``.
    """
    result: dict = {}

    if " @ " in raw:
        dur_part, pace_part = raw.split(" @ ", 1)
        fast_ms, slow_ms = parse_pace(pace_part)
        result["pace_fast_ms"] = fast_ms
        result["pace_slow_ms"] = slow_ms
    else:
        dur_part = raw.strip()

    if is_distance(dur_part):
        result["distance_m"] = parse_distance(dur_part)
    else:
        result["time_sec"] = parse_duration(dur_part)

    return result


def _parse_step(
    step_dict: dict, counter: _StepOrderCounter, child_step_id: int | None
) -> ExecutableStep | RepeatGroup:
    """Recursively parse a single YAML step dict into a typed Garmin step model."""
    step_type = _detect_step_type(step_dict)
    raw_value = str(step_dict[step_type])
    label = step_dict.get("label")

    match step_type:
        case "warmup":
            return make_warmup_step(counter.next(), parse_duration(raw_value))

        case "cooldown":
            return make_cooldown_step(counter.next(), parse_duration(raw_value))

        case "interval":
            parts = _parse_interval_value(raw_value)
            return make_interval_step(
                counter.next(), child_step_id, description=label, **parts
            )

        case "recovery":
            return make_recovery_step(
                counter.next(), child_step_id, parse_duration(raw_value)
            )

        case "rest":
            return make_rest_step(
                counter.next(), child_step_id, parse_duration(raw_value)
            )

        case "repeat":
            m = _REPEAT_RE.match(raw_value)
            if not m:
                raise ValueError(
                    f"Invalid repeat value: '{raw_value}'. "
                    "Use format like '4x' or '6x skip_last_rest'"
                )
            iterations = int(m.group(1))
            skip_last = m.group(2) is not None

            sub_step_defs = step_dict.get("steps")
            if not sub_step_defs:
                raise ValueError(
                    f"Repeat group must have a 'steps' list, got: {step_dict}"
                )

            # Sub-steps are assigned orders before the repeat group itself.
            # Peek at the counter value so sub-steps can reference their parent.
            group_order_ref = counter.value
            sub_steps = [
                _parse_step(sub_def, counter, child_step_id=group_order_ref)
                for sub_def in sub_step_defs
            ]

            return make_repeat_group(
                counter.next(), child_step_id, iterations, sub_steps, skip_last
            )

        case _:
            raise ValueError(f"Unknown step type: '{step_type}'")


def _estimate_duration(steps: list[ExecutableStep | RepeatGroup]) -> int:
    """Estimate total workout duration in seconds by summing time-based steps.

    Distance-based steps contribute 0 because pace is not known here.
    Repeat groups multiply their inner step durations by the iteration count.
    """
    total = 0
    for step in steps:
        if isinstance(step, RepeatGroup):
            total += _estimate_duration(step.workoutSteps) * step.numberOfIterations
        else:
            cond_key = (step.endCondition or {}).get("conditionTypeKey")
            if cond_key == "time" and step.endConditionValue is not None:
                total += int(step.endConditionValue)
    return total


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def parse_workout(workout_def: dict) -> tuple[RunningWorkout, str | None]:
    """Parse a single workout definition dict into a typed RunningWorkout model.

    Args:
        workout_def: Dict with keys: ``name``, ``steps`` (required);
                     ``description`` and ``date`` (optional).

    Returns:
        ``(RunningWorkout, date_str_or_none)`` where *date_str* is ISO-8601 or ``None``.
    """
    name = workout_def.get("name")
    if not name:
        raise ValueError("Workout must have a 'name' field")

    step_defs = workout_def.get("steps")
    if not step_defs:
        raise ValueError(f"Workout '{name}' must have a 'steps' list")

    description = workout_def.get("description", "")

    date_value = workout_def.get("date")
    date_str: str | None = None
    if date_value is not None:
        # YAML auto-parses ISO dates into date objects.
        date_str = (
            date_value.isoformat() if isinstance(date_value, date) else str(date_value)
        )

    counter = _StepOrderCounter()
    steps: list[ExecutableStep | RepeatGroup] = [
        _parse_step(step_def, counter, child_step_id=None) for step_def in step_defs
    ]

    # description is an extra field accepted by BaseWorkout's Config(extra="allow").
    extra: dict = {"description": description} if description else {}

    workout = RunningWorkout(
        workoutName=name,
        estimatedDurationInSecs=_estimate_duration(steps),
        workoutSegments=[
            WorkoutSegment(
                segmentOrder=1,
                sportType=SPORT_TYPE_RUNNING,
                workoutSteps=steps,
            )
        ],
        **extra,
    )

    return workout, date_str


def load_workouts_from_file(filepath: Path) -> list[tuple[RunningWorkout, str | None]]:
    """Load and parse all workouts defined in a single YAML file.

    Returns:
        List of ``(RunningWorkout, date_str_or_none)`` tuples.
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

    return [parse_workout(workout_def) for workout_def in data]


def load_workouts(paths: list[Path]) -> list[tuple[RunningWorkout, str | None, Path]]:
    """Load workouts from multiple YAML files, skipping files that fail to parse.

    Returns:
        List of ``(RunningWorkout, date_str_or_none, source_file)`` tuples.
    """
    all_workouts: list[tuple[RunningWorkout, str | None, Path]] = []
    for path in paths:
        try:
            for workout, date_str in load_workouts_from_file(path):
                all_workouts.append((workout, date_str, path))
        except Exception as exc:
            print(f"Error loading {path}: {exc}", file=sys.stderr)
    return all_workouts
