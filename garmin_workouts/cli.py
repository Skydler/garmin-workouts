"""Command-line interface for uploading Garmin workouts from YAML files.

Usage:
    python -m garmin_workouts                      # load all workouts/*.yaml files
    python -m garmin_workouts workouts/week4.yaml  # load a specific file
    python -m garmin_workouts file1.yaml file2.yaml

First run will prompt for credentials and save tokens to .garminconnect/.
Subsequent runs reuse the saved tokens.
"""

import argparse
import sys
from pathlib import Path

from garminconnect.workout import RunningWorkout

from .auth import login
from .client_ext import schedule_workout
from .config import WORKOUTS_DIR
from .display import print_workout_summary
from .loader import load_workouts


def _select_workouts(
    all_workouts: list[tuple[RunningWorkout, str | None, Path]],
) -> list[tuple[RunningWorkout, str | None]]:
    """Prompt the user to choose which loaded workouts to upload."""
    print("\nAvailable workouts:")
    print("-" * 60)
    for i, (workout, date_str, src) in enumerate(all_workouts, 1):
        scheduled = f"  [{date_str}]" if date_str else ""
        print(f"  {i}. {workout.workoutName}{scheduled}  ({src.name})")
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
                workout, date_str, _ = all_workouts[idx]
                selected.append((workout, date_str))
            else:
                print(f"  Warning: #{part} is out of range, skipping.")
        else:
            print(f"  Warning: '{part}' is not a valid choice, skipping.")

    return selected


def main() -> None:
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

    # Resolve which files to process.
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
            "Usage: python -m garmin_workouts [file1.yaml file2.yaml ...]",
            file=sys.stderr,
        )
        sys.exit(1)

    all_workouts = load_workouts(paths)
    if not all_workouts:
        print("No workouts loaded.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(all_workouts)} workout(s) from {len(paths)} file(s).")

    selected = _select_workouts(all_workouts)
    if not selected:
        print("No workouts selected. Exiting.")
        return

    for workout, date_str in selected:
        print_workout_summary(workout, date_str)

    confirm = input(f"\nUpload {len(selected)} workout(s) to Garmin Connect? [y/N] ")
    if confirm.lower() != "y":
        print("Cancelled.")
        return

    client = login()

    for workout, date_str in selected:
        result = client.upload_workout(workout.to_dict())
        workout_id = result.get("workoutId", "unknown")
        print(f"  Uploaded: {workout.workoutName} -> ID: {workout_id}")
        print(f"    https://connect.garmin.com/modern/workout/{workout_id}")

        if date_str:
            try:
                schedule_workout(client, workout_id, date_str)
                print(f"    Scheduled on: {date_str}")
            except Exception as exc:
                print(
                    f"    Warning: Failed to schedule on {date_str}: {exc}",
                    file=sys.stderr,
                )

    print(f"\nDone! {len(selected)} workout(s) uploaded successfully.")
