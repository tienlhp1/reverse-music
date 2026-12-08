"""Build a song whose answers are known (tempo, key, chords, sections, drum patterns, a key change, the
lyrics) so measure.py can be checked against the truth instead of against an impression.

Usage: python -I tests/make_known_song.py <outdir> [--voice path/to/vi_VN-*.onnx]
Writes known.wav and known_truth.json. With --voice (a Piper text-to-speech model, `pip install
piper-tts`), spoken Vietnamese lines stand in for the singer so the lyric steps have something to hear.
Everything is synthesised here: nothing is sampled from anyone's recording."""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

SR, BPM, LEAD = 44100, 96, 0.5
BEAT = 60 / BPM
NOTE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
PLAN = [  # name, bars, chords (one per bar, looped), drums, piano hits per bar, pad, transpose
    ("intro", 4, ["C", "F"], None, 2, False, 0),
    ("verse 1", 8, ["C", "G", "Am", "F"], "verse", 2, False, 0),
    ("pre-chorus 1", 4, ["Dm", "G"], "pre", 2, False, 0),
    ("chorus 1", 8, ["F", "G", "C", "Am"], "chorus", 4, True, 0),
    ("verse 2", 8, ["C", "G", "Am", "F"], "verse", 2, False, 0),
    ("pre-chorus 2", 4, ["Dm", "G"], "pre", 2, False, 0),
    ("chorus 2", 8, ["F", "G", "C", "Am"], "chorus", 4, True, 0),
    ("bridge", 8, ["Am", "Em", "F", "G"], "half", 1, True, 0),
    ("chorus 3", 8, ["F", "G", "C", "Am"], "chorus", 4, True, 2),
    ("outro", 4, ["C", "F"], None, 2, False, 2),
]
DRUMS = {  # 16 steps per bar
    "verse": {"kick": [0, 8], "snare": [4, 12], "hat": [0, 2, 4, 6, 8, 10, 12, 14]},
    "pre": {"kick": [0, 8], "snare": [4, 12], "hat": [0, 2, 4, 6, 8, 10, 12, 14]},
    "chorus": {"kick": [0, 4, 8, 12], "snare": [4, 12], "hat": list(range(16))},
    "half": {"kick": [0], "snare": [8], "hat": [0, 2, 4, 6, 8, 10, 12, 14]},
}
LYRICS = {
    "verse 1": ["Chiều nay mưa rơi trên phố vắng", "Mình anh lang thang trong nắng", "Nhớ em từng đêm thương nhớ",
                "Lòng anh vẫn mong chờ"],
    "pre-chorus": ["Thời gian trôi qua thật nhanh", "Còn lại mình anh"],
    "chorus": ["Em ơi đừng đi xa nhé", "Ở lại cùng anh đêm nay", "Dù cho ngày mai có đổi thay", "Tình mình mãi không phai"],
    "verse 2": ["Ngày mai khi nắng lên cao", "Mình cùng nhau đi qua bao", "Con đường xưa ta đã hứa", "Giờ này còn đâu nữa"],
    "bridge": ["Dù cho mai sau có ra sao", "Anh vẫn nhớ mãi phút ban đầu"],
}


def hz(pc, octave):
    return 440 * 2 ** ((pc + 12 * (octave + 1) - 69) / 12)


def chord_pcs(name, tr):
    root = (NOTE[name[0]] + tr) % 12
    third = 3 if name.endswith("m") else 4
    return [root, (root + third) % 12, (root + 7) % 12]


def tone(f, dur, harm, decay):
    t = np.arange(int(dur * SR)) / SR
    y = sum(a * np.sin(2 * np.pi * f * (k + 1) * t) for k, a in enumerate(harm))
    env = np.exp(-t * decay) * np.minimum(1, t / 0.005)
    return y * env


def kick():
    t = np.arange(int(0.16 * SR)) / SR
    f = 45 + 110 * np.exp(-t * 35)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 22)


def noise_band(dur, lo, hi, decay, rng):
    n = int(dur * SR)
    sp = np.fft.rfft(rng.standard_normal(n))
    fr = np.fft.rfftfreq(n, 1 / SR)
    sp[(fr < lo) | (fr > hi)] = 0
    y = np.fft.irfft(sp, n)
    return y / (np.abs(y).max() + 1e-9) * np.exp(-np.arange(n) / SR * decay)


def add(buf, y, t, gain=1.0):
    i = int(round(t * SR))
    j = min(len(buf), i + len(y))
    if i < len(buf):
        buf[i:j] += gain * y[:j - i]


