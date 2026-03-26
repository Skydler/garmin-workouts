# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
uv pip install -e .                                         # install in editable mode
uv run garmin-workouts upload                               # upload all workouts/*.yaml files
uv run garmin-workouts upload workouts/week4.yaml           # upload specific file
uv run garmin-workouts delete-series --from DATE --to DATE  # delete by date range
```

There are no tests or linting configured.

## Architecture

The tool parses YAML workout definitions and uploads them to the Garmin Connect API as structured workout models.

**Data flow:**

```
YAML file → loader.py → parsers.py + steps.py → RunningWorkout model
                                                       ↓
                                              display.py (user review)
                                                       ↓
                                    auth.py → client.upload_workout()
                                                       ↓
                                         client_ext.py (schedule/delete)
```

**Key modules:**

- `loader.py` — YAML → `RunningWorkout`. Entry point is `load_workouts(paths)`. Recursively processes step definitions via `_parse_step()`. Uses a `_StepOrderCounter` to assign sequential `stepOrder` and `childStepId` values required by the Garmin API.
- `parsers.py` — Parses duration strings (`15s`, `1min`, `1h30min`), distance strings (`400m`, `1km`), and pace strings (`5:25` or `3:40-4:30`). A single pace value auto-expands ±10 seconds.
- `steps.py` — Builds `ExecutableStep` and `RepeatGroup` model instances. Contains a workaround: the garminconnect library has an incorrect value for the distance condition type — the actual Garmin API uses `distance=3`, not what the library exports.
- `client_ext.py` — Extends garminconnect with `schedule_workout()`, `delete_workout()`, and `get_scheduled_workouts()` by calling the raw `garth` HTTP client directly.
- `auth.py` — Manages OAuth1 token caching in `.garminconnect/`.
- `cli.py` — Interactive CLI with user confirmation before any write operations.

**Garmin API notes:**

- `ExecutableStep` and `RepeatGroup` use `Config(extra="allow")` (Pydantic v2), so extra fields like `targetValueOne`, `targetValueTwo`, `description`, and `skipLastRestStep` can be passed as kwargs.
- Pace targets use `targetValueOne` (fast bound, m/s) and `targetValueTwo` (slow bound, m/s).
- Repeat groups use `skipLastRestStep=True` when the YAML step has `skip_last_rest`.

## Workout YAML format

See `WORKOUT_FORMAT.md` for the full reference. Files go in `workouts/`. Supported step types: `warmup`, `cooldown`, `interval`, `recovery`, `rest`, `repeat`. Repeat groups support `NxM` syntax and an optional `skip_last_rest` flag.
