"""Builders for Garmin Connect workout step models (ExecutableStep, RepeatGroup)."""

from garminconnect.workout import (
    ConditionType,
    ExecutableStep,
    RepeatGroup,
    StepType,
    TargetType,
)

# The garminconnect library has incorrect values for some condition types.
# Garmin's actual API uses: time=2, distance=3
_CONDITION_DISTANCE = 3

# ---------------------------------------------------------------------------
# Shared target-type descriptors
# ---------------------------------------------------------------------------

_NO_TARGET: dict = {
    "workoutTargetTypeId": TargetType.NO_TARGET,
    "workoutTargetTypeKey": "no.target",
    "displayOrder": 1,
}

_PACE_TARGET: dict = {
    "workoutTargetTypeId": TargetType.OPEN,
    "workoutTargetTypeKey": "pace.zone",
    "displayOrder": 6,
}


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _step_type(step_type_id: int, step_type_key: str) -> dict:
    return {
        "stepTypeId": step_type_id,
        "stepTypeKey": step_type_key,
        "displayOrder": step_type_id,
    }


def _end_condition(condition_id: int, condition_key: str) -> dict:
    displayable = condition_key in ("time", "distance")
    return {
        "conditionTypeId": condition_id,
        "conditionTypeKey": condition_key,
        "displayOrder": condition_id,
        "displayable": displayable,
    }


# ---------------------------------------------------------------------------
# Public step builders
# ---------------------------------------------------------------------------


def make_warmup_step(step_order: int, seconds: float) -> ExecutableStep:
    """Build a warmup step with a fixed time end-condition."""
    return ExecutableStep(
        stepOrder=step_order,
        stepType=_step_type(StepType.WARMUP, "warmup"),
        endCondition=_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_cooldown_step(step_order: int, seconds: float) -> ExecutableStep:
    """Build a cooldown step with a fixed time end-condition."""
    return ExecutableStep(
        stepOrder=step_order,
        stepType=_step_type(StepType.COOLDOWN, "cooldown"),
        endCondition=_end_condition(ConditionType.TIME, "time"),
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
    """Build an interval step.

    Provide either ``distance_m`` or ``time_sec`` to set the end-condition.
    Optionally include a pace target (``pace_fast_ms`` / ``pace_slow_ms``) and
    a human-readable ``description``.
    """
    if distance_m is not None:
        end_cond = _end_condition(_CONDITION_DISTANCE, "distance")
        end_value = distance_m
    else:
        end_cond = _end_condition(ConditionType.TIME, "time")
        end_value = time_sec

    target = _PACE_TARGET if pace_fast_ms is not None else _NO_TARGET

    # Extra fields are accepted at runtime by ExecutableStep's Config(extra="allow").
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
        stepType=_step_type(StepType.INTERVAL, "interval"),
        endCondition=end_cond,
        endConditionValue=end_value,
        targetType=target,
        **extra,
    )


def make_rest_step(
    step_order: int, child_step_id: int | None, seconds: float
) -> ExecutableStep:
    """Build a rest step with a fixed time end-condition."""
    return ExecutableStep(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_step_type(StepType.REST, "rest"),
        endCondition=_end_condition(ConditionType.TIME, "time"),
        endConditionValue=seconds,
        targetType=_NO_TARGET,
    )


def make_recovery_step(
    step_order: int, child_step_id: int | None, seconds: float
) -> ExecutableStep:
    """Build a recovery step with a fixed time end-condition."""
    return ExecutableStep(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_step_type(StepType.RECOVERY, "recovery"),
        endCondition=_end_condition(ConditionType.TIME, "time"),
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
    """Build a repeat group wrapping ``sub_steps`` for ``iterations`` repetitions."""
    # skipLastRestStep is an extra field accepted by RepeatGroup's Config(extra="allow").
    extra: dict = {}
    if skip_last_rest:
        extra["skipLastRestStep"] = True

    return RepeatGroup(
        stepOrder=step_order,
        childStepId=child_step_id,
        stepType=_step_type(StepType.REPEAT, "repeat"),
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
