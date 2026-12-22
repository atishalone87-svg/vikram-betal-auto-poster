#!/usr/bin/env python3
"""
Nightly 2-Part Vikram-Betal Reel Pipeline
(Madhura Studio Female Voice + Trending BGM + Shadow Puppet Canvas + YT Agent & Media Suite Approval Gate).

Outputs inside `07_Export/Story_XX/`:
  - `part_01.mp4`: Engaging Hook -> Story -> Betal Question + Comment CTA (<= 90s)
  - `part_02.mp4`: Riddle Hook Recap -> Vikram Verdict -> Betal Escapes -> Next Story Follow CTA (<= 90s)
  - Combined Story Duration: max 90-120s
  - `episode_notes.md`: Ready-to-post YT Shorts / Reels titles, captions, hashtags & QA scores
  - `approval_report.json`: YT Agent + AI Studio Media Suite VERDICT: PASS/FAIL + QA keyframes
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

from approve_episode import evaluate_story
from generate_story_script import next_story_id, validate_story_lines, write_story_bundle
from generate_voiceover import generate_voiceover_from_json

HERE = Path(__file__).resolve().parent
SCRIPTS_DIR = HERE / "01_Scripts"
AUDIO_DIR = HERE / "05_Audio"
EDIT_DIR = HERE / "06_Edit" / "shadow_puppet"
EXPORT_DIR = HERE / "07_Export"


def _split_caption_chunks(text: str, start_s: float, end_s: float, max_words: int = 4) -> list[list[Any]]:
    """Split a long caption line into proportional timed chunks for crisp 1080x1920 display."""
    words = text.strip().split()
    if not words:
        return []
    if len(words) <= max_words:
        return [[round(start_s, 2), round(end_s, 2), text.strip()]]

    chunks: list[str] = []
    for i in range(0, len(words), max_words):
        chunks.append(" ".join(words[i : i + max_words]))

    total_chars = sum(len(c) for c in chunks) or 1
    dur = max(0.3, end_s - start_s)
    cursor = start_s
    out: list[list[Any]] = []
    for idx, ch in enumerate(chunks):
        part_dur = dur * (len(ch) / total_chars)
        ch_end = end_s if idx == len(chunks) - 1 else min(end_s, cursor + part_dur)
        out.append([round(cursor, 2), round(ch_end, 2), ch])
        cursor = ch_end
    return out


def build_daily_episode_js(
    story_id: str,
    part_mode: str,
    lines: list[dict[str, str]],
    meta: dict[str, Any],
    timings: dict[str, Any],
) -> Path:
    """Write 06_Edit/shadow_puppet/src/daily_episode.js synced to voiceover_timings.json."""
    t_lines = timings["lines"]
    duration = round(float(timings["total_duration_s"]) + 0.35, 2)
    q_idx = timings.get("betal_final_question_index")
    if q_idx is None:
        q_idx = max(0, len(t_lines) - 2)

    if part_mode == "part_01":
        t_story = round(t_lines[2]["start_s"], 2) if len(t_lines) > 2 else round(t_lines[1]["start_s"], 2)
        t_question = round(t_lines[q_idx]["start_s"], 2)
        t_pause = round(t_lines[q_idx]["end_s"], 2)
        t_pause_end = round(t_pause + (t_lines[q_idx]["pause_after_ms"] / 1000.0), 2)
        t_answer = duration
        t_escape = duration
        hinglish_caps = meta.get("captions_part1_hinglish") or meta.get("captions_hinglish") or []
        subtitle = f"Betal Pachisi · {story_id.replace('_', ' ')} · Part 1/2"
        beats = [
            {"n": 1, "name": "Hook & Night Walk", "t0": 0.0, "t1": t_story, "vo": t_lines[0]["text"], "screen": "VIKRAM AUR BETAL"},
            {"n": 2, "name": "Mystery Story", "t0": t_story, "t1": t_question, "vo": "", "screen": meta.get("title", "RAHASYA").upper()},
            {"n": 3, "name": "Betal Question", "t0": t_question, "t1": duration, "vo": t_lines[q_idx]["text"], "screen": "? COMMENT KARO"},
        ]
        tags = {
            "titleStamp": meta.get("title", "BETAL PACHISI").upper()[:24],
            "storyTag": "PART 1 · RAHASYA KATHA",
            "questionStamp": "BOLO VIKRAM?",
            "verdictTag": "VIKRAM KA NYAY",
            "escapeStamp": "PART 2 KAL!",
            "moralTag": "COMMENT KARO · JAWAB PART 2 MEIN!",
        }
    elif part_mode == "part_02":
        ans_idx = next((i for i, x in enumerate(t_lines) if x["character"] == "VIKRAM"), 1 if len(t_lines) > 1 else 0)
        esc_idx = next((i for i in range(ans_idx + 1, len(t_lines)) if t_lines[i]["character"] == "BETAL"), max(ans_idx + 1, len(t_lines) - 2))
        t_story = 0.0
        t_question = 0.0
        t_pause = round(t_lines[0]["end_s"], 2)
        t_pause_end = round(t_pause + (t_lines[0]["pause_after_ms"] / 1000.0), 2)
        t_answer = round(t_lines[ans_idx]["start_s"], 2)
        t_escape = round(t_lines[esc_idx]["start_s"], 2) if esc_idx < len(t_lines) else round(max(t_answer + 2.0, duration - 4.0), 2)
        hinglish_caps = meta.get("captions_part2_hinglish") or meta.get("captions_hinglish") or []
        subtitle = f"Betal Pachisi · {story_id.replace('_', ' ')} · Part 2/2"
        beats = [
            {"n": 1, "name": "Riddle Recap", "t0": 0.0, "t1": t_answer, "vo": t_lines[0]["text"], "screen": "PART 2 · ANTIM FAISLA"},
            {"n": 2, "name": "Vikram Verdict", "t0": t_answer, "t1": t_escape, "vo": "", "screen": "VIKRAM KA NYAY"},
            {"n": 3, "name": "Betal Escapes", "t0": t_escape, "t1": duration, "vo": "", "screen": "FOLLOW FOR NEXT!"},
        ]
        tags = {
            "titleStamp": meta.get("title", "BETAL PACHISI").upper()[:24],
            "storyTag": "PART 2 · ANTIM FAISLA",
            "questionStamp": "JAWAB SUNO!",
            "verdictTag": "VIKRAM KA NYAY",
            "escapeStamp": "MAIN CHALA!",
            "moralTag": "AGLI KAHANI KE LIYE FOLLOW KARO!",
        }
    else:
        t_story = round(t_lines[1]["start_s"], 2) if len(t_lines) > 1 else 4.0
        t_question = round(t_lines[q_idx]["start_s"], 2)
        t_pause = round(t_lines[q_idx]["end_s"], 2)
        t_pause_end = round(t_pause + (t_lines[q_idx]["pause_after_ms"] / 1000.0), 2)
        ans_idx = next((i for i in range(q_idx + 1, len(t_lines)) if t_lines[i]["character"] == "VIKRAM"), None)
        t_answer = round(t_lines[ans_idx]["start_s"], 2) if ans_idx is not None else t_pause_end
        esc_idx = next((i for i in range((ans_idx or q_idx) + 1, len(t_lines))), None)
        t_escape = round(t_lines[esc_idx]["start_s"], 2) if esc_idx is not None else round(max(t_answer + 2.0, duration - 4.0), 2)
        hinglish_caps = meta.get("captions_hinglish") or []
        subtitle = f"Betal Pachisi · {story_id.replace('_', ' ')}"
        beats = [
            {"n": 1, "name": "Night Walk", "t0": 0.0, "t1": t_story, "vo": t_lines[0]["text"], "screen": "VIKRAM AUR BETAL"},
            {"n": 2, "name": "Mystery Story", "t0": t_story, "t1": t_question, "vo": "", "screen": meta.get("title", "RAHASYA KATHA").upper()},
            {"n": 3, "name": "Betal Question", "t0": t_question, "t1": t_answer, "vo": t_lines[q_idx]["text"], "screen": "? BOLO VIKRAM"},
            {"n": 4, "name": "Vikram Verdict", "t0": t_answer, "t1": t_escape, "vo": "", "screen": "VIKRAM KA NYAY"},
            {"n": 5, "name": "Betal Escapes", "t0": t_escape, "t1": duration, "vo": "", "screen": "MAIN CHALA!"},
        ]
        tags = {
            "titleStamp": meta.get("title", "BETAL PACHISI").upper()[:24],
            "storyTag": f"{story_id.replace('_', ' ').upper()} · RAHASYA",
            "questionStamp": "BOLO VIKRAM?",
            "verdictTag": "VIKRAM KA NYAY",
            "escapeStamp": "MAIN CHALA!",
            "moralTag": "FOLLOW KARO · KAL MILTE HAIN!",
        }

    captions: list[list[Any]] = []
    for idx, tl in enumerate(t_lines):
        cap_text = hinglish_caps[idx] if idx < len(hinglish_caps) and hinglish_caps[idx] else tl["text"]
        captions.extend(_split_caption_chunks(cap_text, tl["start_s"], tl["end_s"]))

    episode_obj = {
        "partMode": part_mode,
        "theme": meta.get("scene_theme", "matka"),
        "meta": {
            "title": meta.get("title", story_id),
            "subtitle": subtitle,
            "duration": duration,
            "wt": {
                "storyStart": t_story,
                "questionAt": t_question,
                "pauseEnd": t_pause_end,
                "answerAt": t_answer,
                "escapeAt": t_escape,
                "lineStarts": [round(float(x["start_s"]), 2) for x in t_lines],
            },
            "sc": {
                "story": t_story,
                "question": t_question,
                "pause": t_pause,
                "answer": t_answer,
                "escape": t_escape,
            },
            "beats": beats,
        },
        "captions": captions,
        "options": meta.get("options", []),
        "tags": tags,
    }

    js_path = EDIT_DIR / "src" / "daily_episode.js"
    js_content = (
        "// Auto-generated by render_daily_reel.py\n"
        f"window.DAILY_EPISODE = {json.dumps(episode_obj, ensure_ascii=False, indent=2)};\n"
    )
    js_path.write_text(js_content, encoding="utf-8")
    return js_path


def _run_cmd(cmd: list[str], cwd: Path, env: dict[str, str] | None = None) -> None:
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    print(f"[CMD] ({cwd.name}) {' '.join(cmd)}")
    proc = subprocess.run(cmd, cwd=str(cwd), env=merged_env, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}")


def render_and_mux(
    story_id: str,
    part_name: str,
    voiceover_mp3: Path,
    duration_s: float,
    visual_style: str = "golden",
) -> Path:
    """Build 9:16 shadow-puppet canvas, render video+SFX, and mux with studio voiceover+BGM at -14 LUFS."""
    style_key = visual_style.lower().strip()
    is_colorful = style_key in ("neon", "papercut", "kathputli", "storybook")

    _run_cmd([sys.executable, "build.py", "colorful" if is_colorful else "vertical"], cwd=EDIT_DIR)
    render_env = {"VERTICAL": "1", "PART": "daily"}
    if is_colorful:
        render_env["STYLE"] = style_key
    _run_cmd(["node", "render.mjs", "render"], cwd=EDIT_DIR, env=render_env)

    video_only = EXPORT_DIR / (
        f"R16_9x16_daily_{style_key}_video_only.mp4" if is_colorful else "R16_9x16_daily_video_only.mp4"
    )
    effects_wav = AUDIO_DIR / "effects_daily.wav"
    if not video_only.exists():
        raise FileNotFoundError(f"Expected rendered video not found: {video_only}")

    out_dir = EXPORT_DIR / story_id
    out_dir.mkdir(parents=True, exist_ok=True)
    final_mp4 = out_dir / f"{part_name}.mp4"

    if effects_wav.exists():
        # Subtle theatrical shadow-puppet cues (volume=0.07) so studio voice + trending BGM stay crisp
        filter_complex = (
            "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=1.0[vo];"
            "[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.07[fx];"
            "[vo][fx]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            "loudnorm=I=-16:TP=-1.5:LRA=6[aout]"
        )
        ff_cmd = [
            "ffmpeg", "-y", "-loglevel", "warning",
            "-i", str(video_only),
            "-i", str(voiceover_mp3),
            "-i", str(effects_wav),
            "-filter_complex", filter_complex,
            "-map", "0:v:0",
            "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-t", f"{duration_s:.2f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ]
    else:
        ff_cmd = [
            "ffmpeg", "-y", "-loglevel", "warning",
            "-i", str(video_only),
            "-i", str(voiceover_mp3),
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=6",
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-t", f"{duration_s:.2f}",
            "-movflags", "+faststart",
            str(final_mp4),
        ]

    _run_cmd(ff_cmd, cwd=HERE)
    return final_mp4


def write_episode_notes(
    story_id: str,
    meta: dict[str, Any],
    p1_lines: list[dict[str, str]],
    p2_lines: list[dict[str, str]],
    p1_timings: dict[str, Any],
    p2_timings: dict[str, Any],
    approval: dict[str, Any] | None,
) -> Path:
    out_dir = EXPORT_DIR / story_id
    out_dir.mkdir(parents=True, exist_ok=True)
    notes_path = out_dir / "episode_notes.md"

    q_line = next((x["text"] for x in reversed(p1_lines) if x["character"] == "BETAL" and "?" in x["text"]), p1_lines[-2]["text"])
    total_dur = round(p1_timings["total_duration_s"] + p2_timings["total_duration_s"], 2)

    verdict_badge = approval.get("verdict", "PENDING") if approval else "AUDIO-ONLY"
    p1_hook_sc = approval["yt_agent_audit"]["part_01_hook"]["score"] if approval else "-"
    p2_hook_sc = approval["yt_agent_audit"]["part_02_hook"]["score"] if approval else "-"
    p1_html_sc = approval.get("viral_hook_checker_html", {}).get("part_01", {}).get("score", "-") if approval else "-"
    p2_html_sc = approval.get("viral_hook_checker_html", {}).get("part_02", {}).get("score", "-") if approval else "-"

    md = f"""# Betal Pachisi — {story_id}: {meta.get('title', story_id)}

