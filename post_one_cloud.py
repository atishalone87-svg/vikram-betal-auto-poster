"""
Single-Run Cloud Auto-Poster for Vikram Betal (post_one_cloud.py)
Posts max 1 scheduled video/day at Indian Prime Time (19:00 IST) to Instagram and Facebook (and optionally YouTube unless --skip-youtube / SKIP_YOUTUBE=true).
"""

import os
import sys
import csv
import json
import argparse
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import quote

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

WORKSPACE_DIR = Path(__file__).resolve().parent
STATUS_CSV = WORKSPACE_DIR / "status.csv"
STATUS_MD = WORKSPACE_DIR / "POSTING_STATUS.md"
SEO_JSON = WORKSPACE_DIR / "seo_metadata.json"

IST = timezone(timedelta(hours=5, minutes=30))


def ensure_secret_files():
    from publish import robust_json_load

    env_content = os.getenv("ENV_FILE")
    if env_content:
        (WORKSPACE_DIR / ".env").write_text(env_content.strip() + "\n", encoding="utf-8")

    cs_content = os.getenv("CLIENT_SECRETS_JSON")
    if cs_content:
        cs_data = robust_json_load(cs_content)
        (WORKSPACE_DIR / "client_secrets.json").write_text(json.dumps(cs_data, indent=2), encoding="utf-8")

    yt_content = os.getenv("YOUTUBE_TOKEN_JSON")
    if yt_content:
        yt_data = robust_json_load(yt_content)
        (WORKSPACE_DIR / "youtube_token.json").write_text(json.dumps(yt_data, indent=2), encoding="utf-8")


