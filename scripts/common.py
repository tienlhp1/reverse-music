"""Shared helpers for the reverse-music scripts: ffmpeg, audio loading, time and note formatting, JSON."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
NOTES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
STEMS6 = ["vocals", "drums", "bass", "guitar", "piano", "other"]
STEMS4 = ["vocals", "drums", "bass", "other"]

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


def run(cmd, text=True, **kw):
    return subprocess.run([str(c) for c in cmd], capture_output=True, text=text,
                          errors="replace" if text else None, **kw)


def log(*a):
    print(*a, flush=True)


def load(p, default=None):
    p = Path(p)
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def save(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=_np_default)


def _np_default(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(type(o))


def tc(t):
    """Seconds -> m:ss.s"""
    t = max(0.0, float(t))
    m, s = divmod(t, 60)
    return f"{int(m)}:{s:04.1f}"


def probe(path):
    r = run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path])
    d = json.loads(r.stdout or "{}")
    a = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    if a is None:
        raise SystemExit(f"no audio stream in {path}")
    dur = float(d.get("format", {}).get("duration") or a.get("duration") or 0)
    return {"duration": round(dur, 3), "codec": a.get("codec_name"),
            "rate": int(a["sample_rate"]) if a.get("sample_rate") else None, "channels": a.get("channels"),
            "bitrate_kbps": round(int(d.get("format", {}).get("bit_rate") or 0) / 1000)}


def audio_array(src, sr=22050, ch=1):
    """Decode any audio/video file to float32 in [-1, 1]: (n,) mono or (n, ch)."""
    raw = run(["ffmpeg", "-v", "error", "-i", src, "-vn", "-ac", str(ch), "-ar", str(sr), "-f", "s16le", "-"],
              text=False).stdout
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    return a.reshape(-1, ch) if ch > 1 else a


def db(x, floor=-120.0):
    x = float(x)
    return max(floor, 20 * np.log10(x)) if x > 0 else floor


def rms(x):
    x = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(x * x))) if x.size else 0.0


def hz_to_note(f):
    """Frequency -> note name with octave (A4 = 440 Hz), e.g. 261.6 -> C4."""
    if not f or f <= 0:
        return None
    m = int(round(69 + 12 * np.log2(f / 440.0)))
    return f"{NOTES[m % 12]}{m // 12 - 1}"


def hz_to_midi(f):
    return 69 + 12 * np.log2(f / 440.0)


def find_demucs():
    """A Python that can run Demucs: this venv's own (it's in requirements.txt), else
    $REVERSE_MUSIC_DEMUCS_PY for a Demucs installed somewhere else."""
    import importlib.util
    if importlib.util.find_spec("demucs") is not None:
        return sys.executable
    env = os.environ.get("REVERSE_MUSIC_DEMUCS_PY")
    if env and Path(env).exists():
        return env
    return None
