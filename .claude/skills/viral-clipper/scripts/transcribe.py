#!/usr/bin/env python3
"""Transcribe a video/audio file locally with faster-whisper (word-level timestamps).

Usage:  python transcribe.py VIDEO OUTDIR [--model small] [--lang en]

Writes OUTDIR/transcript.json (segments + words) and OUTDIR/transcript.txt (human readable).
Audio is decoded with ffmpeg (avoids PyAV version problems inside faster-whisper).
Requires: ffmpeg on PATH, `pip install faster-whisper`.
"""
import argparse, json, subprocess, sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("outdir")
    ap.add_argument("--model", default="small")
    ap.add_argument("--lang", default=None, help="force language code, e.g. en / id (default: auto)")
    a = ap.parse_args()

    try:
        import numpy as np
        from faster_whisper import WhisperModel
    except ImportError:
        sys.exit("faster-whisper is not installed. Ask the user, then: python -m pip install faster-whisper")

    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)

    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", a.video, "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
        capture_output=True, check=True).stdout
    audio = np.frombuffer(raw, dtype=np.float32)

    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    segments, info = model.transcribe(audio, word_timestamps=True, vad_filter=True, language=a.lang)

    data = {"language": info.language, "duration": info.duration, "segments": []}
    lines = []
    for s in segments:
        data["segments"].append({
            "start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
            "words": [{"w": w.word, "s": round(w.start, 2), "e": round(w.end, 2)} for w in s.words],
        })
        lines.append(f"[{s.start:7.2f}-{s.end:7.2f}] {s.text.strip()}")
        print(lines[-1], flush=True)

    (out / "transcript.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "transcript.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"DONE language={info.language} duration={info.duration:.1f}s -> {out}")


if __name__ == "__main__":
    main()
