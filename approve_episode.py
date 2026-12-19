#!/usr/bin/env python3
"""
Automated Approval Gate for Vikram-Betal Daily Reels.
Combines:
  1. YT Agent Skill checks (`yt-script/hookscore.py`, `yt-package/title.py`) + `hook_checker.html`:
     - Hook & viral strength scoring on Part 1 & Part 2 opening lines
     - Question cliffhanger + Comment CTA check (Part 1)
     - Moral payoff + Next Story Teaser + Follow CTA check (Part 2)
     - YouTube Shorts Title & Thumbnail packaging lint (`yt-package/title.py`)
  2. Earshot Audio & AI Studio Media Suite checks (`librosa` + `ffprobe` + `ffmpeg ebur128` + `earshot measure` + `earshot llm`):
     - Duration gate: Part 1 <= 130s, Part 2 <= 130s, Combined Story <= 220s
     - Broadcast loudness (-16.5 to -11.8 LUFS), True Peak (<= -0.5 dBFS), zero clipping (<= 50 samples)
     - Dead-air check (no unintended silence gap > 1.3s) & Earshot natural vocal critique
  3. Google AI Studio Multimodal Video+Audio Review (`gemini-api files upload` + `analyze`):
     - Watches full 9:16 MP4 + listens to Madhura narration for 0-3s hook, story clarity, vocal naturalness,
       visual puppet clarity, caption sync, and viral readiness (>= 75/100).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import librosa
import numpy as np

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = Path(__file__).resolve().parent
SCRIPTS_DIR = HERE / "01_Scripts"
AUDIO_DIR = HERE / "05_Audio"
EXPORT_DIR = HERE / "07_Export"
HOOK_CHECKER_HTML = HERE / "hook_checker.html"

HOOKSCORE_PATH = Path(r"C:\Users\Dell\.gemini\config\plugins\youtube-agent\skills\yt-script\hookscore.py")
TITLE_PY_PATH = Path(r"C:\Users\Dell\.gemini\config\plugins\youtube-agent\skills\yt-package\title.py")
EARSHOT_BIN = shutil.which("earshot") or r"C:\Users\Dell\AppData\Local\Programs\Python\Python314\Scripts\earshot.exe"
GEMINI_API_BIN = shutil.which("gemini-api") or r"C:\Users\Dell\AppData\Local\Programs\gemini-api\gemini-api.exe"


def score_via_hook_checker_html(hook_text: str) -> dict[str, Any]:
    """Execute the exact scoreHookText() engine from hook_checker.html via Node.js."""
    if not HOOK_CHECKER_HTML.exists():
        return {"score": 0.0, "verdict": "MISSING_HTML"}
    html = HOOK_CHECKER_HTML.read_text(encoding="utf-8")
    m = re.search(r"(function scoreHookText\(raw\)\s*\{.*?\n\s{4}\})\n", html, re.S)
    if not m:
        return {"score": 0.0, "verdict": "PARSE_ERROR"}
    fn_code = m.group(1)
    node_js = (
        fn_code
        + "\nconst res = scoreHookText(process.argv[1]);\n"
        + "console.log(JSON.stringify(res));\n"
    )
    proc = subprocess.run(
        ["node", "-e", node_js, hook_text],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"score": 0.0, "verdict": "NODE_ERROR", "error": proc.stderr.strip()}
    out = json.loads(proc.stdout.strip())
    sc = float(out.get("score", 0.0))
    out["verdict"] = "Viral Potential" if sc >= 7.5 else ("Decent" if sc >= 5.0 else "Red Flag")
    return out


def _load_hookscore():
    if not HOOKSCORE_PATH.exists():
        return None
    spec = importlib.util.spec_from_file_location("yt_hookscore", str(HOOKSCORE_PATH))
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    return None


HINDI_CURIOSITY_RE = re.compile(
    r"(क्या|क्यों|कैसे|कौन|किस|अगर|जब|वरना|सच|राज़|शर्त|श्रापित|अचानक|\?|kya|kyon|kaise|kaun|agar|shart|raaz)",
    re.I,
)
HINDI_STAKES_RE = re.compile(
    r"(जान|मौत|मृत्यु|टुकड़े|सज़ा|ज़ुल्म|ख़तरा|अन्याय|बर्बाद|दोषी|पाप|चिता|लाश|jaan|maut|tukde|saza|zulm|doshi)",
    re.I,
)
HINDI_ADDRESS_RE = re.compile(r"(आप|तुम|तेरे|विक्रम|सुन|बोल|याद|aap|tum|tere|vikram|sun|bol)", re.I)


def score_story_hook(hindi_line: str, hinglish_line: str = "") -> dict[str, Any]:
    """Score Hindi/Hinglish hook using yt-script hookscore philosophy (5 properties + weakest-link verdict)."""
    hs = _load_hookscore()
    en_proxy = hinglish_line or hindi_line

    # Translate common Hinglish/Hindi storytelling anchors for hookscore.py lexical baseline
    proxy_words = en_proxy
    replacements = {
        r"\bkya\b": "what if",
        r"\bkaun\b": "who",
        r"\bjaan\b": "lose life",
        r"\bmaut\b": "die death",
        r"\bsaza\b": "cost risk",
        r"\bshart\b": "cost risk",
        r"\btukde\b": "die",
        r"\baap\b|\baapki\b|\baapke\b|\btum\b": "you your",
        r"\bvikram\b": "Vikram",
        r"\bbetal\b": "Betal",
        r"\bteen\b": "3",
        r"\bek\b": "1",
        r"\bdo\b": "2",
    }
    for pat, rep in replacements.items():
        proxy_words = re.sub(pat, rep, proxy_words, flags=re.I)

    base_verdict = 0
    base_formula = "Curiosity / Stakes Dilemma"
    if hs is not None:
        _, base_verdict, base_formula, _ = hs.score(proxy_words)

    words_hi = hindi_line.strip().split()
    n_words = len(words_hi)
    brevity = 100 if 8 <= n_words <= 24 else max(45, 100 - abs(n_words - 16) * 5)
    curiosity = min(100, 35 + len(HINDI_CURIOSITY_RE.findall(hindi_line + " " + hinglish_line)) * 22 + (18 if "?" in hindi_line else 0))
    stakes = min(100, 30 + len(HINDI_STAKES_RE.findall(hindi_line + " " + hinglish_line)) * 24)
    address = min(100, 35 + len(HINDI_ADDRESS_RE.findall(hindi_line + " " + hinglish_line)) * 24)
    specificity = min(100, 50 + (18 if re.search(r"(एक|दो|तीन|चार|3|2|1|सोम|मंगल|बुध|राजा|राजकुमारी|मटका|वैद्य|हिरण|दासी)", hindi_line) else 0) + (16 if "?" in hindi_line or "—" in hindi_line else 0))

    vals = [specificity, address, stakes, curiosity, brevity]
    hindi_verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    combined = max(hindi_verdict, round(0.75 * hindi_verdict + 0.25 * base_verdict))
    band = "STRONG" if combined >= 72 else "WORKABLE" if combined >= 55 else "WEAK"
    return {
        "hook_hindi": hindi_line,
        "hook_hinglish": hinglish_line,
        "score": combined,
        "band": band,
        "formula": base_formula,
        "properties": {
            "SPECIFICITY": specificity,
            "ADDRESS": address,
            "STAKES": stakes,
            "CURIOSITY": curiosity,
            "BREVITY": brevity,
        },
        "yt_hookscore_baseline": base_verdict,
    }


def _probe_media(mp4_path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", "-show_streams", str(mp4_path),
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffprobe failed on {mp4_path}: {proc.stderr}")
    data = json.loads(proc.stdout)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    dur = float(data.get("format", {}).get("duration", 0.0))
    return {
        "duration_s": round(dur, 2),
        "width": int(v_stream["width"]) if v_stream else 0,
        "height": int(v_stream["height"]) if v_stream else 0,
        "fps": v_stream.get("r_frame_rate") if v_stream else "",
        "video_codec": v_stream.get("codec_name") if v_stream else "",
        "audio_codec": a_stream.get("codec_name") if a_stream else "",
    }


def _measure_ebur128(mp4_or_mp3: Path) -> dict[str, float]:
    cmd = [
        "ffmpeg", "-nostats", "-i", str(mp4_or_mp3),
        "-filter_complex", "ebur128=peak=true", "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    txt = proc.stderr
    lufs_m = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", txt)
    tp_m = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", txt)
    lra_m = re.findall(r"LRA:\s*(\d+(?:\.\d+)?)\s*LU", txt)
    return {
        "integrated_lufs": float(lufs_m[-1]) if lufs_m else -99.0,
        "true_peak_dbfs": float(tp_m[-1]) if tp_m else 0.0,
        "lra_lu": float(lra_m[-1]) if lra_m else 0.0,
    }


def _check_dead_air(audio_path: Path) -> dict[str, Any]:
    y, sr = librosa.load(str(audio_path), sr=24000, mono=True)
    intervals = librosa.effects.split(y, top_db=36)
    max_gap_s = 0.0
    if len(intervals) > 1:
        for i in range(1, len(intervals)):
            gap = (intervals[i][0] - intervals[i - 1][1]) / sr
            if gap > max_gap_s:
                max_gap_s = gap
    peak = float(np.max(np.abs(y))) if len(y) else 0.0
    return {
        "duration_s": round(len(y) / sr, 2),
        "max_silence_gap_s": round(max_gap_s, 2),
        "sample_peak": round(peak, 4),
    }


def _extract_qa_frames(mp4_path: Path, out_dir: Path, prefix: str, duration_s: float) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    stamps = [
        ("hook", min(1.5, max(0.3, duration_s * 0.05))),
        ("mid", round(duration_s * 0.55, 2)),
        ("cta", max(0.5, round(duration_s - 1.8, 2))),
    ]
    paths: list[str] = []
    for label, ts in stamps:
        img = out_dir / f"{prefix}_{label}.png"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(ts), "-i", str(mp4_path), "-frames:v", "1", str(img)],
            check=False,
        )
        if img.exists():
            paths.append(str(img))
    return paths


def _run_cmd(cmd: list[str], timeout: int = 180) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.setdefault("PYTHONIOENCODING", "utf-8")
    env.setdefault("PYTHONUTF8", "1")
    return subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        env=env,
    )


def _extract_json_block(text: str) -> Any:
    raw = (text or "").strip()
    if not raw:
        return None
    fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", raw)
    if fenced:
        raw = fenced.group(1).strip()
    for ch_open, ch_close in (("{", "}"), ("[", "]")):
        s = raw.find(ch_open)
        e = raw.rfind(ch_close)
        if s != -1 and e != -1 and e > s:
            try:
                return json.loads(raw[s : e + 1])
            except Exception:
                pass
    try:
        return json.loads(raw)
    except Exception:
        return None


def _run_yt_title_lint(title: str, thumb: str) -> dict[str, Any]:
    if not TITLE_PY_PATH.exists() or not title:
        return {"skipped": True}
    cmd = [sys.executable, str(TITLE_PY_PATH), "--title", title, "--json"]
    if thumb:
        cmd.extend(["--thumb", thumb])
    try:
        res = _run_cmd(cmd, timeout=30)
        parsed = _extract_json_block(res.stdout)
        if isinstance(parsed, list) and parsed:
            return parsed[0]
        if isinstance(parsed, dict):
            return parsed
        return {"raw": res.stdout.strip()[:300]}
    except Exception as exc:
        return {"error": str(exc)}


def _run_earshot_audit(mp4_path: Path, part_label: str, run_llm: bool = True) -> dict[str, Any]:
    out: dict[str, Any] = {"measure": None, "llm_critique": None, "ok": True, "issues": []}
    if not Path(EARSHOT_BIN).exists() and shutil.which("earshot") is None:
        out["issues"].append(f"{part_label}: earshot binary not found")
        out["ok"] = False
        return out

    try:
        m_res = _run_cmd([EARSHOT_BIN, "measure", str(mp4_path), "--light", "--json"], timeout=120)
        m_json = _extract_json_block(m_res.stdout)
        if isinstance(m_json, dict):
            out["measure"] = {
                "lufs": m_json.get("lufs"),
                "true_peak_dbtp": m_json.get("true_peak_dbtp"),
                "lra_lu": m_json.get("lra_lu"),
                "dynamic_range_db": m_json.get("dynamic_range_db"),
                "clipped_samples": m_json.get("clipped_samples"),
                "digital_silence_frac": m_json.get("digital_silence_frac"),
                "noise_floor_dbfs": m_json.get("noise_floor_dbfs"),
                "summary": m_json.get("summary"),
            }
            if (m_json.get("clipped_samples") or 0) > 50:
                out["issues"].append(f"{part_label}: earshot clipping ({m_json.get('clipped_samples')} samples)")
            if (m_json.get("digital_silence_frac") or 0.0) > 0.15:
                out["issues"].append(f"{part_label}: excessive digital silence ({m_json.get('digital_silence_frac'):.2%})")
        else:
            out["issues"].append(f"{part_label}: earshot measure failed: {(m_res.stderr or m_res.stdout)[:200]}")
    except Exception as exc:
        out["issues"].append(f"{part_label}: earshot measure error: {exc}")

    if run_llm:
        prompt = (
            f"Evaluate this Vikram-Betal Hindi Katha YouTube Short ({part_label}) audio mix for viral retention. "
            "Check: (1) does the Hindi storyteller voice sound warm, expressive, and natural — NOT robotic or rushed?, "
            "(2) clarity & emotional pacing between narrator, Vikram, and Betal lines, "
            "(3) balance between voice, temple tanpura drone, and subtle transition SFX without distortion or dead air, "
            "(4) overall audio appeal (1-10)."
        )
        l_json = None
        last_err = ""
        for ear_model, ear_timeout in (("gemini-3.8-flash", 220), ("gemini-3.5-flash-lite", 180)):
            try:
                l_res = _run_cmd(
                    [
                        EARSHOT_BIN,
                        "llm",
                        str(mp4_path),
                        "--yes-upload",
                        "--no-cuts",
                        "--model",
                        ear_model,
                        "--prompt",
                        prompt,
                        "--json",
                    ],
                    timeout=ear_timeout,
                )
                parsed = _extract_json_block(l_res.stdout)
                if isinstance(parsed, dict):
                    cand_critique = parsed.get("critique") or parsed
                    if isinstance(cand_critique, dict) and cand_critique.get("overall") is not None:
                        l_json = parsed
                        break
                    last_err = str(parsed.get("summary") or l_res.stderr or l_res.stdout).strip()[:300]
                else:
                    last_err = (l_res.stderr or l_res.stdout).strip()[:300]
            except Exception as exc:
                last_err = str(exc)
        if isinstance(l_json, dict):
            critique = l_json.get("critique") or l_json
            ov_raw = critique.get("overall")
            ov_score = ov_raw.get("score") if isinstance(ov_raw, dict) else ov_raw
            out["llm_critique"] = {
                "overall": ov_raw,
                "scores": critique.get("scores"),
                "strengths": critique.get("strengths"),
                "issues": critique.get("issues"),
                "top_fixes": critique.get("top_fixes"),
                "summary": l_json.get("summary"),
            }
            if isinstance(ov_score, (int, float)) and ov_score < 5:
                out["issues"].append(f"{part_label}: earshot llm audio score too low ({ov_score}/10)")
        else:
            out["llm_critique"] = {"raw_error": last_err}
            out["issues"].append(f"{part_label}: earshot llm review failed ({last_err[:120]})")

    out["ok"] = len(out["issues"]) == 0
    return out


def _run_aistudio_video_review(
    mp4_path: Path, story_title: str, yt_title: str, part_label: str, model: str = "gemini-3.5-flash-lite"
) -> dict[str, Any]:
    if not Path(GEMINI_API_BIN).exists() and shutil.which("gemini-api") is None:
        return {"ok": False, "error": "gemini-api binary not found"}

    size_mb = mp4_path.stat().st_size / (1024 * 1024)
    uploaded_uri: str | None = None
    media_ref = str(mp4_path)

    if size_mb > 13.0:
        try:
            up_res = _run_cmd([GEMINI_API_BIN, "files", "upload", str(mp4_path), "--wait"], timeout=300)
        except Exception as exc:
            return {"ok": False, "error": f"files upload error: {exc}"}
        if up_res.returncode != 0:
            return {"ok": False, "error": f"files upload failed: {(up_res.stderr or up_res.stdout).strip()[:300]}"}
        m = re.search(r"(files/[A-Za-z0-9_-]+)", up_res.stdout)
        if not m:
            return {"ok": False, "error": f"unexpected files upload output: {up_res.stdout.strip()[:200]}"}
        uploaded_uri = m.group(1)
        media_ref = uploaded_uri

    part_role = (
        "Part 1 MUST end on Betal's curious riddle + 3 numbered options without giving away the answer."
        if part_label == "part_01"
        else "Part 2 MUST clearly recap the question, deliver King Vikram's wise verdict, and end with Betal escaping back to the tree + follow hook."
    )

    rubric = f"""Watch this entire 9:16 Vikram-Betal Shadow Puppet Hindi Katha Reel ({part_label}) AND listen closely to the voiceover as a viral YouTube Shorts & Instagram Reels strategist.