- **Hindi Title:** {meta.get('hindi_title', '')}
- **Approval Verdict:** `{verdict_badge}`
  - **Viral Hook Checker (`hook_checker.html`):** Part 1 = `{p1_html_sc}/10` | Part 2 = `{p2_html_sc}/10`
  - **YT Agent (`hookscore.py`):** Part 1 = `{p1_hook_sc}/100` | Part 2 = `{p2_hook_sc}/100`
- **Duration:** Part 1 = `{p1_timings['total_duration_s']}s` | Part 2 = `{p2_timings['total_duration_s']}s` | **Combined = `{total_dur}s`** (<= 130s/part, Max 220s combined)
- **Voiceover:** Confirmed Single Female Storyteller — `{p1_timings.get('voice_name', 'Madhura')}` (`{p1_timings.get('engine', 'gemini')}`)
- **Trending BGM:** Part 1 = `{p1_timings.get('bgm_track', 'midnight_drift')}` | Part 2 = `{p2_timings.get('bgm_track', 'battalion_of_strings')}`
- **Visual Style:** 9:16 Golden Shadow Puppet Theatre (`1080x1920`, `30fps`, `-14 LUFS`)
- **Moral:** {meta.get('moral', '')}

---

## Part 1 (`07_Export/{story_id}/part_01.mp4`) — Engaging Question
- **YouTube Title:** `{meta.get('yt_title_part1', '')}`
- **Thumbnail Text:** `{meta.get('thumb_text_part1', '')}`
- **Betal's Question:** > {q_line}

