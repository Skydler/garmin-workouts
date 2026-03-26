from datetime import date, timedelta

from garminconnect import Garmin


def schedule_workout(client: Garmin, workout_id: int | str, date_str: str) -> dict:
    """Schedule a workout on a specific date in the Garmin calendar.

    Args:
        client: Authenticated Garmin instance.
        workout_id: The workout ID returned after uploading.
        date_str: Target date in YYYY-MM-DD format.
    """
    url = f"/workout-service/schedule/{workout_id}"
    return client.garth.post(
        "connectapi", url, json={"date": date_str}, api=True
    ).json()


def delete_workout(client: Garmin, workout_id: int | str) -> None:
    """Delete a workout definition from Garmin Connect."""
    client.garth.delete("connectapi", f"/workout-service/workout/{workout_id}", api=True)


def get_scheduled_workouts(
    client: Garmin, from_date: date, to_date: date
) -> list[dict]:
    """Return calendar workout items scheduled between from_date and to_date (inclusive).

    Each item contains at least ``workoutId``, ``title``, and ``date``.
    """
    seen_months: set[tuple[int, int]] = set()
    items: list[dict] = []

    current = from_date.replace(day=1)
    end_month = to_date.replace(day=1)

    while current <= end_month:
        key = (current.year, current.month)
        if key not in seen_months:
            seen_months.add(key)
            url = f"/calendar-service/year/{current.year}/month/{current.month}"
            resp = client.garth.get("connectapi", url, api=True).json()
            for item in resp.get("calendarItems", []):
                if item.get("itemType") == "workout" and item.get("workoutId"):
                    item_date = date.fromisoformat(item["date"])
                    if from_date <= item_date <= to_date:
                        items.append(item)
        current = (current + timedelta(days=32)).replace(day=1)

    return items
