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
