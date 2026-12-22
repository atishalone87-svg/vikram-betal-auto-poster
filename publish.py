"""
YouTube, Instagram, and Facebook Publishing Engine for Vikram Betal (publish.py)
Uses Official YouTube Data API v3 + Official Meta Graph API.
"""

import os
import sys
import json
import time
import datetime
from pathlib import Path
from dotenv import load_dotenv
import requests

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

WORKSPACE_DIR = Path(__file__).resolve().parent
load_dotenv(WORKSPACE_DIR / ".env")

YOUTUBE_SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]

BLOCKED_KIDS_CHANNEL_IDS = {"UCM2pd_tLiM4HAQ_FTxgJlMA"}  # Kuku Rhymes & Story Hindi


def robust_json_load(raw_input):
    if not raw_input:
        return None
    if isinstance(raw_input, dict):
        return raw_input
    content = str(raw_input).strip().lstrip("\ufeff")
    if content.startswith("```"):
        lines = content.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        content = "\n".join(lines).strip()
    return json.loads(content)


def get_youtube_service():
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from googleapiclient.discovery import build

    creds = None
    for p in [WORKSPACE_DIR / "youtube_token.json", WORKSPACE_DIR / "token.json"]:
        if p.exists():
            try:
                creds = Credentials.from_authorized_user_file(str(p), YOUTUBE_SCOPES)
                break
            except Exception as e:
                print(f"[YouTube] Notice reading {p.name}: {e}")

    if not creds:
        env_tok = os.getenv("YOUTUBE_TOKEN_JSON")
        if env_tok:
            tok_data = robust_json_load(env_tok)
            creds = Credentials.from_authorized_user_info(tok_data, YOUTUBE_SCOPES)

    if not creds:
        raise RuntimeError("No YouTube credentials found. Run auth_youtube.py first.")

    if not creds.valid and creds.refresh_token:
        print("[YouTube] Refreshing access token via refresh_token...")
        creds.refresh(Request())
        refreshed = creds.to_json()
        (WORKSPACE_DIR / "youtube_token.json").write_text(refreshed, encoding="utf-8")

    return build("youtube", "v3", credentials=creds)


def test_connections():
    """Verifies YouTube, Instagram, and Facebook Page connections."""
    results = {}
    try:
        yt = get_youtube_service()
        res = yt.channels().list(mine=True, part="snippet,statistics").execute()
        ch = res["items"][0]
        results["youtube"] = {
            "ok": True,
            "title": ch["snippet"]["title"],
            "id": ch["id"],
            "subscribers": ch["statistics"].get("subscriberCount", "0"),
        }
    except Exception as e:
        results["youtube"] = {"ok": False, "error": str(e)}

    token = os.getenv("IG_ACCESS_TOKEN", "")
    ig_id = os.getenv("IG_USER_ID", "")
    fb_id = os.getenv("FB_PAGE_ID", "")

    if token and ig_id:
        r_ig = requests.get(
            f"https://graph.facebook.com/v19.0/{ig_id}",
            params={"fields": "id,username", "access_token": token},
            timeout=15,
        ).json()
        results["instagram"] = {"ok": "id" in r_ig, "data": r_ig}
    else:
        results["instagram"] = {"ok": False, "error": "Missing IG_ACCESS_TOKEN or IG_USER_ID"}

    if token and fb_id:
        r_fb = requests.get(
            f"https://graph.facebook.com/v19.0/{fb_id}",
            params={"fields": "id,name", "access_token": token},
            timeout=15,
        ).json()
        results["facebook"] = {"ok": "id" in r_fb, "data": r_fb}
    else:
        results["facebook"] = {"ok": False, "error": "Missing IG_ACCESS_TOKEN or FB_PAGE_ID"}

    return results


def upload_youtube_short(video_path: Path, title: str, description: str, tags: list, thumb_path: Path = None):
    from googleapiclient.http import MediaFileUpload

    yt = get_youtube_service()
    # Channel Safety Guard: never upload Vikram-Betal onto Kuku Rhymes / Kids channels
    ch_resp = yt.channels().list(mine=True, part="snippet,contentDetails").execute()
    ch_items = ch_resp.get("items", [])
    if not ch_items:
        raise RuntimeError("No active YouTube channel found on authorized account.")
    ch = ch_items[0]
    ch_id = ch["id"]
    ch_title = ch["snippet"].get("title", "")
    allow_override = os.getenv("ALLOW_CHANNEL_ID", "").strip()
    if ch_id in BLOCKED_KIDS_CHANNEL_IDS and allow_override != ch_id:
        raise RuntimeError(
            f"BLOCKED (Channel Mismatch): Connected channel '{ch_title}' ({ch_id}) is reserved for Kids/Rhymes. "
            "Connect the dedicated 'Twist in Kahani' channel via auth_youtube.py first."
        )

    # Duplicate Upload Guard: check recent 50 uploads on the target channel
    uploads_pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    pl_items = yt.playlistItems().list(playlistId=uploads_pl, part="snippet", maxResults=50).execute()
    existing_titles = {it["snippet"]["title"].strip().lower() for it in pl_items.get("items", [])}
    if title[:100].strip().lower() in existing_titles:
        raise RuntimeError(f"BLOCKED (Duplicate Title): '{title}' already exists on channel '{ch_title}'.")

    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "tags": tags[:15],
            "categoryId": "24",
            "defaultLanguage": "hi",
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video_path), chunksize=4 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            print(f"[YouTube] Upload progress: {int(status.progress() * 100)}%")

    vid_id = resp["id"]
    yt_url = f"https://youtube.com/shorts/{vid_id}"
    print(f"[YouTube] Published: {yt_url}")

    if thumb_path and thumb_path.exists():
        try:
            yt.thumbnails().set(
                videoId=vid_id,
                media_body=MediaFileUpload(str(thumb_path), mimetype="image/png"),
            ).execute()
            print(f"[YouTube] Custom thumbnail set: {thumb_path.name}")
        except Exception as e:
            print(f"[YouTube] Thumbnail skipped (channel verification may be needed): {e}")

    return {"ok": True, "id": vid_id, "url": yt_url}