Story Title: "{story_title}"
YouTube Title: "{yt_title}"
Expected Structure: {part_role}

Evaluate strictly based on what you ACTUALLY SEE and HEAR in the video:
1. 0-3s Hook: Does Betal/narrator immediately grab curiosity in the first 3 seconds?
2. Story Clarity & Katha Feeling: Is the Hindi storytelling calm, easy to follow step-by-step without confusion or rushed pacing?
3. Vocal Naturalness: Does the Hindi narrator voice sound warm and expressive (human storyteller), NOT robotic?
4. Visual Clarity & Puppet Graphics: Clean golden-amber backlit shadow puppet theatre (no blue tint), crisp character/option tags aligned with what is being narrated, zero messy overlap?
5. Caption Sync: Are bottom Hinglish subtitles short, highlighted, readable above UI safe zones, and synced with speech?

Reply with ONLY valid JSON matching this exact schema:
{{
  "viral_score": <integer 0-100>,
  "verdict": "<VIRAL_PASS if >=75 and story/vocal/visual/captions ok, NEEDS_REWORK if 60-74, else REJECT>",
  "hook_0_3s_score": <integer 1-10>,
  "what_happens_in_0_3s": "<brief factual observation>",
  "story_clarity": <true or false>,
  "vocal_naturalness": <true or false>,
  "visual_clarity_ok": <true or false>,
  "caption_sync_ok": <true or false>,
  "strengths": ["<point 1>", "<point 2>"],
  "weaknesses": ["<point 1>"],
  "exact_fixes": ["<optional actionable improvement>"]
}}"""

    try:
        candidates = [model] + [m for m in ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-4-hydrogen") if m != model]
        last_err = ""
        for cand in candidates:
            try:
                an_res = _run_cmd([GEMINI_API_BIN, "analyze", "-i", media_ref, "-m", cand, rubric], timeout=120)
                if an_res.returncode == 0:
                    parsed = _extract_json_block(an_res.stdout)
                    if isinstance(parsed, dict):
                        parsed["ok"] = True
                        parsed["model"] = cand
                        return parsed
                    last_err = f"Non-JSON from {cand}: {an_res.stdout[:250]}"
                else:
                    last_err = (an_res.stderr or an_res.stdout).strip()[:300]
            except Exception as exc:
                last_err = str(exc)
            low_err = last_err.lower()
            if not any(code in low_err for code in ("429", "503", "rate_limit", "high demand", "timeout", "timed out", "unavailable", "deadline")):
                break
        return {"ok": False, "error": f"analyze failed: {last_err}"}
    finally:
        if uploaded_uri:
            try:
                _run_cmd([GEMINI_API_BIN, "files", "delete", uploaded_uri], timeout=60)
            except Exception:
                pass


def evaluate_story(story_id: str, run_ai: bool = True) -> dict[str, Any]:
    script_dir = SCRIPTS_DIR / story_id
    audio_dir = AUDIO_DIR / story_id
    export_dir = EXPORT_DIR / story_id

    meta = json.loads((script_dir / "story_meta.json").read_text(encoding="utf-8"))
    p1_lines = json.loads((script_dir / "part_01_script.json").read_text(encoding="utf-8"))
    p2_lines = json.loads((script_dir / "part_02_script.json").read_text(encoding="utf-8"))

    p1_caps = meta.get("captions_part1_hinglish", [])
    p2_caps = meta.get("captions_part2_hinglish", [])

    # 1. Viral Hook Checker HTML + YT Agent Hook & Packaging Validation
    p1_cap0 = p1_caps[0] if p1_caps else p1_lines[0]["text"]
    p2_cap0 = p2_caps[0] if p2_caps else p2_lines[0]["text"]
    p1_html_hook = score_via_hook_checker_html(p1_cap0)
    p2_html_hook = score_via_hook_checker_html(p2_cap0)
    p1_hook = score_story_hook(p1_lines[0]["text"], p1_caps[0] if p1_caps else "")
    p2_hook = score_story_hook(p2_lines[0]["text"], p2_caps[0] if p2_caps else "")

    p1_has_q = any(x["character"] == "BETAL" and ("?" in x["text"] or "？" in x["text"]) for x in p1_lines)
    p1_last = p1_lines[-1]["text"]
    p1_has_cta = any(k in p1_last for k in ("कमेंट", "राय", "पार्ट"))

    p2_has_verdict = any(x["character"] == "VIKRAM" for x in p2_lines)
    p2_last = p2_lines[-1]["text"]
    p2_has_follow = any(k in p2_last for k in ("फ़ॉलो", "फॉलो", "अगली"))

    yt_t1 = meta.get("yt_title_part1", meta.get("title", ""))
    yt_t2 = meta.get("yt_title_part2", meta.get("title", ""))
    th1 = meta.get("thumb_text_part1", "")
    th2 = meta.get("thumb_text_part2", "")
    packaging_ok = len(yt_t1) <= 65 and len(yt_t2) <= 65 and len(th1.split()) <= 4 and len(th2.split()) <= 4
    pack1 = _run_yt_title_lint(yt_t1, th1)
    pack2 = _run_yt_title_lint(yt_t2, th2)

    # 2. Earshot + AI Studio Media Suite Audio & Video QA
    parts_qa: dict[str, Any] = {}
    earshot_qa: dict[str, Any] = {}
    aistudio_qa: dict[str, Any] = {}
    total_video_s = 0.0
    failures: list[str] = []

    for part, yt_title in (("part_01", yt_t1), ("part_02", yt_t2)):
        mp4 = export_dir / f"{part}.mp4"
        mp3 = audio_dir / f"{part}_voiceover.mp3"
        if not mp4.exists():
            failures.append(f"Missing rendered video: {mp4}")
            continue
        probe = _probe_media(mp4)
        loud = _measure_ebur128(mp4)
        dead = _check_dead_air(mp3 if mp3.exists() else mp4)
        frames = _extract_qa_frames(mp4, export_dir / "qa_frames", part, probe["duration_s"])
        ear_res = _run_earshot_audit(mp4, part, run_llm=run_ai)
        ai_res = (
            _run_aistudio_video_review(mp4, meta.get("title", story_id), yt_title, part)
            if run_ai
            else {"skipped": True, "ok": True}
        )

        total_video_s += probe["duration_s"]
        if probe["width"] != 1080 or probe["height"] != 1920:
            failures.append(f"{part}: expected 1080x1920, got {probe['width']}x{probe['height']}")
        if probe["duration_s"] > 130.0:
            failures.append(f"{part}: duration {probe['duration_s']}s exceeds 130s limit")
        if not (-16.5 <= loud["integrated_lufs"] <= -11.8):
            failures.append(f"{part}: loudness {loud['integrated_lufs']} LUFS out of [-16.5, -11.8]")
        if loud["true_peak_dbfs"] > -0.5:
            failures.append(f"{part}: true peak {loud['true_peak_dbfs']} dBFS too hot")
        if dead["max_silence_gap_s"] > 1.3:
            failures.append(f"{part}: dead air gap {dead['max_silence_gap_s']}s > 1.3s")
        if not ear_res.get("ok"):
            failures.extend(ear_res.get("issues", [f"{part}: earshot failed"]))

        if run_ai:
            if not ai_res.get("ok"):
                failures.append(f"{part} AI Studio: {ai_res.get('error', 'review failed')}")
            else:
                vscore = ai_res.get("viral_score", 0)
                if not isinstance(vscore, (int, float)) or vscore < 75:
                    failures.append(f"{part} AI Studio viral_score {vscore}/100 < 75")
                for flag, label in (
                    ("story_clarity", "story clarity issue"),
                    ("vocal_naturalness", "robotic or unnatural vocal delivery"),
                    ("visual_clarity_ok", "visual clarity / overlap defect"),
                    ("caption_sync_ok", "caption sync defect"),
                ):
                    if ai_res.get(flag) is False:
                        failures.append(f"{part} AI Studio flagged {label}")

        parts_qa[part] = {
            "video": probe,
            "loudness": loud,
            "audio_qa": dead,
            "qa_frames": frames,
        }
        earshot_qa[part] = ear_res
        aistudio_qa[part] = ai_res

    if total_video_s > 220.0:
        failures.append(f"Combined story duration {total_video_s:.2f}s exceeds 220s max limit")
    if p1_hook["score"] < 55:
        failures.append(f"Part 1 hook score {p1_hook['score']} too weak (<55)")
    if p2_hook["score"] < 55:
        failures.append(f"Part 2 hook score {p2_hook['score']} too weak (<55)")
    if float(p1_html_hook.get("score", 0.0)) < 7.0:
        failures.append(f"Part 1 Viral Hook Checker score {p1_html_hook.get('score')}/10 < 7.0")
    if float(p2_html_hook.get("score", 0.0)) < 6.5:
        failures.append(f"Part 2 Viral Hook Checker score {p2_html_hook.get('score')}/10 < 6.5")
    if not (p1_has_q and p1_has_cta):
        failures.append("Part 1 missing engaging Betal '?' question or Comment CTA")
    if not (p2_has_verdict and p2_has_follow):
        failures.append("Part 2 missing Vikram verdict or Follow-for-next-story CTA")
    if not packaging_ok:
        failures.append("YouTube title (>65 chars) or thumbnail text (>4 words) exceeds packaging limit")

    verdict = "PASS" if not failures else "FAIL"
    report = {
        "story_id": story_id,
        "title": meta.get("title"),
        "verdict": verdict,
        "combined_duration_s": round(total_video_s, 2),
        "viral_hook_checker_html": {
            "part_01": p1_html_hook,
            "part_02": p2_html_hook,
        },
        "yt_agent_audit": {
            "part_01_hook": p1_hook,
            "part_02_hook": p2_hook,
            "part_01_question_and_cta_ok": p1_has_q and p1_has_cta,
            "part_02_verdict_and_follow_ok": p2_has_verdict and p2_has_follow,
            "packaging_ok": packaging_ok,
            "packaging_part1": pack1,
            "packaging_part2": pack2,
            "yt_title_part1": yt_t1,
            "yt_title_part2": yt_t2,
            "thumb_text_part1": th1,
            "thumb_text_part2": th2,
        },
        "earshot_qa": earshot_qa,
        "aistudio_multimodal_qa": aistudio_qa,
        "media_suite_qa": parts_qa,
        "failures": failures,
    }

    report_path = export_dir / "approval_report.json"
    export_dir.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run YT Agent + Earshot + AI Studio Viral Approval Gate")
    parser.add_argument("--story-id", required=True, help="Story_XX id (e.g., Story_02)")
    parser.add_argument("--no-ai-review", action="store_true", help="Skip Earshot LLM and Gemini AI Studio video review")
    args = parser.parse_args()
    rep = evaluate_story(args.story_id, run_ai=not args.no_ai_review)
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    print(f"\nVERDICT: {rep['verdict']}")
    if rep["verdict"] != "PASS":
        sys.exit(1)


if __name__ == "__main__":
    main()
