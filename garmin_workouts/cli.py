"""Command-line interface for uploading Garmin workouts from YAML files.

Usage:
    python -m garmin_workouts upload                      # load all workouts/*.yaml files
    python -m garmin_workouts upload workouts/week4.yaml  # load a specific file
    python -m garmin_workouts delete-series --from 2026-03-18 --to 2026-04-15

First run will prompt for credentials and save tokens to .garminconnect/.
Subsequent runs reuse the saved tokens.
"""

import argparse
import sys
from datetime import date
from pathlib import Path

from garminconnect.workout import RunningWorkout

from .auth import login
from .client_ext import delete_workout, get_scheduled_workouts, schedule_workout
from .config import WORKOUTS_DIR
from .display import print_workout_summary
from .loader import load_workouts


# ---------------------------------------------------------------------------
# upload subcommand
# ---------------------------------------------------------------------------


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


def cmd_upload(args: argparse.Namespace) -> None:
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
            "Usage: python -m garmin_workouts upload [file1.yaml file2.yaml ...]",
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


# ---------------------------------------------------------------------------
# delete-series subcommand
# ---------------------------------------------------------------------------


def cmd_delete_series(args: argparse.Namespace) -> None:
    from_date: date = args.from_date
    to_date: date = args.to_date

    if from_date > to_date:
        print("Error: --from date must be before or equal to --to date.", file=sys.stderr)
        sys.exit(1)

    client = login()

    print(f"Fetching workouts scheduled from {from_date} to {to_date}...")
    items = get_scheduled_workouts(client, from_date, to_date)

    if not items:
        print("No scheduled workouts found in that date range.")
        return

    print(f"\nFound {len(items)} scheduled workout(s):")
    print("-" * 60)
    for item in sorted(items, key=lambda i: i["date"]):
        print(f"  [{item['date']}] {item['title']}  (id: {item['workoutId']})")
    print("-" * 60)

    confirm = input(f"\nDelete {len(items)} workout(s) from Garmin Connect? [y/N] ")
    if confirm.lower() != "y":
        print("Cancelled.")
        return

    for item in items:
        delete_workout(client, item["workoutId"])
        print(f"  Deleted: [{item['date']}] {item['title']}")

    print(f"\nDone! {len(items)} workout(s) deleted.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _parse_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"Invalid date '{value}'. Use YYYY-MM-DD format.")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Manage running workouts in Garmin Connect.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    subparsers = parser.add_subparsers(dest="command", metavar="COMMAND")

    # upload
    upload_parser = subparsers.add_parser("upload", help="Upload workouts from YAML files.")
    upload_parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="YAML workout files (default: all files in workouts/)",
    )

    # delete-series
    delete_parser = subparsers.add_parser(
        "delete-series",
        help="Delete all workouts scheduled within a date range.",
    )
    delete_parser.add_argument(
        "--from",
        dest="from_date",
        required=True,
        type=_parse_date,
        metavar="YYYY-MM-DD",
        help="Start date (inclusive).",
    )
    delete_parser.add_argument(
        "--to",
        dest="to_date",
        required=True,
        type=_parse_date,
        metavar="YYYY-MM-DD",
        help="End date (inclusive).",
    )

    args = parser.parse_args()

    if args.command == "upload":
        cmd_upload(args)
    elif args.command == "delete-series":
        cmd_delete_series(args)
    else:
        parser.print_help()
        sys.exit(1)
