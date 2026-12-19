#!/usr/bin/env python3
"""
Studio-Grade Single Female Storyteller Voiceover Generator (`Madhura` via Gemini 3.8 Flash TTS + Trending BGM Mix).

Features:
  - Confirmed Single Female Storyteller (`voice_e9z1gb7henh2` — Madhura Hindi Storyteller):
      * Zero `atempo` stretching (preserves 100% natural human voice timbre per ai-studio-media-suite)
      * Broadcast studio vocal polish (warm chest body, crisp presence, silky air, soft compression, subtle booth warmth)
      * Expressive beat-level `speech_metadata.style` acting directions across Narrator, Betal, and Vikram lines
      * Auto-fallback: `gemini-3.8-flash-tts` -> `gemini-3.8-flash-lite-tts` (on 429) -> `edge-tts` (`hi-IN-SwaraNeural`)
  - Trending Engaging Background Music + Local SFX (`05_Audio/bgm/` + `assets/sfx/`):
      * Envelope-ducked trending BGM (viral rhythmic pulse beneath narration, swells on hooks & transitions, drop-cut before Betal's ultimatum)
      * Hook impact, speaker-cut whooshes, twist booms, riser into Betal's question, and `-14 LUFS` broadcast mastering
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import edge_tts
import librosa
import numpy as np
import soundfile as sf
from pydub import AudioSegment
from pydub.silence import detect_leading_silence

from generate_story_script import validate_story_lines

HERE = Path(__file__).resolve().parent
SFX_ROOT = HERE.parent / "assets" / "sfx"
BGM_ROOT = HERE / "05_Audio" / "bgm"


def _load_env_defaults() -> None:
    """Load `.env` files, letting project `.env` override stale shell GEMINI_API_KEY/GEMINI_VOICE_* values."""
    # Load parent first, then local HERE/.env so local overrides parent
    for env_path in (HERE.parent / ".env", HERE / ".env"):
        if not env_path.exists():
            continue
        for raw_line in env_path.read_text(encoding="utf-8-sig").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if not k:
                continue
            if k == "GEMINI_API_KEY" or k.startswith("GEMINI_VOICE_") or k.startswith("GEMINI_TTS_") or k not in os.environ:
                os.environ[k] = v


_load_env_defaults()

GEMINI_TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
GEMINI_TTS_FALLBACK_MODEL = os.environ.get("GEMINI_TTS_FALLBACK_MODEL", "gemini-3.8-flash-lite-tts")
MADHURA_VOICE_ID = os.environ.get("GEMINI_VOICE_NARRATOR", "voice_e9z1gb7henh2")

GEMINI_VOICES: dict[str, str] = {
    "NARRATOR": MADHURA_VOICE_ID,
    "VIKRAM": os.environ.get("GEMINI_VOICE_VIKRAM", MADHURA_VOICE_ID),
    "BETAL": os.environ.get("GEMINI_VOICE_BETAL", MADHURA_VOICE_ID),
}

# Broadcast studio vocal chain — zero `atempo` stretching so human warmth stays 100% intact.
STUDIO_VOCAL_AF = (
    "highpass=f=82,"
    "equalizer=f=210:t=q:w=1.1:g=2.2,"
    "equalizer=f=1350:t=q:w=1.0:g=1.4,"
    "equalizer=f=3000:t=q:w=1.1:g=2.8,"
    "treble=g=1.8:f=7500,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=100:makeup=2.2,"
    "aecho=0.95:0.96:12:0.04"
)

EDGE_STUDIO_AF = (
    "highpass=f=90,"
    "equalizer=f=230:t=q:w=1.1:g=2.8,"
    "equalizer=f=2900:t=q:w=1.1:g=2.2,"
    "treble=g=1.4:f=6800,"
    "acompressor=threshold=-17dB:ratio=3.0:attack=10:release=100:makeup=2.3,"
    "aecho=0.93:0.95:14:0.04"
)

VOICE_PROFILES: dict[str, dict[str, Any]] = {
    "NARRATOR": {
        "voice": "hi-IN-SwaraNeural",
        "base_rate": 8,
        "base_pitch": 0,
        "gemini_style": (
            "Warm, velvety, studio-mic young Indian female storyteller, brisk and gripping Hindi katha cadence, "
            "natural human breath, intimate podcast studio clarity, zero robotic tone"
        ),
        "gemini_af": STUDIO_VOCAL_AF,
        "ffmpeg_af": EDGE_STUDIO_AF,
    },
    "VIKRAM": {
        "voice": "hi-IN-SwaraNeural",
        "base_rate": 4,
        "base_pitch": -2,
        "gemini_style": (
            "Calm, wise, dignified Indian female narrator voicing Raja Vikram's decisive verdict with studio-mic warmth, "
            "steady confident pacing and clear moral weight"
        ),
        "gemini_af": STUDIO_VOCAL_AF,
        "ffmpeg_af": EDGE_STUDIO_AF,
    },
    "BETAL": {
        "voice": "hi-IN-SwaraNeural",
        "base_rate": 10,
        "base_pitch": 2,
        "gemini_style": (
            "Sly, intriguing, brisk Indian female storyteller voicing Betal's mischievous riddle and sharp dramatic tension, "
            "expressive close-mic studio delivery"
        ),
        "gemini_af": STUDIO_VOCAL_AF,
        "ffmpeg_af": EDGE_STUDIO_AF,
    },
}

TRENDING_BGM_TRACKS = [
    ("midnight_drift", "midnight_drift.mp3", -20.5),
    ("battalion_of_strings", "battalion_of_strings.mp3", -20.0),
    ("inst_trailer", "inst_trailer.mp3", -20.5),
    ("titan_rising", "titan_rising.mp3", -20.5),
]

DEFAULT_PAUSE_MS = 210
BETAL_QUESTION_PAUSE_MS = 520
SAMPLE_RATE = 48000
CHANNELS = 2

SUSPENSE_WORDS = ("काली", "रात", "अमावस्या", "श्मशान", "सन्नाटा", "श्रापित", "अंधेरे", "ख़ामोशी", "सन्न", "आधी")
INTENSE_WORDS = ("टुकड़े", "ज़ुल्म", "जान", "मौत", "ख़तरा", "शर्त", "बर्बाद", "शिकारी", "हत्या", "दंड", "अन्याय")
ESCAPE_WORDS = ("वाह", "बोल पड़ा", "मैं चला", "मान गए", "लाजवाब", "पीपल")
CTA_WORDS = ("कमेंट", "फ़ॉलो", "फॉलो", "पार्ट टू", "पार्ट 2", "अगली कहानी", "कल मिलते")


def _fmt_pct(val: int) -> str:
    val = max(-35, min(35, val))
    return f"{val:+d}%"


def _fmt_hz(val: int) -> str:
    val = max(-30, min(30, val))
    return f"{val:+d}Hz"


def _split_dramatic_clauses(text: str) -> list[tuple[str, int]]:
    """Split long dialogue lines into at most 2 punchy beats for edge-tts fallback."""
    words = text.strip().split()
    if len(words) <= 12:
        return [(text.strip(), 0)]

    mid = len(text) // 2
    best_pos = -1
    best_pause = 180
    best_dist = 10**9
    for m in re.finditer(r"(\.\.\.|—|[?!।])", text):
        end_idx = m.end()
        left = text[:end_idx].strip()
        right = text[end_idx:].strip()
        if len(left.split()) >= 4 and len(right.split()) >= 4:
            dist = abs(end_idx - mid)
            if dist < best_dist:
                best_dist = dist
                best_pos = end_idx
                tok = m.group(1)
                best_pause = 220 if tok == "..." else (180 if tok in ("?", "!") else 150)

    if best_pos != -1:
        return [(text[:best_pos].strip(), best_pause), (text[best_pos:].strip(), 0)]
    return [(text.strip(), 0)]


def _compute_clause_prosody(
    clause_text: str,
    character: str,
    clause_idx: int,
    total_clauses: int,
    is_final_question: bool,
) -> dict[str, Any]:
    prof = VOICE_PROFILES[character]
    rate = prof["base_rate"]
    pitch = prof["base_pitch"]
    gain_db = 0.0

    has_suspense = ("..." in clause_text) or any(w in clause_text for w in SUSPENSE_WORDS)
    has_intense = ("!" in clause_text) or any(w in clause_text for w in INTENSE_WORDS)
    has_question = "?" in clause_text or "？" in clause_text

    if has_suspense:
        rate -= 3
        pitch -= 1
    elif has_intense or has_question or is_final_question:
        rate += 3
        pitch += 1
        gain_db += 0.8
    elif character == "VIKRAM" and clause_idx == total_clauses - 1:
        rate -= 2
        gain_db += 0.6

    pitch = max(-10, min(10, pitch))
    return {"rate": _fmt_pct(rate), "pitch": _fmt_hz(pitch), "gain_db": gain_db}


def _trim_and_match_clip(wav_path: Path, target_rms: float = 0.095) -> AudioSegment:
    """Trim silence cleanly with librosa (zero tempo stretch) and level-match vocal RMS."""
    y, _ = librosa.load(str(wav_path), sr=SAMPLE_RATE, mono=True)
    y_trim, _ = librosa.effects.trim(y, top_db=40)
    if len(y_trim) < int(0.08 * SAMPLE_RATE):
        y_trim = y

    rms = float(np.sqrt(np.mean(y_trim ** 2)))
    if rms > 1e-5:
        y_trim = y_trim * (target_rms / rms)

    peak = float(np.max(np.abs(y_trim)))
    if peak > 0.90:
        y_trim = y_trim * (0.90 / peak)

    fade = min(int(0.012 * SAMPLE_RATE), len(y_trim) // 4)
    if fade > 0:
        y_trim[:fade] *= np.linspace(0, 1, fade)
        y_trim[-fade:] *= np.linspace(1, 0, fade)

    stereo = np.stack([y_trim, y_trim], axis=-1)
    tmp_wav = wav_path.with_name(wav_path.stem + "_norm.wav")
    sf.write(str(tmp_wav), stereo, SAMPLE_RATE, subtype="PCM_16")
    return AudioSegment.from_wav(str(tmp_wav)).set_frame_rate(SAMPLE_RATE).set_channels(CHANNELS)


def _trim_edge_silence(seg: AudioSegment, silence_thresh_db: float = -44.0, pad_ms: int = 20) -> AudioSegment:
    if len(seg) <= pad_ms * 4:
        return seg
    lead = detect_leading_silence(seg, silence_threshold=silence_thresh_db)
    trail = detect_leading_silence(seg.reverse(), silence_threshold=silence_thresh_db)
    start = max(0, lead - pad_ms)
    end = max(start + 80, len(seg) - max(0, trail - pad_ms))
    return seg[start:end]


def find_betal_final_question_index(lines: list[dict[str, str]]) -> int | None:
    """Return index of Betal's final question (last BETAL line containing '?')."""
    for idx in range(len(lines) - 1, -1, -1):
        if lines[idx]["character"] == "BETAL" and ("?" in lines[idx]["text"] or "？" in lines[idx]["text"]):
            return idx
    for idx in range(len(lines) - 1, -1, -1):
        if lines[idx]["character"] == "BETAL":
            return idx
    return None