def upload_instagram_reel(video_url: str, caption: str, cover_url: str = None):
    token = os.getenv("IG_ACCESS_TOKEN", "")
    ig_id = os.getenv("IG_USER_ID", "")
    if not token or not ig_id:
        return {"ok": False, "error": "Missing IG_ACCESS_TOKEN or IG_USER_ID"}

    payload = {
        "media_type": "REELS",
        "video_url": video_url,
        "caption": caption,
        "share_to_feed": "true",
        "access_token": token,
    }
    if cover_url:
        payload["cover_url"] = cover_url

    init_res = requests.post(f"https://graph.facebook.com/v19.0/{ig_id}/media", data=payload, timeout=30).json()
    if "id" not in init_res:
        return {"ok": False, "error": init_res}

    container_id = init_res["id"]
    print(f"[Instagram] Container created: {container_id}. Waiting for processing...")
    for _ in range(30):
        time.sleep(5)
        st = requests.get(
            f"https://graph.facebook.com/v19.0/{container_id}",
            params={"fields": "status_code,status", "access_token": token},
            timeout=15,
        ).json()
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code == "ERROR":
            return {"ok": False, "error": st}

    pub_res = requests.post(
        f"https://graph.facebook.com/v19.0/{ig_id}/media_publish",
        data={"creation_id": container_id, "access_token": token},
        timeout=30,
    ).json()
    if "id" not in pub_res:
        return {"ok": False, "error": pub_res}

    media_id = pub_res["id"]
    perm = requests.get(
        f"https://graph.facebook.com/v19.0/{media_id}",
        params={"fields": "permalink", "access_token": token},
        timeout=15,
    ).json()
    ig_url = perm.get("permalink", f"https://www.instagram.com/p/{media_id}/")
    print(f"[Instagram] Published: {ig_url}")
    return {"ok": True, "id": media_id, "url": ig_url}


def upload_facebook_video(video_path: Path, description: str, thumb_path: Path = None):
    """Publish vertical video as a Facebook Reel via Graph API v19.0 /video_reels."""
    token = os.getenv("IG_ACCESS_TOKEN", "")
    fb_id = os.getenv("FB_PAGE_ID", "")
    if not token or not fb_id:
        return {"ok": False, "error": "Missing IG_ACCESS_TOKEN or FB_PAGE_ID"}

    # Step 1: Initialize Reels upload session
    init_url = f"https://graph.facebook.com/v19.0/{fb_id}/video_reels"
    init_res = requests.post(
        init_url,
        data={"upload_phase": "start", "access_token": token},
        timeout=30,
    ).json()
    if "video_id" not in init_res or "upload_url" not in init_res:
        return {"ok": False, "error": init_res}

    vid_id = init_res["video_id"]
    upload_url = init_res["upload_url"]
    file_bytes = video_path.read_bytes()

    # Step 2: Upload binary video payload to rupload endpoint
    up_res = requests.post(
        upload_url,
        headers={
            "Authorization": f"OAuth {token}",
            "offset": "0",
            "file_size": str(len(file_bytes)),
        },
        data=file_bytes,
        timeout=180,
    ).json()
    if not up_res.get("success"):
        return {"ok": False, "error": up_res}

    # Step 3: Publish Reel to Facebook Page
    fin_res = requests.post(
        init_url,
        data={
            "upload_phase": "finish",
            "video_id": vid_id,
            "video_state": "PUBLISHED",
            "description": description,
            "access_token": token,
        },
        timeout=60,
    ).json()
    if not fin_res.get("success") and "id" not in fin_res:
        return {"ok": False, "error": fin_res}

    fb_url = f"https://www.facebook.com/reel/{vid_id}/"
    print(f"[Facebook Reel] Published: {fb_url}")
    return {"ok": True, "id": vid_id, "url": fb_url}


if __name__ == "__main__":
    if "--test" in sys.argv:
        print(json.dumps(test_connections(), indent=2))
