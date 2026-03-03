"""Garmin Connect authentication: login and workout scheduling."""

import getpass

from garminconnect import Garmin

from .config import TOKEN_DIR


def login() -> Garmin:
    """Return an authenticated Garmin client, reusing saved tokens when available."""
    token_file = TOKEN_DIR / "oauth1_token.json"

    if token_file.exists():
        print("Found saved tokens, attempting to resume session...")
        client = Garmin()
        client.login(str(TOKEN_DIR))
        print("Logged in successfully (from saved tokens).")
        return client

    print("No saved tokens found. Please enter your Garmin Connect credentials.")
    email = input("Email: ")
    password = getpass.getpass("Password: ")

    client = Garmin(email, password)
    client.login()
    client.garth.dump(str(TOKEN_DIR))
    print(f"Logged in successfully. Tokens saved to {TOKEN_DIR}")
    return client
