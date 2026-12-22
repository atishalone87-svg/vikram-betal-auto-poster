"""
YouTube Authentication Helper for Vikram Betal (auth_youtube.py)
Generates a no-expiry (Production-mode) OAuth refresh token in youtube_token.json.
"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

WORKSPACE_DIR = Path(__file__).resolve().parent
CLIENT_SECRETS_PATH = WORKSPACE_DIR / "client_secrets.json"
TOKEN_PATH = WORKSPACE_DIR / "youtube_token.json"

from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from google.auth.transport.requests import Request
from googleapiclient.discovery import build

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]


def check_or_login():
    if not CLIENT_SECRETS_PATH.exists():
        print(f"ERROR: {CLIENT_SECRETS_PATH} not found. Place client_secrets.json here first.")
        return False

    creds = None
    if TOKEN_PATH.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(TOKEN_PATH), YOUTUBE_SCOPES)
            if creds and creds.valid:
                print("Found existing valid YouTube token!", flush=True)
            elif creds and creds.expired and creds.refresh_token:
                print("Refreshing existing YouTube token...", flush=True)
                creds.refresh(Request())
                TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
                print("Token refreshed successfully!", flush=True)
        except Exception as e:
            print(f"Token refresh failed: {e}", flush=True)
            creds = None

    if not creds or not creds.valid:
        print("\n" + "=" * 65, flush=True)
        print("OPENING BROWSER FOR VIKRAM BETAL YOUTUBE LOGIN...", flush=True)
        print("Note: If Google shows 'unverified app', click Advanced -> Go to VikramBetal Auto (unsafe).", flush=True)
        print("=" * 65 + "\n", flush=True)

        flow = InstalledAppFlow.from_client_secrets_file(
            str(CLIENT_SECRETS_PATH),
            scopes=YOUTUBE_SCOPES,
        )
        creds = flow.run_local_server(
            port=0,
            open_browser=True,
            access_type="offline",
            prompt="consent",
        )
        TOKEN_PATH.write_text(creds.to_json(), encoding="utf-8")
        print(f"\nYouTube login successful! Token saved to: {TOKEN_PATH.name}\n", flush=True)

    service = build("youtube", "v3", credentials=creds)
    res = service.channels().list(mine=True, part="snippet,statistics").execute()
    items = res.get("items", [])
    if items:
        ch = items[0]
        print("=" * 65, flush=True)
        print(f"YouTube Channel Connected: {ch['snippet']['title']}", flush=True)
        print(f"Channel ID: {ch['id']}", flush=True)
        print(
            f"Subscribers: {ch['statistics'].get('subscriberCount', '0')} | "
            f"Total Videos: {ch['statistics'].get('videoCount', '0')}",
            flush=True,
        )
        print("=" * 65, flush=True)
        return True

    print("Warning: Google account verified, but no active YouTube channel found.", flush=True)
    return False


if __name__ == "__main__":
    check_or_login()
