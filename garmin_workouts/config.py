"""Project-wide configuration constants."""

from pathlib import Path

# ---------------------------------------------------------------------------
# Filesystem paths
# ---------------------------------------------------------------------------

TOKEN_DIR = Path(".garminconnect").expanduser()
WORKOUTS_DIR = Path("workouts")

# ---------------------------------------------------------------------------
# Workout parsing
# ---------------------------------------------------------------------------

# Half-width of the auto-expanded pace range when a single pace is given (e.g. "5:25").
# The resulting target band is [pace - N, pace + N] seconds per kilometre.
PACE_RANGE_SECONDS: int = 10

# Valid step-type keys recognised in YAML workout definitions.
VALID_STEP_TYPES: frozenset[str] = frozenset(
    {"warmup", "cooldown", "interval", "recovery", "rest", "repeat"}
)

# Garmin sport-type descriptor for running workouts.
SPORT_TYPE_RUNNING: dict = {
    "sportTypeId": 1,
    "sportTypeKey": "running",
    "displayOrder": 1,
}
