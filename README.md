# garmin-workouts

Upload structured running workouts to Garmin Connect from YAML files. Workouts can optionally be scheduled on a specific date in your Garmin calendar.

## Requirements

- Python 3.14+
- [uv](https://docs.astral.sh/uv/)

## Setup

Install the package in editable mode once:

```bash
uv pip install -e .
```

## Running

```bash
uv run garmin-workouts                       # load all workouts/*.yaml files
uv run garmin-workouts workouts/week4.yaml   # load a specific file
uv run garmin-workouts file1.yaml file2.yaml # load multiple files
```

On the first run you will be prompted for your Garmin Connect email and password. Tokens are saved to `.garminconnect/` and reused on subsequent runs.

After loading, the CLI shows a menu to select which workouts to upload, prints a summary of each selected workout, and asks for confirmation before uploading.

## Defining workouts

Place `.yaml` files in the `workouts/` directory. Each file can contain one or more workouts:

```yaml
- name: "Tempo 30min"
  description: "Easy warmup, 30min tempo, cooldown"
  date: 2026-03-15 # optional — schedules the workout in the Garmin calendar
  steps:
    - warmup: 15min
    - interval: 30min @ 5:30
    - cooldown: 10min
```

TIP: You can generate the YAML for an existing Garmin workout written by hand or sent via message by prompting an LLM to summarize the workout in the format below.
See [WORKOUT_FORMAT.md](WORKOUT_FORMAT.md) for the full format reference including all step types, duration/distance/pace syntax, repeat groups, and more examples.

## Project structure

```
garmin_workouts/
├── config.py    # shared constants (paths, pace range, step types)
├── parsers.py   # duration, distance and pace string parsers
├── steps.py     # Garmin step model builders
├── loader.py    # YAML → RunningWorkout parser
├── auth.py      # Garmin Connect login and workout scheduling
├── display.py   # human-readable workout summary
└── cli.py       # command-line interface
workouts/        # your YAML workout definitions go here
```