def write_status_md(rows):
    lines = [
        "# Vikram Betal / Twist.in.Kahani — Posting Status",
        "",
        "| ID | Story | Part | Date (IST) | YouTube | Instagram | Facebook | Links |",
        "|:---:|---|---|:---:|:---:|:---:|:---:|---|",
    ]
    for r in rows:
        links = []
        if r.get("youtube_url"):
            links.append(f"[YT]({r['youtube_url']})")
        if r.get("instagram_url"):
            links.append(f"[IG]({r['instagram_url']})")
        if r.get("facebook_url"):
            links.append(f"[FB]({r['facebook_url']})")
        link_str = " \\| ".join(links) if links else "Queued"
        lines.append(
            f"| #{r['clip_id']} | {r['story_name']} | {r['part']} | "
            f"{r['scheduled_date']} {r['scheduled_time_ist']} | "
            f"{r['youtube_status']} | {r['instagram_status']} | {r['facebook_status']} | {link_str} |"
        )
    STATUS_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Post next scheduled video immediately ignoring IST time")
    parser.add_argument(
        "--skip-youtube",
        action="store_true",
        default=os.getenv("SKIP_YOUTUBE", "true").strip().lower() not in ("0", "false", "no"),
        help="Stop/skip YouTube Shorts posting and only post to Instagram and Facebook (default: enabled)",
    )
    parser.add_argument(
        "--enable-youtube",
        action="store_true",
        help="Re-enable YouTube Shorts posting for this run",
    )
    args = parser.parse_args()
    if args.enable_youtube:
        args.skip_youtube = False

    ensure_secret_files()
    from preflight_check import run_preflight
    pf = run_preflight(mode="publish", skip_youtube=args.skip_youtube)
    if pf["status"] == "RED":
        print("[PRE-FLIGHT RED] Publishing blocked! Fix critical issues first:", flush=True)
        for blocker in pf["red_blockers"]:
            print(f"  - {blocker}", flush=True)
        sys.exit(2)

    from publish import upload_youtube_short, upload_instagram_reel, upload_facebook_video

    if not STATUS_CSV.exists():
        print("status.csv not found.")
        return

    with open(STATUS_CSV, "r", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
        fieldnames = list(rows[0].keys()) if rows else []

    seo_map = json.loads(SEO_JSON.read_text(encoding="utf-8"))
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")

    # Guard: max 1 video/day
    for r in rows:
        posted_today = (
            r.get("instagram_status") == "POSTED"
            or r.get("facebook_status") == "POSTED"
            or (not args.skip_youtube and r.get("youtube_status") == "POSTED")
        )
        if r.get("scheduled_date") == today_str and posted_today:
            print(f"Already posted today ({today_str}). Skipping to respect 1/day limit.")
            return

    target = None
    for r in rows:
        has_pending = (
            r.get("instagram_status") == "SCHEDULED"
            or r.get("facebook_status") == "SCHEDULED"
            or (not args.skip_youtube and r.get("youtube_status") == "SCHEDULED")
        )
        if has_pending:
            sched_dt = datetime.strptime(
                f"{r['scheduled_date']} {r['scheduled_time_ist']}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=IST)
            if args.force or now_ist >= sched_dt:
                target = r
                break
            else:
                print(f"Next video #{r['clip_id']} scheduled for {sched_dt.strftime('%Y-%m-%d %H:%M IST')}. Waiting.")
                return

    if not target:
        print("No pending scheduled videos in queue.")
        return

    rel_video = target["video_path"]
    seo_key = rel_video.replace("07_Export/", "", 1)
    meta = seo_map.get(seo_key, {})
    video_file = WORKSPACE_DIR / rel_video
    thumb_file = WORKSPACE_DIR / target["thumbnail_path"]

    print(f"Posting #{target['clip_id']}: {target['story_name']} ({target['part']})")

    # 1. YouTube Shorts (skipped when --skip-youtube / SKIP_YOUTUBE=true)
    if args.skip_youtube:
        print("[YouTube] Skipped (SKIP_YOUTUBE enabled — IG & FB only mode).")
        if target.get("youtube_status") == "SCHEDULED":
            target["youtube_status"] = "PAUSED"
    elif target.get("youtube_status") == "SCHEDULED":
        try:
            yt_res = upload_youtube_short(
                video_file,
                meta["yt_title"],
                meta["yt_description"],
                meta["yt_tags"],
                thumb_file,
            )
            target["youtube_status"] = "POSTED" if yt_res.get("ok") else "FAILED"
            target["youtube_url"] = yt_res.get("url", "")
        except Exception as e:
            print(f"[YouTube] Error: {e}")
            target["youtube_status"] = "FAILED"

    # 2. Instagram Reels (via raw.githubusercontent.com public URL)
    if target.get("instagram_status") == "SCHEDULED":
        repo = os.getenv("GITHUB_REPOSITORY", "")
        if repo:
            vid_url = f"https://raw.githubusercontent.com/{repo}/main/{quote(rel_video)}"
            cov_url = f"https://raw.githubusercontent.com/{repo}/main/{quote(target['thumbnail_path'])}"
            try:
                ig_res = upload_instagram_reel(vid_url, meta["ig_caption"], cov_url)
                target["instagram_status"] = "POSTED" if ig_res.get("ok") else "FAILED"
                target["instagram_url"] = ig_res.get("url", "")
                if not ig_res.get("ok"):
                    print(f"[Instagram] Error: {ig_res}")
            except Exception as e:
                print(f"[Instagram] Error: {e}")
                target["instagram_status"] = "FAILED"
        else:
            print("[Instagram] GITHUB_REPOSITORY not set; skipping IG public URL upload locally.")

    # 3. Facebook Page Video
    if target.get("facebook_status") == "SCHEDULED":
        try:
            fb_res = upload_facebook_video(video_file, meta["fb_caption"], thumb_file)
            target["facebook_status"] = "POSTED" if fb_res.get("ok") else "FAILED"
            target["facebook_url"] = fb_res.get("url", "")
            if not fb_res.get("ok"):
                print(f"[Facebook] Error: {fb_res}")
        except Exception as e:
            print(f"[Facebook] Error: {e}")
            target["facebook_status"] = "FAILED"

    with open(STATUS_CSV, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    write_status_md(rows)
    print("Updated status.csv and POSTING_STATUS.md")


if __name__ == "__main__":
    main()