def tts(model, text):
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
        out = f.name
    subprocess.run([sys.executable, "-m", "piper", "-m", model, "-f", out], input=text.encode("utf-8"),
                   capture_output=True, check=True)
    y, sr = sf.read(out)
    Path(out).unlink()
    if y.ndim > 1:
        y = y.mean(axis=1)
    n = int(len(y) * SR / sr)
    return np.interp(np.arange(n) * sr / SR, np.arange(len(y)), y)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("--voice", default=None)
    a = ap.parse_args()
    out = Path(a.outdir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    bars = sum(p[1] for p in PLAN)
    n = int((LEAD + bars * 4 * BEAT + 2.0) * SR)
    drums, bass, piano, pad, vox = (np.zeros(n) for _ in range(5))
    K, S, H = kick(), None, None
    truth = {"bpm": BPM, "metre": 4, "key": "C major", "key_change": {"section": "chorus 3", "semitones": 2},
             "first_downbeat_s": LEAD, "sections": [], "chords_per_bar": [], "drums": DRUMS, "lyrics": {}}
    bar = 0
    for name, nb, prog, dk, hits, has_pad, tr in PLAN:
        t_sec = LEAD + bar * 4 * BEAT
        truth["sections"].append({"name": name, "bar0": bar, "bars": nb, "t0": round(t_sec, 3)})
        for b in range(nb):
            ch = prog[b % len(prog)]
            pcs = chord_pcs(ch, tr)
            root = pcs[0]
            label = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"][root] + ("m" if ch.endswith("m") else "")
            truth["chords_per_bar"].append(label)
            t0 = LEAD + (bar + b) * 4 * BEAT
            for h in range(hits):
                th = t0 + h * 4 * BEAT / hits
                for i, pc in enumerate(pcs):
                    add(piano, tone(hz(pc, 4 if pc >= pcs[0] else 5), 1.6, [1, 0.5, 0.25, 0.12], 2.2), th, 0.16)
            for h in range(8 if dk == "chorus" else 2):
                th = t0 + h * 4 * BEAT / (8 if dk == "chorus" else 2)
                add(bass, tone(hz(root, 1 if root >= 4 else 2), 0.45 if dk == "chorus" else 1.2, [1, 0.6, 0.35, 0.2, 0.1], 4), th, 0.3)
            if has_pad:
                for pc in pcs:
                    f = hz(pc, 4)
                    t = np.arange(int(4 * BEAT * SR)) / SR
                    saw = sum(np.sin(2 * np.pi * f * k * t) / k for k in range(1, 9))
                    env = np.minimum(1, t / 0.15) * np.minimum(1, (t[-1] - t) / 0.15)
                    add(pad, saw * env, t0, 0.035)
            last_pre = dk == "pre" and b == nb - 1  # the band stops for the bar before the chorus
            if dk and not last_pre:
                for st in DRUMS[dk]["kick"]:
                    add(drums, K, t0 + st * BEAT / 4, 0.9)
                for st in DRUMS[dk]["snare"]:
                    sn = noise_band(0.18, 900, 6000, 24, rng) * 0.7 + tone(190, 0.18, [1], 30) * 0.5
                    add(drums, sn, t0 + st * BEAT / 4, 0.6)
                for st in DRUMS[dk]["hat"]:
                    add(drums, noise_band(0.05, 7500, 16000, 90, rng), t0 + st * BEAT / 4, 0.22)
        key = name if name in LYRICS else name.rsplit(" ", 1)[0]
        if a.voice and key in LYRICS:
            lines = LYRICS[key]
            slot = nb * 4 * BEAT / len(lines)
            for i, ln in enumerate(lines):
                add(vox, tts(a.voice, ln), t_sec + i * slot + 0.15, 0.9)
            truth["lyrics"][name] = lines
        bar += nb
    vox /= (np.abs(vox).max() + 1e-9) / 0.5
    mid = drums + bass + piano + vox
    L, R = mid + pad * 1.3, mid + np.roll(pad, int(0.012 * SR)) * 1.3  # the pad is the only wide thing
    st = np.stack([L, R], axis=1)
    st *= 0.89 / np.abs(st).max()
    sf.write(out / "known.wav", st, SR, subtype="PCM_16")
    json.dump(truth, open(out / "known_truth.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"wrote {out / 'known.wav'} ({len(st) / SR:.1f}s, {bars} bars at {BPM} BPM)")


if __name__ == "__main__":
    main()
