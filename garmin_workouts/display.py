"""Human-readable display helpers for workout summaries."""

from garminconnect.workout import ExecutableStep, RepeatGroup, RunningWorkout


def print_workout_summary(workout: RunningWorkout, date_str: str | None = None) -> None:
    """Print a human-readable summary of *workout* to stdout."""
    print(f"\nWorkout: {workout.workoutName}")
    extra = workout.model_extra or {}
    if extra.get("description"):
        print(f"Description: {extra['description']}")
    if date_str:
        print(f"Scheduled: {date_str}")
    print("-" * 50)
    _print_steps(workout.workoutSegments[0].workoutSteps, indent=2)
    print("-" * 50)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _print_steps(steps: list[ExecutableStep | RepeatGroup], indent: int) -> None:
    prefix = " " * indent
    for step in steps:
        if isinstance(step, RepeatGroup):
            extra = step.model_extra or {}
            skip_note = " (skip last rest)" if extra.get("skipLastRestStep") else ""
            print(f"{prefix}Repeat {step.numberOfIterations}x{skip_note}:")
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
        return f"{secs // 60}'{secs % 60:02d}\"" if secs >= 60 else f'{secs}"'
    if end_cond == "distance" and val is not None:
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