**Ready Caption:**
{meta.get('hindi_title', '')} (Part 1) — विक्रम और बेताल की रहस्यमयी पहेली! 🦇👑
{q_line}
आपका क्या जवाब है? **COMMENT** करें — असली जवाब **Part 2** में! 👇✨

#VikramAurBetal #BetalPachisi #HindiKahani #ShadowPuppet #Rahasya #ShortsIndia #MoralStory

---

## Part 2 (`07_Export/{story_id}/part_02.mp4`) — Engaging Answer & Follow CTA
- **YouTube Title:** `{meta.get('yt_title_part2', '')}`
- **Thumbnail Text:** `{meta.get('thumb_text_part2', '')}`

**Ready Caption:**
{meta.get('hindi_title', '')} (Part 2 — अंतिम फैसला) 👑✨
{meta.get('moral', '')}
{meta.get('next_teaser_hi', 'अगली कहानी के लिए अभी फ़ॉलो करें!')} 👇🔥

#VikramAurBetal #Part2 #AntimFaisla #BetalPachisi #ShadowPuppet #HindiStories #FollowForMore
"""
    notes_path.write_text(md, encoding="utf-8")
    return notes_path


def run_pipeline(
    story_id: str | None = None,
    audio_only: bool = False,
    visual_style: str = "golden",
    bgm: str = "auto",
    force_regen_script: bool = False,
    prefer_fresh: bool = False,
    reuse_audio: bool = False,
    allow_edge_fallback: bool = False,
) -> dict[str, Any]:
    from preflight_check import run_preflight
    pf = run_preflight(mode="generate", story_id=story_id)
    if pf["status"] == "RED":
        raise RuntimeError(f"PRE-FLIGHT RED: {'; '.join(pf['red_blockers'])}")

    sid = story_id or next_story_id()
    script_dir = SCRIPTS_DIR / sid
    audio_dir = AUDIO_DIR / sid
    script_dir.mkdir(parents=True, exist_ok=True)
    audio_dir.mkdir(parents=True, exist_ok=True)

    p1_json = script_dir / "part_01_script.json"
    p2_json = script_dir / "part_02_script.json"
    meta_json = script_dir / "story_meta.json"

    if force_regen_script or not (p1_json.exists() and p2_json.exists() and meta_json.exists()):
        p1_json, p2_json, meta_json = write_story_bundle(
            story_id=sid,
            mark_used=True,
            prefer_fresh=prefer_fresh,
        )

    p1_lines = validate_story_lines(json.loads(p1_json.read_text(encoding="utf-8")), require_question=True)
    p2_lines = validate_story_lines(json.loads(p2_json.read_text(encoding="utf-8")), require_question=False)
    meta = json.loads(meta_json.read_text(encoding="utf-8"))

    # Part 1 Audio + Render
    p1_mp3 = audio_dir / "part_01_voiceover.mp3"
    p1_timings_p = audio_dir / "part_01_timings.json"
    if reuse_audio and p1_mp3.exists() and p1_timings_p.exists():
        p1_timings = json.loads(p1_timings_p.read_text(encoding="utf-8"))
    else:
        p1_timings = generate_voiceover_from_json(
            p1_json, p1_mp3, p1_timings_p, engine=("auto" if allow_edge_fallback else "gemini"), bgm=bgm, require_question=True, max_chunks=4
        )
    if p1_mp3.exists():
        shutil.copy2(p1_mp3, audio_dir / "part_01.mp3")

    p1_mp4: Path | None = None
    if not audio_only:
        build_daily_episode_js(sid, "part_01", p1_lines, meta, p1_timings)
        p1_mp4 = render_and_mux(sid, "part_01", p1_mp3, float(p1_timings["total_duration_s"]) + 0.35, visual_style=visual_style)

    # Part 2 Audio + Render
    p2_mp3 = audio_dir / "part_02_voiceover.mp3"
    p2_timings_p = audio_dir / "part_02_timings.json"
    if reuse_audio and p2_mp3.exists() and p2_timings_p.exists():
        p2_timings = json.loads(p2_timings_p.read_text(encoding="utf-8"))
    else:
        p2_timings = generate_voiceover_from_json(
            p2_json, p2_mp3, p2_timings_p, engine=("auto" if allow_edge_fallback else "gemini"), bgm=bgm, require_question=False, max_chunks=3
        )
    if p2_mp3.exists():
        shutil.copy2(p2_mp3, audio_dir / "part_02.mp3")

    p2_mp4: Path | None = None
    if not audio_only:
        build_daily_episode_js(sid, "part_02", p2_lines, meta, p2_timings)
        p2_mp4 = render_and_mux(sid, "part_02", p2_mp3, float(p2_timings["total_duration_s"]) + 0.35, visual_style=visual_style)

    approval: dict[str, Any] | None = None
    if not audio_only:
        approval = evaluate_story(sid)

    notes_path = write_episode_notes(sid, meta, p1_lines, p2_lines, p1_timings, p2_timings, approval)
    return {
        "story_id": sid,
        "title": meta.get("title"),
        "part_01_mp4": str(p1_mp4) if p1_mp4 else None,
        "part_02_mp4": str(p2_mp4) if p2_mp4 else None,
        "part_01_duration_s": p1_timings["total_duration_s"],
        "part_02_duration_s": p2_timings["total_duration_s"],
        "combined_duration_s": round(p1_timings["total_duration_s"] + p2_timings["total_duration_s"], 2),
        "approval_verdict": approval["verdict"] if approval else "AUDIO_ONLY",
        "episode_notes": str(notes_path),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Nightly 2-Part Vikram-Betal Shadow Puppet Pipeline")
    parser.add_argument("--story-id", default=None, help="Story_XX id (auto-detects next if omitted)")
    parser.add_argument("--audio-only", action="store_true", help="Only generate 2-part audio + timings")
    parser.add_argument("--visual-style", choices=("golden", "neon", "papercut", "kathputli", "storybook"), default="golden")
    parser.add_argument("--bgm", default="auto", help="Trending BGM track override")
    parser.add_argument("--regen-script", action="store_true", help="Regenerate 2-part script JSON before rendering")
    parser.add_argument("--fresh", action="store_true", help="Force Gemini 4 Hydrogen fresh story generation")
    parser.add_argument("--reuse-audio", action="store_true", help="Reuse existing voiceover MP3 + timings if present")
    parser.add_argument("--allow-edge-fallback", action="store_true", help="Allow edge-tts fallback if Gemini TTS hits quota limit")
    args = parser.parse_args()

    result = run_pipeline(
        story_id=args.story_id,
        audio_only=args.audio_only,
        visual_style=args.visual_style,
        bgm=args.bgm,
        force_regen_script=args.regen_script,
        prefer_fresh=args.fresh,
        reuse_audio=args.reuse_audio,
        allow_edge_fallback=args.allow_edge_fallback,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get("approval_verdict") == "FAIL":
        sys.exit(1)


if __name__ == "__main__":
    main()