async def _synthesize_edge_tts(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    out_mp3: Path,
    fallback_rate: str = "+5%",
    fallback_pitch: str = "+0Hz",
) -> None:
    no_bang = text.replace("!", "।")
    comma_end = re.sub(r"[।!?]+$", ",", no_bang)
    candidates = [
        (text, rate, pitch),
        (no_bang, rate, pitch),
        (text.replace("—", ", ").replace("!", "।"), rate, pitch),
        (comma_end.replace("—", ", ").replace("...", ", "), fallback_rate, fallback_pitch),
        (re.sub(r"[।!?—]+", ", ", text).strip(", ") + ",", "+5%", "+0Hz"),
    ]
    seen: set[tuple[str, str, str]] = set()
    unique_candidates: list[tuple[str, str, str]] = []
    for c_txt, c_rate, c_pitch in candidates:
        c_norm = " ".join(c_txt.split())
        key = (c_norm, c_rate, c_pitch)
        if c_norm and key not in seen:
            seen.add(key)
            unique_candidates.append(key)

    last_err: Exception | None = None
    for attempt_text, att_rate, att_pitch in unique_candidates:
        for retry in range(2):
            try:
                communicate = edge_tts.Communicate(
                    text=attempt_text,
                    voice=voice,
                    rate=att_rate,
                    pitch=att_pitch,
                )
                await communicate.save(str(out_mp3))
                if out_mp3.exists() and out_mp3.stat().st_size > 0:
                    return
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.2 * (retry + 1))
    raise RuntimeError(f"edge-tts failed for text={text!r}: {last_err}")


