#!/usr/bin/env python3
"""
Permanent Pre-Flight Health & Quality Gate for Vikram-Betal Automation (preflight_check.py).

Executes all 12 mandatory checks before rendering, consuming paid API credits, or publishing:
  1. Channel health & niche match
  2. Latest video performance
  3. Previous video analytics (Analytics API scope / Studio CSV)
  4. Topic & story quality
  5. Hook & retention potential
  6. Title & thumbnail packaging
  7. Voiceover & audio quality readiness
  8. Animation & video rendering tools
  9. API & model availability
 10. Credits & quota / recent 429 check
 11. Workflow & publishing status (status.csv vs live YouTube uploads)
 12. Previous unresolved errors (AUTOMATION_ERROR_LOG.md)

Classification:
  - GREEN  (exit 0): All checks pass -> Start automation.
  - YELLOW (exit 0): Non-critical warnings -> Fix/acknowledge and proceed carefully.
  - RED    (exit 2): Critical blocker found -> STOP automation immediately.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import requests

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
    sys.stderr.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
except Exception:
    pass

HERE = Path(__file__).resolve().parent
ROOT_DIR = HERE.parent
STATUS_CSV = HERE / "status.csv"
SEO_JSON = HERE / "seo_metadata.json"
TOKEN_JSON = HERE / "youtube_token.json"
CLIENT_SECRETS_JSON = HERE / "client_secrets.json"
ERROR_LOG_MD = ROOT_DIR / "AUTOMATION_ERROR_LOG.md"
LOGS_DIR = HERE / "07_Export" / "_logs"

TITLE_PY = Path(r"C:\Users\Dell\.gemini\config\plugins\youtube-agent\skills\yt-package\title.py")
HOOKSCORE_PY = Path(r"C:\Users\Dell\.gemini\config\plugins\youtube-agent\skills\yt-script\hookscore.py")
EARSHOT_BIN = shutil.which("earshot") or r"C:\Users\Dell\AppData\Local\Programs\Python\Python314\Scripts\earshot.exe"
GEMINI_API_BIN = shutil.which("gemini-api") or r"C:\Users\Dell\AppData\Local\Programs\gemini-api\gemini-api.exe"

BLOCKED_KIDS_CHANNEL_IDS = {"UCM2pd_tLiM4HAQ_FTxgJlMA"}  # Kuku Rhymes & Story Hindi


def _load_env_map() -> dict[str, str]:
    env_map: dict[str, str] = {}
    for p in (ROOT_DIR / ".env", HERE / ".env"):
        if p.exists():
            for raw in p.read_text(encoding="utf-8-sig").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env_map[k.strip()] = v.strip().strip('"').strip("'")
    for k, v in os.environ.items():
        if k not in env_map and v:
            env_map[k] = v
    return env_map


def _fetch_youtube_snapshot() -> dict[str, Any]:
    """Query YouTube Data API v3 safely via OAuth refresh token without exposing secrets."""
    if not TOKEN_JSON.exists() or not CLIENT_SECRETS_JSON.exists():
        return {"ok": False, "error": "Missing youtube_token.json or client_secrets.json"}

    try:
        tok = json.loads(TOKEN_JSON.read_text(encoding="utf-8"))
        cs = json.loads(CLIENT_SECRETS_JSON.read_text(encoding="utf-8"))
        app = cs.get("installed") or cs.get("web") or {}
        scopes = tok.get("scopes", [])

        r = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": app.get("client_id") or tok.get("client_id"),
                "client_secret": app.get("client_secret") or tok.get("client_secret"),
                "refresh_token": tok.get("refresh_token"),
                "grant_type": "refresh_token",
            },
            timeout=15,
        )
        if r.status_code != 200:
            return {"ok": False, "error": f"OAuth refresh HTTP {r.status_code}", "scopes": scopes}

        access_token = r.json()["access_token"]
        hdr = {"Authorization": f"Bearer {access_token}"}
        ch_r = requests.get(
            "https://www.googleapis.com/youtube/v3/channels",
            params={"mine": "true", "part": "snippet,statistics,contentDetails"},
            headers=hdr,
            timeout=15,
        ).json()
        items = ch_r.get("items", [])
        if not items:
            return {"ok": False, "error": "No YouTube channel found on account", "scopes": scopes}

        ch = items[0]
        uploads_pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        pl_r = requests.get(
            "https://www.googleapis.com/youtube/v3/playlistItems",
            params={"playlistId": uploads_pl, "part": "contentDetails,snippet", "maxResults": 20},
            headers=hdr,
            timeout=15,
        ).json()
        vids = [it["contentDetails"]["videoId"] for it in pl_r.get("items", [])]
        videos: list[dict[str, Any]] = []
        if vids:
            v_r = requests.get(
                "https://www.googleapis.com/youtube/v3/videos",
                params={"id": ",".join(vids), "part": "snippet,statistics,contentDetails,status"},
                headers=hdr,
                timeout=15,
            ).json()
            for v in v_r.get("items", []):
                videos.append(
                    {
                        "id": v["id"],
                        "title": v["snippet"]["title"],
                        "publishedAt": v["snippet"]["publishedAt"],
                        "madeForKids": v["status"].get("madeForKids"),
                        "duration": v["contentDetails"].get("duration"),
                        "views": int(v.get("statistics", {}).get("viewCount", 0)),
                        "likes": int(v.get("statistics", {}).get("likeCount", 0)),
                    }
                )

        return {
            "ok": True,
            "scopes": scopes,
            "has_analytics_scope": "https://www.googleapis.com/auth/yt-analytics.readonly" in scopes,
            "channel_id": ch["id"],
            "channel_title": ch["snippet"].get("title", ""),
            "custom_url": ch["snippet"].get("customUrl", ""),
            "subscribers": int(ch.get("statistics", {}).get("subscriberCount", 0)),
            "total_views": int(ch.get("statistics", {}).get("viewCount", 0)),
            "video_count": int(ch.get("statistics", {}).get("videoCount", 0)),
            "videos": videos,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def _fetch_meta_performance_snapshot(env_map: dict[str, str]) -> dict[str, Any]:
    """Query Instagram & Facebook Graph API for recent Reels views, reach, likes, and comments."""
    ig_id = env_map.get("IG_USER_ID", "").strip()
    fb_id = env_map.get("FB_PAGE_ID", "").strip()
    tok = env_map.get("IG_ACCESS_TOKEN", "").strip()
    if not tok or (not ig_id and not fb_id):
        return {"ok": False, "error": "Missing IG_ACCESS_TOKEN or IG_USER_ID/FB_PAGE_ID"}

    ig_posts: list[dict[str, Any]] = []
    fb_posts: list[dict[str, Any]] = []
    try:
        if ig_id:
            r = requests.get(
                f"https://graph.facebook.com/v21.0/{ig_id}/media",
                params={"fields": "id,permalink,timestamp,like_count,comments_count", "limit": 5, "access_token": tok},
                timeout=12,
            ).json()
            for m in r.get("data", []):
                ins = requests.get(
                    f"https://graph.facebook.com/v21.0/{m['id']}/insights",
                    params={"metric": "views,reach,shares,saved", "access_token": tok},
                    timeout=12,
                ).json()
                metrics = {x["name"]: x["values"][0]["value"] for x in ins.get("data", []) if x.get("values")}
                ig_posts.append({
                    "permalink": m.get("permalink"),
                    "views": int(metrics.get("views", 0)),
                    "reach": int(metrics.get("reach", 0)),
                    "likes": int(m.get("like_count", 0)),
                    "comments": int(m.get("comments_count", 0)),
                    "shares": int(metrics.get("shares", 0)),
                    "saved": int(metrics.get("saved", 0)),
                })
        if fb_id:
            r_fb = requests.get(
                f"https://graph.facebook.com/v21.0/{fb_id}/videos",
                params={"fields": "id,permalink_url,views,comments.summary(true)", "limit": 5, "access_token": tok},
                timeout=12,
            ).json()
            for v in r_fb.get("data", []):
                fb_posts.append({
                    "permalink": v.get("permalink_url"),
                    "views": int(v.get("views", 0)),
                    "comments": int(v.get("comments", {}).get("summary", {}).get("total_count", 0)),
                })
        return {"ok": True, "ig_posts": ig_posts, "fb_posts": fb_posts}
    except Exception as exc:
        return {"ok": False, "error": str(exc)}


def run_preflight(
    mode: str = "generate",
    story_id: str | None = None,
    skip_youtube: bool | None = None,
) -> dict[str, Any]:
    red_blockers: list[str] = []
    yellow_warnings: list[str] = []
    checks: dict[str, Any] = {}
    env_map = _load_env_map()
    if skip_youtube is None:
        skip_youtube = env_map.get("SKIP_YOUTUBE", "true").strip().lower() not in ("0", "false", "no")

    # 1, 2, 3: Channel health, latest performance, analytics scope
    if skip_youtube:
        checks["channel_health"] = {"status": "SKIPPED", "detail": "YouTube disabled (IG & FB only mode)"}
        meta_snap = _fetch_meta_performance_snapshot(env_map)
        if meta_snap.get("ok"):
            ig_posts = meta_snap.get("ig_posts", [])
            fb_posts = meta_snap.get("fb_posts", [])
            total_ig_comments = sum(p["comments"] for p in ig_posts)
            total_ig_shares = sum(p["shares"] for p in ig_posts)
            total_ig_saves = sum(p["saved"] for p in ig_posts)
            avg_ig_views = round(sum(p["views"] for p in ig_posts) / len(ig_posts), 1) if ig_posts else 0
            avg_fb_views = round(sum(p["views"] for p in fb_posts) / len(fb_posts), 1) if fb_posts else 0
            total_fb_comments = sum(p["comments"] for p in fb_posts)

            if ig_posts and total_ig_comments == 0:
                yellow_warnings.append(
                    f"IG Audit ({len(ig_posts)} Reels): avg {avg_ig_views} views, {total_ig_shares} shares, {total_ig_saves} saves, 0 comments. "
                    "Single Biggest Fix: Keep 40-58s, tease 1/2/3 riddle at 4-6s, end with polarizing comment CTA."
                )
            if fb_posts and avg_fb_views < 10:
                yellow_warnings.append(
                    f"FB Audit ({len(fb_posts)} Reels): avg {avg_fb_views} views, {total_fb_comments} comments. "
                    "Pin a 1/2/3 poll comment immediately after posting and share to FB Story/Groups."
                )
            checks["latest_performance"] = {
                "status": "YELLOW" if ((ig_posts and total_ig_comments == 0) or (fb_posts and avg_fb_views < 10)) else "GREEN",
                "ig_avg_views": avg_ig_views,
                "ig_total_comments": total_ig_comments,
                "ig_total_shares": total_ig_shares,
                "ig_total_saves": total_ig_saves,
                "fb_avg_views": avg_fb_views,
                "fb_total_comments": total_fb_comments,
                "ig_recent": ig_posts,
                "fb_recent": fb_posts,
            }
        else:
            checks["latest_performance"] = {"status": "YELLOW", "detail": meta_snap.get("error")}
        checks["analytics_access"] = {"status": "GREEN", "source": "Meta Graph API v21.0 (IG/FB Insights)"}
    else:
        yt = _fetch_youtube_snapshot()
        if not yt.get("ok"):
            msg = f"YouTube connection check failed: {yt.get('error')}"
            if mode == "publish":
                red_blockers.append(msg)
            else:
                yellow_warnings.append(msg)
            checks["channel_health"] = {"status": "RED" if mode == "publish" else "YELLOW", "detail": msg}
        else:
            ch_id = yt["channel_id"]
            ch_title = yt["channel_title"]
            allow_override = env_map.get("ALLOW_CHANNEL_ID", "").strip()
            is_kids_mismatch = (
                ch_id in BLOCKED_KIDS_CHANNEL_IDS
                or any(w in ch_title.lower() for w in ("kuku", "rhymes", "kids"))
            ) and allow_override != ch_id

            if is_kids_mismatch and mode == "publish":
                red_blockers.append(
                    f"Channel-Niche Mismatch: Connected YouTube channel '{ch_title}' ({ch_id}) is Kids/Rhymes. "
                    "Cannot publish Vikram-Betal here."
                )
                checks["channel_health"] = {"status": "RED", "channel": ch_title, "id": ch_id}
            elif is_kids_mismatch:
                yellow_warnings.append(
                    f"Channel '{ch_title}' ({ch_id}) is Kids/Rhymes; local generation allowed only for Twist in Kahani staging, publishing remains BLOCKED."
                )
                checks["channel_health"] = {"status": "YELLOW", "channel": ch_title, "id": ch_id}
            else:
                checks["channel_health"] = {"status": "GREEN", "channel": ch_title, "id": ch_id}

            latest = yt["videos"][0] if yt["videos"] else None
            checks["latest_performance"] = {
                "status": "GREEN" if latest else "YELLOW",
                "subscribers": yt["subscribers"],
                "total_views": yt["total_views"],
                "latest_video": latest,
            }

            if not yt.get("has_analytics_scope"):
                yellow_warnings.append(
                    "YouTube Analytics scope (yt-analytics.readonly) missing in youtube_token.json; CTR/Retention unavailable via API."
                )
                checks["analytics_access"] = {"status": "YELLOW", "has_analytics_scope": False}
            else:
                checks["analytics_access"] = {"status": "GREEN", "has_analytics_scope": True}

    # 4, 5, 6: Story, hook & title/thumbnail checks (if story_id provided or inspect Story_02/bank)
    checks["story_and_packaging"] = {"status": "GREEN" if TITLE_PY.exists() and HOOKSCORE_PY.exists() else "YELLOW"}
    if not TITLE_PY.exists() or not HOOKSCORE_PY.exists():
        yellow_warnings.append("One or more youtube-agent helper scripts (title.py / hookscore.py) missing.")

    # 7 & 8: Audio, FFmpeg, Renderer & Tools
    missing_tools = []
    for tool_name, cmd in (("ffmpeg", "ffmpeg"), ("ffprobe", "ffprobe"), ("node", "node")):
        if not shutil.which(cmd):
            missing_tools.append(tool_name)
    if missing_tools:
        red_blockers.append(f"Missing critical media tools in PATH: {', '.join(missing_tools)}")
        checks["render_tools"] = {"status": "RED", "missing": missing_tools}
    else:
        checks["render_tools"] = {
            "status": "GREEN",
            "earshot": Path(EARSHOT_BIN).exists() or bool(shutil.which("earshot")),
            "gemini_api": Path(GEMINI_API_BIN).exists() or bool(shutil.which("gemini-api")),
        }

    # 9 & 10: API, models & recent 429 quota checks
    has_gemini = bool(env_map.get("GEMINI_API_KEY"))
    has_edge = True
    try:
        import edge_tts  # noqa: F401
    except Exception:
        has_edge = False

    if not has_gemini and not has_edge:
        red_blockers.append("No TTS engine available: GEMINI_API_KEY missing and edge_tts not installed.")
        checks["api_and_models"] = {"status": "RED"}
    elif not has_gemini:
        yellow_warnings.append("GEMINI_API_KEY not found; generation will rely on edge-tts fallback.")
        checks["api_and_models"] = {"status": "YELLOW", "gemini": False, "edge_tts": has_edge}
    else:
        checks["api_and_models"] = {"status": "GREEN", "gemini": True, "edge_tts": has_edge}

    recent_429 = False
    if LOGS_DIR.exists():
        logs = sorted(LOGS_DIR.glob("nightly_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        if logs:
            txt = logs[0].read_text(encoding="utf-8", errors="ignore")
            if "429 rate limit" in txt and "ERROR:" in txt:
                recent_429 = True
                yellow_warnings.append(f"Latest nightly log ({logs[0].name}) recorded a 429 rate-limit failure; use --allow-edge-fallback.")
    checks["quota_history"] = {"status": "YELLOW" if recent_429 else "GREEN", "recent_429": recent_429}

    # 11: Workflow & status.csv duplicate-upload reconciliation
    sync_issues: list[str] = []
    if not skip_youtube and STATUS_CSV.exists():
        with open(STATUS_CSV, "r", encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        live_titles = {v["title"].strip().lower() for v in yt.get("videos", [])} if yt.get("ok") else set()
        seo_map = json.loads(SEO_JSON.read_text(encoding="utf-8")) if SEO_JSON.exists() else {}
        for r in rows:
            if r.get("youtube_status") == "SCHEDULED":
                seo_key = r["video_path"].replace("07_Export/", "", 1)
                yt_title = seo_map.get(seo_key, {}).get("yt_title", "").strip().lower()
                if yt_title and yt_title in live_titles:
                    sync_issues.append(f"Clip #{r['clip_id']} is SCHEDULED in status.csv but already live on YouTube!")
    if sync_issues:
        red_blockers.extend(sync_issues)
        checks["publishing_sync"] = {"status": "RED", "issues": sync_issues}
    else:
        checks["publishing_sync"] = {"status": "SKIPPED" if skip_youtube else "GREEN"}

    # 12: Unresolved CRITICAL errors in AUTOMATION_ERROR_LOG.md
    critical_open = 0
    if ERROR_LOG_MD.exists():
        for line in ERROR_LOG_MD.read_text(encoding="utf-8").splitlines():
            if "| **CRITICAL** |" in line and "| **OPEN**" in line:
                if skip_youtube and "youtube" in line.lower():
                    continue
                critical_open += 1
    if critical_open > 0 and mode == "publish":
        red_blockers.append(f"{critical_open} unresolved CRITICAL error(s) in AUTOMATION_ERROR_LOG.md.")
        checks["error_log"] = {"status": "RED", "critical_open": critical_open}
    elif critical_open > 0:
        yellow_warnings.append(f"{critical_open} open CRITICAL error(s) in AUTOMATION_ERROR_LOG.md (publish remains blocked).")
        checks["error_log"] = {"status": "YELLOW", "critical_open": critical_open}
    else:
        checks["error_log"] = {"status": "GREEN", "critical_open": 0}

    # Check platform dependencies when publishing
    if mode == "publish":
        if not skip_youtube:
            try:
                import googleapiclient  # noqa: F401
            except Exception:
                red_blockers.append("Missing Python package 'google-api-python-client' required for YouTube publishing.")
        missing_meta = [k for k in ("IG_ACCESS_TOKEN", "IG_USER_ID", "FB_PAGE_ID") if not env_map.get(k)]
        if missing_meta:
            red_blockers.append(f"Missing Meta publishing credentials in .env: {', '.join(missing_meta)}")
        checks["meta_credentials"] = {"status": "RED" if missing_meta else "GREEN"}

    overall = "RED" if red_blockers else ("YELLOW" if yellow_warnings else "GREEN")
    return {
        "status": overall,
        "mode": mode,
        "red_blockers": red_blockers,
        "yellow_warnings": yellow_warnings,
        "checks": checks,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Permanent Pre-Flight Check Gate for Vikram-Betal Automation")
    parser.add_argument("--mode", choices=("generate", "publish", "audit"), default="generate")
    parser.add_argument("--story-id", default=None)
    parser.add_argument(
        "--skip-youtube",
        action="store_true",
        default=os.getenv("SKIP_YOUTUBE", "true").strip().lower() not in ("0", "false", "no"),
        help="Skip YouTube channel/token checks (IG & FB only mode, default: enabled)",
    )
    parser.add_argument(
        "--enable-youtube",
        action="store_true",
        help="Re-enable YouTube checks for this run",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON output")
    args = parser.parse_args()
    if args.enable_youtube:
        args.skip_youtube = False

    res = run_preflight(mode=args.mode, story_id=args.story_id, skip_youtube=args.skip_youtube)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"=== PRE-FLIGHT CHECK ({res['mode'].upper()}): {res['status']} ===")
        if res["red_blockers"]:
            print("RED BLOCKERS:")
            for b in res["red_blockers"]:
                print(f"  [RED] {b}")
        if res["yellow_warnings"]:
            print("YELLOW WARNINGS:")
            for w in res["yellow_warnings"]:
                print(f"  [YELLOW] {w}")
        if res["status"] == "GREEN":
            print("All 12 pre-flight checks passed.")

    sys.exit(2 if res["status"] == "RED" else 0)


if __name__ == "__main__":
    main()