def _apply_ffmpeg_audio_filter(src_path: Path, dst_path: Path, af_filter: str | None) -> None:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src_path)]
    if af_filter:
        cmd.extend(["-af", af_filter])
    cmd.extend(["-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS), str(dst_path)])
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed on {src_path.name}: {proc.stderr.strip()}")


async def _generate_line_audio_edge(
    line_idx: int,
    line: dict[str, str],
    is_final_question: bool,
    work_dir: Path,
) -> AudioSegment:
    char = line["character"]
    profile = VOICE_PROFILES[char]
    clean_text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", line["text"])).strip()
    clauses = _split_dramatic_clauses(clean_text)

    line_seg = AudioSegment.silent(duration=0, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)
    for c_idx, (cl_text, micro_pause_ms) in enumerate(clauses):
        prosody = _compute_clause_prosody(cl_text, char, c_idx, len(clauses), is_final_question)
        raw_mp3 = work_dir / f"line_{line_idx:02d}_{c_idx:02d}_raw.mp3"
        proc_wav = work_dir / f"line_{line_idx:02d}_{c_idx:02d}.wav"

        await _synthesize_edge_tts(
            text=cl_text,
            voice=profile["voice"],
            rate=prosody["rate"],
            pitch=prosody["pitch"],
            out_mp3=raw_mp3,
            fallback_rate=_fmt_pct(profile["base_rate"]),
            fallback_pitch=_fmt_hz(profile["base_pitch"]),
        )
        _apply_ffmpeg_audio_filter(raw_mp3, proc_wav, profile["ffmpeg_af"])

        seg = _trim_and_match_clip(proc_wav)
        if abs(prosody["gain_db"]) > 0.05:
            seg = seg.apply_gain(prosody["gain_db"])

        line_seg += seg
        if micro_pause_ms > 0 and c_idx < len(clauses) - 1:
            line_seg += AudioSegment.silent(duration=micro_pause_ms, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)
        await asyncio.sleep(0.2)

    return line_seg


def _prepare_gemini_beat(
    text: str,
    character: str,
    line_idx: int,
    total_lines: int,
    is_final_question: bool,
) -> tuple[str, str]:
    """Build 1 cohesive expressive prompt per line (fewer API calls + seamless studio phrasing)."""
    prof = VOICE_PROFILES[character]
    clean = text.strip()
    is_whisper = "<whispers>" in clean.lower() or "<whispering>" in clean.lower()
    # Strip inline XML-style emotion tags so Madhura delivers pure natural Hindi without artifacts
    tagged = re.sub(r"<[^>]+>", " ", clean)
    tagged = re.sub(r"\s+", " ", tagged).strip()
    style = prof["gemini_style"]

    if line_idx == 0:
        style = (
            "Gripping, brisk, studio-mic young Indian female storyteller opening a viral Reel hook, "
            "warm velvet voice with high curiosity and crisp close-mic broadcast presence, zero robotic tone"
        )
    elif any(w in clean for w in CTA_WORDS):
        style = (
            "Warm, energetic, inviting young Indian female storyteller ending on a punchy cliffhanger CTA, "
            "clear close-mic podcast studio presence, brisk conversational flow"
        )
    elif character == "NARRATOR":
        if is_whisper:
            style = "Soft, mysterious, close-mic studio Hindi female storyteller whispering with suspense, brisk clear pacing"
        elif any(w in clean for w in INTENSE_WORDS) or "!" in clean:
            style = "Urgent, dramatic, expressive young Indian female storyteller building intense suspense, studio-mic clarity"
        elif any(w in clean for w in SUSPENSE_WORDS):
            style = "Warm, velvety, suspenseful Indian female storyteller painting a dark folklore scene, brisk smooth cadence"
    elif character == "BETAL":
        if is_final_question:
            style = (
                "Sharp, challenging, dramatic Indian female storyteller delivering Betal's ultimate riddle and warning, "
                "crisp brisk energy with clear vocal emphasis"
            )
        elif any(w in clean for w in ESCAPE_WORDS):
            style = "Playful, triumphant, brisk Indian female storyteller with a sly amused smile, vibrant close-mic studio warmth"
        else:
            style = "Sly, intriguing, brisk Indian female storyteller voicing Betal's riddle with crisp close-mic studio clarity"
    elif character == "VIKRAM":
        style = (
            "Calm, wise, resolute Indian female storyteller delivering Vikram's sharp moral verdict with studio warmth, "
            "confident and engaging cadence"
        )

    return tagged, style


def _synthesize_gemini_tts_wav(
    text: str,
    voice_id: str,
    style: str,
    out_wav: Path,
    api_key: str,
    model_state: dict[str, str],
) -> None:
    """Call Gemini 3.8 TTS REST Interactions API directly with automatic 429 fallback to flash-lite-tts."""
    import urllib.error
    import urllib.request

    models = [model_state["model"]]
    if GEMINI_TTS_FALLBACK_MODEL not in models:
        models.append(GEMINI_TTS_FALLBACK_MODEL)

    last_err: Exception | None = None
    for model_name in models:
        body = {
            "model": model_name,
            "input": [{
                "type": "user_input",
                "content": [{
                    "type": "text",
                    "text": text,
                    "annotations": [{
                        "type": "speech_metadata",
                        "style": style,
                    }],
                }],
            }],
            "response_format": {"type": "audio"},
            "generation_config": {"speech_config": [{"voice": voice_id}]},
        }
        payload = json.dumps(body).encode("utf-8")

        for attempt in range(3):
            req = urllib.request.Request(
                "https://generativelanguage.googleapis.com/v1beta/interactions",
                data=payload,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=60) as res:
                    d = json.loads(res.read().decode("utf-8"))
                audio_b64 = [
                    c["data"]
                    for s in d.get("steps", []) if s.get("type") == "model_output"
                    for c in s.get("content", []) if c.get("type") == "audio"
                ][-1]
                out_wav.write_bytes(base64.b64decode(audio_b64))
                if out_wav.exists() and out_wav.stat().st_size > 1000:
                    model_state["model"] = model_name
                    return
                raise RuntimeError("Gemini TTS returned empty audio payload")
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 429:
                    print(f"[Gemini TTS] 429 rate limit on {model_name} (attempt {attempt + 1})", flush=True)
                    if model_name != GEMINI_TTS_FALLBACK_MODEL:
                        model_state["model"] = GEMINI_TTS_FALLBACK_MODEL
                        break
                    time.sleep(16)
                elif exc.code in (500, 502, 503, 504) and attempt < 2:
                    time.sleep(2 ** attempt)
                else:
                    raise
            except Exception as exc:
                last_err = exc
                if attempt < 2:
                    time.sleep(2 ** attempt)
                else:
                    raise

    raise RuntimeError(f"Gemini TTS failed after retries for text={text!r}: {last_err}")


def _build_gemini_batches(
    lines: list[dict[str, str]],
    betal_q_idx: int | None,
    max_chunks: int = 4,
) -> list[list[int]]:
    """Group lines into <= max_chunks cohesive batches to conserve Free Tier RPD while isolating Betal's question."""
    n = len(lines)
    if n <= max_chunks:
        return [[i] for i in range(n)]

    # Keep Betal's final question (and any preceding lines in its own finale or split cleanly) separated if possible
    batches: list[list[int]] = []
    if betal_q_idx is not None and 0 <= betal_q_idx < n - 1 and max_chunks >= 3:
        if betal_q_idx <= n // 2:
            # Part 2 pattern: Betal recap question is at the beginning; split the remaining verdict/escape evenly
            batches.append(list(range(0, betal_q_idx + 1)))
            rest = list(range(betal_q_idx + 1, n))
            n_rest_chunks = max(1, max_chunks - 1)
            chunk_sz = max(1, (len(rest) + n_rest_chunks - 1) // n_rest_chunks)
            for s in range(0, len(rest), chunk_sz):
                batches.append(rest[s : s + chunk_sz])
            return batches
        story_indices = list(range(0, betal_q_idx))
        n_story_chunks = max(1, max_chunks - 1)
        chunk_sz = max(1, (len(story_indices) + n_story_chunks - 1) // n_story_chunks)
        for s in range(0, len(story_indices), chunk_sz):
            batches.append(story_indices[s : s + chunk_sz])
        batches.append([betal_q_idx])
        tail = list(range(betal_q_idx + 1, n))
        if tail:
            if len(batches) < max_chunks:
                batches.append(tail)
            else:
                batches[-1].extend(tail)
        return batches[:max_chunks] if len(batches) > max_chunks else batches

    chunk_sz = max(1, (n + max_chunks - 1) // max_chunks)
    for s in range(0, n, chunk_sz):
        batches.append(list(range(s, min(n, s + chunk_sz))))
    return batches


def _split_chunk_into_line_segments(
    chunk_seg: AudioSegment,
    batch_lines: list[dict[str, str]],
) -> list[AudioSegment]:
    """Slice a batched Gemini TTS AudioSegment into per-line segments snapped to real speech pauses."""
    if len(batch_lines) <= 1:
        return [chunk_seg]

    total_ms = len(chunk_seg)
    samples = np.array(chunk_seg.get_array_of_samples(), dtype=np.float32)
    if chunk_seg.channels > 1:
        samples = samples.reshape(-1, chunk_seg.channels).mean(axis=1)
    samples = samples / 32768.0

    # Detect pause midpoints (ms) inside the synthesized chunk
    intervals = librosa.effects.split(samples, top_db=32, frame_length=1024, hop_length=256)
    pause_mids_ms: list[int] = []
    for k in range(1, len(intervals)):
        gap_start = intervals[k - 1][1]
        gap_end = intervals[k][0]
        if (gap_end - gap_start) >= int(0.06 * SAMPLE_RATE):
            mid_ms = int(((gap_start + gap_end) / 2.0) * 1000.0 / SAMPLE_RATE)
            pause_mids_ms.append(mid_ms)

    weights = [max(4, len(re.sub(r"\s+", "", x["text"]))) for x in batch_lines]
    total_w = sum(weights) or 1
    cuts = [0]
    cum_w = 0
    for idx in range(len(batch_lines) - 1):
        cum_w += weights[idx]
        target_ms = int((cum_w / total_w) * total_ms)
        prev_cut = cuts[-1] + 250
        max_cut = total_ms - 250 * (len(batch_lines) - 1 - idx)
        candidates = [p for p in pause_mids_ms if prev_cut <= p <= max_cut and abs(p - target_ms) <= 1800]
        chosen = min(candidates, key=lambda p: abs(p - target_ms)) if candidates else max(prev_cut, min(max_cut, target_ms))
        cuts.append(chosen)
    cuts.append(total_ms)

    out: list[AudioSegment] = []
    for i in range(len(batch_lines)):
        sl = chunk_seg[cuts[i] : cuts[i + 1]]
        if len(sl) > 30:
            sl = sl.fade_in(8).fade_out(8)
        out.append(sl)
    return out


def _generate_all_lines_gemini(
    lines: list[dict[str, str]],
    betal_q_idx: int | None,
    work_dir: Path,
    max_chunks: int = 4,
) -> list[AudioSegment]:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY missing")

    model_state = {"model": GEMINI_TTS_MODEL}
    batches = _build_gemini_batches(lines, betal_q_idx, max_chunks=max_chunks)
    segs: list[AudioSegment] = [AudioSegment.silent(duration=0, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)] * len(lines)

    for b_idx, idx_list in enumerate(batches):
        batch_lines = [lines[i] for i in idx_list]
        rep_idx = idx_list[0]
        rep_char = batch_lines[0]["character"]
        profile = VOICE_PROFILES[rep_char]
        voice_id = GEMINI_VOICES[rep_char]
        is_q_batch = betal_q_idx in idx_list

        clean_parts = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", ln["text"])).strip() for ln in batch_lines]
        joined_text = " ... ".join(clean_parts)
        _, b_style = _prepare_gemini_beat(joined_text, rep_char, rep_idx, len(lines), is_q_batch)
        if len(batch_lines) > 1:
            b_style = (
                "Warm, velvety, studio-mic young Indian female Hindi katha storyteller narrating smoothly with natural "
                "dramatic pauses between sentences, engaging expressive tone, crisp close-mic clarity, zero robotic tone"
            )

        print(
            f"[Madhura Studio TTS] Batch {b_idx + 1}/{len(batches)} (lines {idx_list[0] + 1}-{idx_list[-1] + 1}, {model_state['model']})...",
            flush=True,
        )
        raw_wav = work_dir / f"gemini_batch_{b_idx:02d}_raw.wav"
        proc_wav = work_dir / f"gemini_batch_{b_idx:02d}.wav"

        _synthesize_gemini_tts_wav(joined_text, voice_id, b_style, raw_wav, api_key, model_state)
        _apply_ffmpeg_audio_filter(raw_wav, proc_wav, profile["gemini_af"])

        chunk_seg = _trim_and_match_clip(proc_wav)
        if rep_idx == 0 or is_q_batch:
            chunk_seg = chunk_seg.apply_gain(0.8)

        line_slices = _split_chunk_into_line_segments(chunk_seg, batch_lines)
        for line_i, sl_seg in zip(idx_list, line_slices):
            segs[line_i] = sl_seg

        if b_idx < len(batches) - 1:
            time.sleep(0.8)

    return segs


async def _generate_all_lines_edge(
    lines: list[dict[str, str]],
    betal_q_idx: int | None,
    work_dir: Path,
) -> list[AudioSegment]:
    segs: list[AudioSegment] = []
    for idx, line in enumerate(lines):
        seg = await _generate_line_audio_edge(idx, line, idx == betal_q_idx, work_dir)
        segs.append(seg)
    return segs


def _load_sfx(rel_path: str) -> AudioSegment | None:
    p = SFX_ROOT / rel_path
    if not p.exists():
        return None
    return AudioSegment.from_file(str(p)).set_frame_rate(SAMPLE_RATE).set_channels(CHANNELS)


def _pick_trending_bgm(bgm_choice: str = "auto", part_hint: str = "") -> tuple[str, Path | None, float]:
    """Select an engaging trending BGM track from 05_Audio/bgm/."""
    if not BGM_ROOT.exists():
        return "bg_tension_bed", None, -25.0

    choice = bgm_choice.lower().strip()
    if choice != "auto":
        for name, fname, gain in TRENDING_BGM_TRACKS:
            if name == choice or fname == choice:
                p = BGM_ROOT / fname
                if p.exists():
                    return name, p, gain

    # Smart Viral Default: Part 1 -> midnight_drift (modern viral trap/mystery kick),
    # Part 2 -> battalion_of_strings (epic dramatic verdict & payoff), fallback rotate
    preferred_order = (
        ["battalion_of_strings", "titan_rising", "inst_trailer", "midnight_drift"]
        if "part_02" in part_hint or "part2" in part_hint
        else ["midnight_drift", "inst_trailer", "battalion_of_strings", "titan_rising"]
    )
    for pref in preferred_order:
        for name, fname, gain in TRENDING_BGM_TRACKS:
            if name == pref and (BGM_ROOT / fname).exists():
                return name, BGM_ROOT / fname, gain
    return "bg_tension_bed", None, -25.0


def _build_ducked_bgm(
    bgm_path: Path,
    base_gain_db: float,
    total_ms: int,
    timeline: list[dict[str, Any]],
    betal_q_idx: int | None,
) -> AudioSegment:
    """Loop, shape, and duck trending BGM so voice stays crisp while BGM pops in gaps and hook."""
    src = AudioSegment.from_file(str(bgm_path)).set_frame_rate(SAMPLE_RATE).set_channels(CHANNELS)
    # Trim intro silence/slow buildup if track starts quiet
    src = _trim_edge_silence(src, silence_thresh_db=-42.0, pad_ms=10)
    # Subtle midrange carve around 1.2k-3.2kHz so female voice cuts right through the beat
    with tempfile.TemporaryDirectory(prefix="bgm_eq_") as td:
        in_w = Path(td) / "in.wav"
        out_w = Path(td) / "out.wav"
        src.export(str(in_w), format="wav")
        _apply_ffmpeg_audio_filter(
            in_w,
            out_w,
            "highpass=f=45,equalizer=f=2200:t=q:w=1.2:g=-3.5,lowpass=f=14500",
        )
        carved = AudioSegment.from_wav(str(out_w)).set_frame_rate(SAMPLE_RATE).set_channels(CHANNELS)

    looped = carved
    while len(looped) < total_ms + 2000:
        looped = looped.append(carved, crossfade=1000)
    looped = looped[:total_ms].apply_gain(base_gain_db).fade_in(180).fade_out(700)

    # Convert to numpy for smooth sample-accurate sidechain/envelope ducking
    arr = np.array(looped.get_array_of_samples(), dtype=np.float32).reshape(-1, CHANNELS) / 32768.0
    env = np.ones(len(arr), dtype=np.float32) * 1.45  # +3.2 dB swell in non-speech gaps

    # Punchy opening hook swell (first 320ms) then duck under speech
    sr = SAMPLE_RATE
    for item in timeline:
        s_idx = max(0, int((item["start_ms"] / 1000.0) * sr))
        e_idx = min(len(arr), int((item["end_ms"] / 1000.0) * sr))
        if e_idx > s_idx:
            env[s_idx:e_idx] = 0.88  # ducked cleanly beneath studio narration

    # Hard dramatic stop-drop right before Betal's final question (0.25s silence drop for viral tension)
    if betal_q_idx is not None and betal_q_idx < len(timeline):
        q_start = timeline[betal_q_idx]["start_ms"]
        c0 = max(0, int(((q_start - 260) / 1000.0) * sr))
        c1 = min(len(arr), int(((q_start + 60) / 1000.0) * sr))
        if c1 > c0:
            env[c0:c1] = 0.08

    # Smooth the ducking envelope with a 110ms moving average to avoid pumping clicks
    win = max(1, int(0.11 * sr))
    kernel = np.ones(win, dtype=np.float32) / win
    env_smooth = np.convolve(env, kernel, mode="same")
    arr = arr * env_smooth[:, None]

    pcm = np.clip(arr * 32767.0, -32767, 32767).astype(np.int16).tobytes()
    return AudioSegment(data=pcm, sample_width=2, frame_rate=SAMPLE_RATE, channels=CHANNELS)


def _mix_cinematic_sfx(
    voice_track: AudioSegment,
    timeline: list[dict[str, Any]],
    betal_q_idx: int | None,
    bgm_choice: str = "auto",
    part_hint: str = "",
) -> tuple[AudioSegment, str]:
    """Layer trending engaging BGM + local impacts, risers, and speaker-cut whooshes beneath studio dialogue."""
    total_ms = len(voice_track)
    bgm_name, bgm_path, bgm_gain = _pick_trending_bgm(bgm_choice, part_hint)

    hook_impact = _load_sfx("impacts/hook_impact.wav")
    boom = _load_sfx("impacts/boom.wav")
    sub_impact = _load_sfx("impacts/sub_impact.wav")
    riser = _load_sfx("transitions/metallic_riser.wav") or _load_sfx("transitions/riser.wav")
    whoosh = _load_sfx("transitions/whoosh.wav")
    zoom_swish = _load_sfx("transitions/zoom_swish.wav")

    sfx_bed = AudioSegment.silent(duration=total_ms, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)

    if bgm_path is not None:
        bgm_seg = _build_ducked_bgm(bgm_path, bgm_gain, total_ms, timeline, betal_q_idx)
        sfx_bed = sfx_bed.overlay(bgm_seg, position=0)
    else:
        bed_src = _load_sfx("beds/bg_tension_bed.wav")
        if bed_src is not None and len(bed_src) > 1000:
            clean_bed = bed_src.high_pass_filter(120).low_pass_filter(1800)
            looped = clean_bed
            while len(looped) < total_ms + 1500:
                looped = looped.append(clean_bed, crossfade=800)
            looped = looped[:total_ms].apply_gain(-26.0).fade_in(300).fade_out(800)
            sfx_bed = sfx_bed.overlay(looped, position=0)

    # Opening viral hook impact at 0ms
    if hook_impact is not None:
        sfx_bed = sfx_bed.overlay(hook_impact.high_pass_filter(85).apply_gain(-13.0), position=0)

    for i, item in enumerate(timeline):
        char = item["character"]
        text = item["text"]
        start_ms = item["start_ms"]
        end_ms = item["end_ms"]

        # Whoosh transition on speaker or major beat shifts
        if i > 0 and whoosh is not None:
            prev_char = timeline[i - 1]["character"]
            if char != prev_char and i - 1 != betal_q_idx:
                pos = max(0, start_ms - min(200, len(whoosh) // 2))
                sfx_bed = sfx_bed.overlay(whoosh.apply_gain(-13.0), position=pos)

        # Twist / shock beat boom
        if i > 0 and i != betal_q_idx and ("!" in text or "ज़ुल्म" in text or "टुकड़े" in text or "जान" in text):
            if boom is not None and not any(w in text for w in ESCAPE_WORDS):
                sfx_bed = sfx_bed.overlay(boom.high_pass_filter(85).apply_gain(-13.5), position=max(0, end_ms - 380))

        # Betal's final question: riser + sub_impact drop
        if i == betal_q_idx:
            if riser is not None:
                r_pos = max(0, end_ms - len(riser) + 120)
                sfx_bed = sfx_bed.overlay(riser.apply_gain(-13.0), position=r_pos)
            if sub_impact is not None:
                sfx_bed = sfx_bed.overlay(sub_impact.high_pass_filter(70).apply_gain(-11.0), position=end_ms)

        # Escape / CTA swish
        if i == len(timeline) - 1 and (any(w in text for w in ESCAPE_WORDS) or any(w in text for w in CTA_WORDS)):
            if zoom_swish is not None:
                sfx_bed = sfx_bed.overlay(zoom_swish.apply_gain(-11.5), position=max(0, end_ms - len(zoom_swish)))

    return voice_track.overlay(sfx_bed, position=0), bgm_name


def generate_voiceover_from_json(
    input_json: Path,
    output_mp3: Path,
    timings_json: Path | None = None,
    with_sfx: bool = True,
    engine: str = "gemini",
    bgm: str = "auto",
    require_question: bool = True,
    max_chunks: int = 4,
) -> dict[str, Any]:
    """Generate studio Madhura single-female story_voiceover.mp3 + trending BGM and exact timings."""
    raw_data = json.loads(Path(input_json).read_text(encoding="utf-8"))
    lines = validate_story_lines(raw_data, require_question=require_question)

    output_mp3 = Path(output_mp3)
    output_mp3.parent.mkdir(parents=True, exist_ok=True)
    if timings_json is None:
        timings_json = output_mp3.parent / "voiceover_timings.json"

    betal_q_idx = find_betal_final_question_index(lines)
    use_gemini = engine in ("auto", "gemini") and bool(os.environ.get("GEMINI_API_KEY"))
    used_engine = "edge"

    with tempfile.TemporaryDirectory(prefix="vikram_betal_vo_") as tmp:
        work_dir = Path(tmp)
        line_segs: list[AudioSegment] | None = None
        if use_gemini:
            try:
                line_segs = _generate_all_lines_gemini(lines, betal_q_idx, work_dir, max_chunks=max_chunks)
                used_engine = "gemini"
            except Exception as exc:
                if engine == "gemini":
                    raise RuntimeError(
                        f"Strict Gemini Madhura TTS failed ({exc}). Refusing silent edge-tts fallback."
                    ) from exc
                print(f"[WARN] Gemini TTS failed ({exc}); falling back to edge-tts.")
        if line_segs is None:
            line_segs = asyncio.run(_generate_all_lines_edge(lines, betal_q_idx, work_dir))
            used_engine = "edge"

        # Small 140ms lead-in so hook impact hits cleanly before first syllable
        lead_ms = 140
        voice_only = AudioSegment.silent(duration=lead_ms, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)
        timeline: list[dict[str, Any]] = []
        cursor_ms = lead_ms

        for idx, (line, seg) in enumerate(zip(lines, line_segs)):
            start_ms = cursor_ms
            end_ms = start_ms + len(seg)
            voice_only += seg
            cursor_ms = end_ms

            is_final_q = idx == betal_q_idx
            is_last = idx == len(lines) - 1

            pause_ms = 0
            if is_final_q and not is_last:
                pause_ms = BETAL_QUESTION_PAUSE_MS
            elif not is_last:
                pause_ms = DEFAULT_PAUSE_MS
            else:
                pause_ms = 350

            if pause_ms > 0:
                voice_only += AudioSegment.silent(duration=pause_ms, frame_rate=SAMPLE_RATE).set_channels(CHANNELS)
                cursor_ms += pause_ms

            timeline.append(
                {
                    "index": idx,
                    "character": line["character"],
                    "text": line["text"],
                    "start_ms": start_ms,
                    "end_ms": end_ms,
                    "start_s": round(start_ms / 1000.0, 3),
                    "end_s": round(end_ms / 1000.0, 3),
                    "pause_after_ms": pause_ms,
                    "is_betal_final_question": is_final_q,
                }
            )

        part_hint = output_mp3.stem + "_" + Path(input_json).stem
        if with_sfx:
            final_mix, bgm_used = _mix_cinematic_sfx(voice_only, timeline, betal_q_idx, bgm_choice=bgm, part_hint=part_hint)
        else:
            final_mix, bgm_used = voice_only, "none"

        raw_out = work_dir / "pre_norm.wav"
        final_mix.export(str(raw_out), format="wav")
        norm_cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
            "-i", str(raw_out),
            "-af", "loudnorm=I=-14:TP=-1.5:LRA=8",
            "-ar", str(SAMPLE_RATE), "-ac", str(CHANNELS),
            "-c:a", "libmp3lame", "-b:a", "192k",
            str(output_mp3),
        ]
        proc = subprocess.run(norm_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if proc.returncode != 0:
            raise RuntimeError(f"Final MP3 loudnorm failed: {proc.stderr.strip()}")

    total_duration_s = round(len(final_mix) / 1000.0, 3)
    meta = {
        "audio_file": str(output_mp3),
        "engine": used_engine,
        "voice_id": MADHURA_VOICE_ID if used_engine == "gemini" else "hi-IN-SwaraNeural",
        "voice_name": "Madhura Hindi Storyteller (Studio)" if used_engine == "gemini" else "SwaraNeural Studio Fallback",
        "bgm_track": bgm_used,
        "total_duration_ms": len(final_mix),
        "total_duration_s": total_duration_s,
        "betal_final_question_index": betal_q_idx,
        "sfx_mixed": with_sfx,
        "lines": timeline,
    }
    timings_json.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return meta


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Studio Madhura Female Vikram-Betal Voiceover")
    parser.add_argument("--input", "-i", required=True, help="Path to strict JSON story script")
    parser.add_argument("--output", "-o", default="story_voiceover.mp3", help="Output MP3 path")
    parser.add_argument("--timings", "-t", default=None, help="Optional output path for voiceover_timings.json")
    parser.add_argument("--dry", action="store_true", help="Skip BGM/SFX overlay (voices + pauses only)")
    parser.add_argument("--engine", choices=("auto", "gemini", "edge"), default="gemini", help="TTS engine (default: strict gemini Madhura)")
    parser.add_argument("--max-chunks", type=int, default=4, help="Max Gemini TTS API calls per part (default: 4)")
    parser.add_argument("--bgm", default="auto", help="Trending BGM track name (auto|midnight_drift|battalion_of_strings|inst_trailer|titan_rising)")
    parser.add_argument("--allow-no-question", action="store_true", help="Allow scripts without a BETAL '?' line (e.g., Part 2)")
    args = parser.parse_args()

    meta = generate_voiceover_from_json(
        input_json=Path(args.input),
        output_mp3=Path(args.output),
        timings_json=Path(args.timings) if args.timings else None,
        with_sfx=not args.dry,
        engine=args.engine,
        bgm=args.bgm,
        require_question=not args.allow_no_question,
        max_chunks=args.max_chunks,
    )
    print(
        f"Generated studio voiceover ({meta['engine']} / {meta['voice_name']}, bgm={meta['bgm_track']}): "
        f"{meta['audio_file']} ({meta['total_duration_s']}s, {len(meta['lines'])} lines)"
    )


if __name__ == "__main__":
    main()
