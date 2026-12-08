"""Measure everything in a song that a number can settle.

Usage: python -I measure.py <workdir> [--stems 6|4|off] [--model medium|small|large-v3] [--lang vi|en|auto]
                                        [--no-lyrics] [--redo step,step]
Run fetch.py first (it writes <workdir>/audio.wav and meta.json).

Steps, each cached in <workdir>/cache so a re-run takes seconds:
  loudness   integrated LUFS, loudness range, true peak (ffmpeg EBU R128)
  stems      Demucs splits vocals / drums / bass / guitar / piano / other
  beats      tempo, beat grid, bar lines (downbeats), metre, tempo drift
  key        key and mode from the pitched stems, the runners-up, tuning
  chords     one chord per beat (triads and sevenths), Roman numerals, the loop per section
  structure  section boundaries from self-similarity, sections that repeat, a first guess at their names
  drums      kick / snare / hat pattern per section on a 16th grid, swing, triplet feel
  vocals     pitch range, where the voice sits per section, how much the chorus lifts
  lyrics     Whisper on the vocal stem: lines, syllables per line, rhyme scheme, repeated hook lines
  mix        spectral balance, stereo width, crest factor, vocal level against the band

Writes summary.md (read this first), measures.json (everything), lyrics.txt (stays in work/),
and img/arrangement_map.png."""
import argparse
import difflib
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

os.environ.setdefault("HF_HUB_VERBOSITY", "error")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import vi  # noqa: E402
from common import (NOTES, STEMS4, STEMS6, audio_array, db, hz_to_midi, hz_to_note, load, log, rms, run, save,  # noqa: E402
                    tc)

SR = 22050
HOP = 512
EARLY = 0.03   # a bar is measured from 30 ms before its line, so a hit on the line belongs to the bar it starts
WD = CACHE = IMG = None
ARGS = None
WARN = []


def memo(name, fn):
    """Run fn once per workdir; --redo name forces it."""
    p = CACHE / f"{name}.json"
    if p.exists() and name not in ARGS.redo:
        return load(p)
    t0 = time.time()
    out = fn()
    save(p, out)
    log(f"  {name}: {time.time() - t0:.1f}s")
    return out


# ---------------------------------------------------------------- loudness
def loudness():
    r = run(["ffmpeg", "-hide_banner", "-nostats", "-i", WD / "audio.wav", "-af", "ebur128=peak=true", "-f", "null", "-"])
    tail = r.stderr[r.stderr.rfind("Summary:"):]

    def grab(pat):
        m = re.search(pat, tail)
        return float(m.group(1)) if m else None
    return {"lufs": grab(r"I:\s+(-?[\d.]+) LUFS"), "lra_lu": grab(r"LRA:\s+(-?[\d.]+) LU"),
            "true_peak_dbfs": grab(r"Peak:\s+(-?[\d.]+) dBFS")}


# ---------------------------------------------------------------- stems
def stems():
    mode = ARGS.stems
    if mode == "off":
        return {"model": None, "names": []}
    import soundfile as sf
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    name = "htdemucs_6s" if mode == "6" else "htdemucs"
    model = get_model(name)
    model.eval()
    torch.set_num_threads(os.cpu_count() or 4)
    wav = audio_array(WD / "audio.wav", sr=model.samplerate, ch=2).T.copy()
    ref = wav.mean(0)
    mu, sd = float(ref.mean()), float(ref.std()) or 1.0
    x = torch.from_numpy((wav - mu) / sd)[None]
    with torch.no_grad():
        out = apply_model(model, x, device="cpu", split=True, overlap=0.25, progress=False)[0]
    out = out * sd + mu
    (WD / "stems").mkdir(exist_ok=True)
    for src, y in zip(model.sources, out):
        sf.write(WD / "stems" / f"{src}.wav", np.clip(y.numpy().T, -1, 1), model.samplerate, subtype="PCM_16")
    return {"model": name, "names": list(model.sources)}


class Audio:
    """The mix and its stems as mono arrays at SR, loaded once."""

    def __init__(self, st):
        self.mix = audio_array(WD / "audio.wav", SR)
        self.names = st["names"]
        self.s = {n: audio_array(WD / "stems" / f"{n}.wav", SR) for n in self.names}
        n = len(self.mix)
        for k in self.s:
            a = self.s[k]
            self.s[k] = np.pad(a, (0, max(0, n - len(a))))[:n]
        self.dur = n / SR

    def has(self, name):
        return name in self.s

    def pitched(self):
        """Everything that carries harmony: the mix without voice and drums."""
        if not self.names:
            import librosa
            return librosa.effects.harmonic(self.mix, margin=3.0)
        return sum(self.s[n] for n in self.names if n not in ("vocals", "drums"))

    def backing(self):
        return sum(self.s[n] for n in self.names if n != "vocals") if self.names else self.mix


# ---------------------------------------------------------------- beats
def onset_times_drums(A):
    """Drum hits by band, each band listened to on its own so a quiet hat isn't hidden by a kick:
    kick = an attack below 120 Hz, snare/clap = a strong attack at 1-5 kHz, hat = an attack above 7 kHz."""
    import librosa
    from scipy.signal import find_peaks
    d = A.s["drums"] if A.has("drums") else librosa.effects.percussive(A.mix, margin=3.0)
    hop = 256
    X = np.abs(librosa.stft(d, n_fft=1024, hop_length=hop)) ** 2
    fr = librosa.fft_frequencies(sr=SR, n_fft=1024)
    bands = {"kick": (30, 120, 0.30), "snare": (1000, 5000, 0.40), "hat": (7000, 11025, 0.18)}
    found = {}
    for k, (lo, hi, rel) in bands.items():
        env = np.sqrt(X[(fr >= lo) & (fr < hi)].sum(axis=0))
        nov = np.maximum(0, np.diff(env, prepend=env[0]))
        if nov.max() <= 0:
            found[k] = np.array([])
            continue
        pk, pr = find_peaks(nov, distance=5, height=0.02 * nov.max())
        if len(pk) < 4:
            found[k] = np.array([])
            continue
        ref = np.percentile(pr["peak_heights"], 92)
        found[k] = pk[pr["peak_heights"] >= rel * ref] * hop / SR
    if sum(len(v) for v in found.values()) < 8:
        return []
    # a kick's click isn't a snare: drop a "snare" that lands on a kick unless it's as loud as the real ones
    hits = {}
    for k in ("kick", "snare", "hat"):
        for t in found[k]:
            key = next((u for u in hits if abs(u - t) < 0.035), None)
            if key is None:
                hits[float(t)] = [k]
            elif k not in hits[key]:
                hits[key].append(k)
    return [{"t": round(t, 4), "k": ks} for t, ks in sorted(hits.items())]


def attack_times(x):
    """Note attacks in any signal: peaks in the rise of its energy, timed to about 10 ms."""
    import librosa
    from scipy.signal import find_peaks
    env = np.sqrt((np.abs(librosa.stft(x, n_fft=1024, hop_length=256)) ** 2).sum(axis=0))
    nov = np.maximum(0, np.diff(env, prepend=env[0]))
    if nov.max() <= 0:
        return np.array([])
    pk, pr = find_peaks(nov, distance=5, height=0.02 * nov.max())
    if len(pk) < 4:
        return np.array([])
    return pk[pr["peak_heights"] >= 0.04 * np.percentile(pr["peak_heights"], 92)] * 256 / SR


def beats(A, hits):
    import librosa
    src = A.s["drums"] if A.has("drums") and rms(A.s["drums"]) > 0.05 * rms(A.backing()) else A.backing()
    oenv = librosa.onset.onset_strength(y=src, sr=SR, hop_length=HOP)
    oenv_all = librosa.onset.onset_strength(y=A.backing(), sr=SR, hop_length=HOP)
    if oenv.max() <= 0 or rms(src) < 1e-4:
        oenv = oenv_all
    tempo, bf = librosa.beat.beat_track(onset_envelope=oenv, sr=SR, hop_length=HOP, start_bpm=110, tightness=100,
                                        trim=False)
    bt = librosa.frames_to_time(bf, sr=SR, hop_length=HOP)
    if len(bt) < 8:
        raise SystemExit("no steady beat found: is this music?")
    note = None
    # Octave check against the backbeat: snares two beats apart is the normal reading.
    sn = np.array([h["t"] for h in hits if "snare" in h["k"]])
    period = float(np.median(np.diff(bt)))
    if len(sn) >= 16:
        ioi = np.diff(sn)
        ioi = ioi[(ioi > 0.15) & (ioi < 6)]
        if len(ioi) >= 12:
            r = ioi / period
            share4 = float(np.mean(np.abs(r - 4) < 0.45))
            share1 = float(np.mean(np.abs(r - 1) < 0.12))
            bpm0 = 60 / period
            if share4 >= 0.55 and bpm0 >= 125:
                # keep the parity the snares sit on
                d0 = np.mean([np.min(np.abs(bt[0::2] - s)) for s in sn])
                d1 = np.mean([np.min(np.abs(bt[1::2] - s)) for s in sn])
                bt = bt[0::2] if d0 <= d1 else bt[1::2]
                note = f"beat tracker said {bpm0:.0f} BPM; snares sit 4 of those beats apart, so the beat was halved"
            elif share1 >= 0.55 and bpm0 <= 95:
                mid = (bt[:-1] + bt[1:]) / 2
                bt = np.sort(np.concatenate([bt, mid]))
                note = f"beat tracker said {bpm0:.0f} BPM; a snare on every one of those beats, so the beat was doubled"
    # The tracker's beats sit a little after the attacks they follow (more so where there are no drums).
    # Slide each beat onto the nearest attack, smoothed over its neighbours, or a downbeat hit lands at
    # the end of the bar before it.
    ht = np.sort(np.r_[[h["t"] for h in hits if "kick" in h["k"] or "snare" in h["k"]], attack_times(A.backing())])
    nudge = 0.0
    if len(ht) >= 16:
        from scipy.ndimage import median_filter
        d = np.array([ht[np.argmin(np.abs(ht - b))] - b for b in bt])
        ok = np.abs(d) < 0.09
        if ok.sum() >= 0.3 * len(bt):
            d = np.interp(np.arange(len(bt)), np.flatnonzero(ok), d[ok])
            d = median_filter(d, size=5, mode="nearest")
            nudge = float(np.median(d))
            bt = np.maximum(bt + d, 0)
            bt = bt[np.r_[True, np.diff(bt) > 0.05]]
    ibi = np.diff(bt)
    period = float(np.median(ibi))
    bpm = 60 / period
    # tempo drift: local tempo over 8-beat windows
    loc = 60 / np.array([np.median(ibi[i:i + 8]) for i in range(0, max(1, len(ibi) - 8), 4)])
    return {"bpm": round(bpm, 1), "bpm_rounded": int(round(bpm)), "half_time_bpm": round(bpm / 2, 1),
            "double_time_bpm": round(bpm * 2, 1), "beat_times": [round(float(t), 4) for t in bt],
            "tempo_min": round(float(loc.min()), 1), "tempo_max": round(float(loc.max()), 1),
            "steady": bool(loc.max() - loc.min() < 0.04 * bpm), "octave_note": note,
            "grid_nudge_ms": round(nudge * 1000)}


def chroma_feats(A, tuning=None):
    import librosa
    pit = A.pitched()
    if tuning is None:
        tuning = float(librosa.estimate_tuning(y=pit, sr=SR))
    C = librosa.feature.chroma_cqt(y=pit, sr=SR, hop_length=HOP, tuning=tuning, bins_per_octave=36, n_octaves=6,
                                   fmin=librosa.note_to_hz("C1"))
    if A.has("bass"):
        Cb = librosa.feature.chroma_cqt(y=A.s["bass"], sr=SR, hop_length=HOP, tuning=tuning, bins_per_octave=36,
                                        n_octaves=3, fmin=librosa.note_to_hz("C1"))
    else:
        Cb = librosa.feature.chroma_cqt(y=pit, sr=SR, hop_length=HOP, tuning=tuning, bins_per_octave=36,
                                        n_octaves=2, fmin=librosa.note_to_hz("C1"))
    return C, Cb, tuning


def sync(X, bt, agg=np.median):
    """Aggregate frame features (d, T) between consecutive beat times -> (d, len(bt)-1)."""
    fr = np.clip(np.round((np.asarray(bt) - EARLY) * SR / HOP).astype(int), 0, X.shape[1])
    out = np.zeros((X.shape[0], len(fr) - 1), dtype=np.float32)
    for i in range(len(fr) - 1):
        a, b = fr[i], max(fr[i] + 1, fr[i + 1])
        out[:, i] = agg(X[:, a:b], axis=1) if a < X.shape[1] else 0
    return out


def frame_rms(x):
    import librosa
    return librosa.feature.rms(y=x, frame_length=2048, hop_length=HOP)[0]


def bar_grid(A, B, C, Cb, hits):
    """Pick the metre (3 or 4) and which beat is beat 1."""
    bt = np.array(B["beat_times"])
    nb = len(bt) - 1
    Cs = sync(C, bt)
    Cn = Cs / (np.linalg.norm(Cs, axis=0, keepdims=True) + 1e-9)
    change = np.r_[0, 1 - np.sum(Cn[:, 1:] * Cn[:, :-1], axis=0)]  # harmonic change entering each beat
    Bs = sync(Cb, bt)
    broot = np.argmax(Bs, axis=0)
    bchange = np.r_[0, (broot[1:] != broot[:-1]).astype(float)]
    kick = np.zeros(nb)
    for h in hits:
        if "kick" in h["k"]:
            i = int(np.argmin(np.abs(bt[:-1] - h["t"])))
            if abs(bt[i] - h["t"]) < 0.07:
                kick[i] += 1

    def z(v):
        return (v - v.mean()) / (v.std() + 1e-9)
    sig = z(change) + 0.7 * z(bchange) + 0.4 * z(kick)
    ac = np.correlate(sig - sig.mean(), sig - sig.mean(), "full")[len(sig) - 1:]
    ac = ac / (ac[0] + 1e-9)
    s3, s4 = float(ac[3] + ac[6]) / 2, float(ac[4] + ac[8]) / 2
    metre = 3 if (s3 > s4 + 0.08 and s3 > 0.1) else 4
    scores = [float(sig[p::metre].mean()) for p in range(metre)]
    phase = int(np.argmax(scores))
    srt = sorted(scores, reverse=True)
    starts = list(range(phase, nb - metre + 1, metre))
    bars = [{"i": i, "beat": s, "t0": round(float(bt[s]), 3), "t1": round(float(bt[s + metre]), 3)}
            for i, s in enumerate(starts)]
    return {"metre": metre, "phase": phase, "downbeat_margin": round(srt[0] - srt[1], 3),
            "metre_evidence": {"lag3": round(s3, 3), "lag4": round(s4, 3)}, "bars": bars,
            "pickup_s": round(float(bt[phase]), 3)}


# ---------------------------------------------------------------- key
KS_MAJ = np.array([6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88])
KS_MIN = np.array([6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17])


def key_of(chroma_mean):
    out = []
    for t in range(12):
        for mode, prof in (("major", KS_MAJ), ("minor", KS_MIN)):
            c = np.corrcoef(chroma_mean, np.roll(prof, t))[0, 1]
            out.append({"tonic": NOTES[t], "pc": t, "mode": mode, "score": round(float(c), 3)})
    return sorted(out, key=lambda k: -k["score"])


def key(C, tuning):
    rank = key_of(C.mean(axis=1))
    top, second = rank[0], rank[1]
    rel = (top["mode"] == "major" and second["mode"] == "minor" and (top["pc"] - 3) % 12 == second["pc"]) or \
          (top["mode"] == "minor" and second["mode"] == "major" and (top["pc"] + 3) % 12 == second["pc"])
    return {"tonic": top["tonic"], "pc": top["pc"], "mode": top["mode"], "name": f"{top['tonic']} {top['mode']}",
            "score": top["score"], "margin": round(top["score"] - second["score"], 3),
            "runner_up": f"{second['tonic']} {second['mode']}", "runner_up_is_relative": bool(rel),
            "candidates": [{"name": f"{k['tonic']} {k['mode']}", "score": k["score"]} for k in rank[:4]],
            "tuning_cents": round(tuning * 100, 1)}


# ---------------------------------------------------------------- chords
QUALS = [("", (0, 4, 7), 0.0), ("m", (0, 3, 7), 0.0), ("7", (0, 4, 7, 10), 0.035), ("maj7", (0, 4, 7, 11), 0.035),
         ("m7", (0, 3, 7, 10), 0.035), ("sus4", (0, 5, 7), 0.05), ("dim", (0, 3, 6), 0.06)]
ROMAN_MAJ = {0: "I", 1: "bII", 2: "II", 3: "bIII", 4: "III", 5: "IV", 6: "#IV", 7: "V", 8: "bVI", 9: "VI", 10: "bVII", 11: "VII"}
ROMAN_MIN = {0: "I", 1: "bII", 2: "II", 3: "III", 4: "#III", 5: "IV", 6: "#IV", 7: "V", 8: "VI", 9: "#VI", 10: "VII", 11: "#VII"}


def roman(root, qual, K):
    deg = (root - K["pc"]) % 12
    r = (ROMAN_MAJ if K["mode"] == "major" else ROMAN_MIN)[deg]
    if qual in ("m", "m7", "dim"):
        r = r.lower()
    return r + {"": "", "m": "", "7": "7", "maj7": "maj7", "m7": "7", "sus4": "sus4", "dim": "°"}[qual]


def roman_label(lab, K, shift=0):
    """'Am F' -> 'vi IV' in key K; shift moves the tonic for sections after a key change."""
    Ks = dict(K, pc=(K["pc"] + shift) % 12)
    out = []
    for c in lab.split():
        if c == "N":
            out.append("N")
            continue
        m = re.match(r"([A-G][#b]?)(.*)", c)
        out.append(roman(NOTES.index(m.group(1)), m.group(2), Ks))
    return " ".join(out)


def chords(C, Cb, B, G, K):
    bt = np.array(B["beat_times"])
    Cs = sync(C, bt)
    Bs = sync(Cb, bt)
    nb = Cs.shape[1]
    Cn = Cs / (np.linalg.norm(Cs, axis=0, keepdims=True) + 1e-9)
    Bn = Bs / (Bs.sum(axis=0, keepdims=True) + 1e-9)
    labels, T, pen = [], [], []
    for q, iv, p in QUALS:
        for r in range(12):
            t = np.zeros(12)
            t[[(r + i) % 12 for i in iv]] = 1
            T.append(t / np.linalg.norm(t))
            labels.append((r, q))
            pen.append(p)
    T, pen = np.array(T), np.array(pen)
    em = T @ Cn - pen[:, None]                                  # (S, nb)
    roots = np.array([l[0] for l in labels])
    em += 0.18 * Bn[roots, :]                                   # the bass usually plays the root
    energy = Cs.sum(axis=0)
    quiet = energy < 0.08 * np.percentile(energy, 90)
    em = np.vstack([em, np.where(quiet, 2.0, 0.35)[None, :]])   # last state: no chord
    labels.append((None, "N"))
    S = em.shape[0]
    # Viterbi: changing chord costs more off the bar line than on it
    metre, phase = G["metre"], G["phase"]
    cost = np.full(nb, 0.22)
    pos = (np.arange(nb) - phase) % metre
    cost[pos == 0] = 0.05
    if metre == 4:
        cost[pos == 2] = 0.12
    dp = em[:, 0].copy()
    back = np.zeros((S, nb), dtype=np.int32)
    for i in range(1, nb):
        best = int(np.argmax(dp))
        stay = dp
        move = dp[best] - cost[i]
        take = move > stay
        back[:, i] = np.where(take, best, np.arange(S))
        dp = np.where(take, move, stay) + em[:, i]
    path = np.zeros(nb, dtype=np.int32)
    path[-1] = int(np.argmax(dp))
    for i in range(nb - 1, 0, -1):
        path[i - 1] = back[path[i], i]

    def name(s):
        r, q = labels[s]
        return "N" if r is None else NOTES[r] + q
    per_beat = [name(s) for s in path]
    raw = T @ Cn                                                # how well the chosen chord fits the notes heard
    fit = [float(raw[path[i], i]) for i in range(nb) if labels[path[i]][0] is not None]
    bars = []
    for b in G["bars"]:
        seq = per_beat[b["beat"]:b["beat"] + metre]
        if metre == 4:
            h1, h2 = Counter(seq[:2]).most_common(1)[0][0], Counter(seq[2:]).most_common(1)[0][0]
            lab = h1 if h1 == h2 else f"{h1} {h2}"
        else:
            lab = Counter(seq).most_common(1)[0][0]
        bars.append(lab)

    dur = Counter()
    for c in per_beat:
        dur[c] += 1
    total = sum(dur.values())
    changes = sum(1 for a, b in zip(per_beat, per_beat[1:]) if a != b)
    return {"per_beat": per_beat, "per_bar": bars, "per_bar_roman": [roman_label(b, K) for b in bars],
            "share_pct": {c: round(n / total * 100, 1) for c, n in dur.most_common(10)},
            "changes_per_bar": round(changes / max(1, len(G["bars"])), 2),
            "sevenths_pct": round(sum(n for c, n in dur.items() if c.endswith("7")) / total * 100, 1),
            "fit": round(float(np.mean(fit)), 3) if fit else 0.0}


def loop_of(seq):
    """The shortest chord loop that explains most of a section: (loop, bars covered %)."""
    seq = list(seq)
    if not seq:
        return [], 0
    tri = [re.sub(r"maj7|7", "", c) for c in seq]   # F and Fmaj7 are the same step of a loop
    cands = []
    for L in (1, 2, 4, 8):
        if len(seq) < 2 * L and L > 1:
            continue
        chunks = [tuple(tri[i:i + L]) for i in range(0, len(seq) - L + 1, L)]
        top, n = Counter(chunks).most_common(1)[0]
        shown = Counter(tuple(seq[i:i + L]) for i in range(0, len(seq) - L + 1, L)
                        if tuple(tri[i:i + L]) == top).most_common(1)[0][0]
        cands.append((list(shown), n * L / len(seq), L))
    for loop, cov, L in cands:
        if cov >= (0.7 if L == 1 else 0.6):
            return loop, round(cov * 100)
    loop, cov, L = max(cands, key=lambda c: c[1])
    if cov < 0.34:                       # nothing repeats: show the first bars as they are
        k = min(len(seq), 4)
        return seq[:k], round(k / len(seq) * 100)
    return loop, round(cov * 100)


# ---------------------------------------------------------------- structure
def bar_levels(A, G):
    """dB per bar for the mix and every stem."""
    edges = np.array([b["t0"] for b in G["bars"]] + [G["bars"][-1]["t1"]])
    fr = np.clip(np.round((edges - EARLY) * SR / HOP).astype(int), 0, None)
    out = {}
    for n, x in [("mix", A.mix)] + [(n, A.s[n]) for n in A.names]:
        r = frame_rms(x)
        out[n] = [round(db(np.sqrt(np.mean(r[a:max(a + 1, b)] ** 2))) if a < len(r) else -120.0, 1)
                  for a, b in zip(fr[:-1], fr[1:])]
    return out


def activity(L):
    """Which stems are really playing in each bar. Demucs leaves a ghost of the mix in empty stems, so a
    stem counts only when it's within 24 dB of its own loud level and within 30 dB of the mix."""
    mix = np.array(L["mix"])
    act, present = {}, {}
    mix_ref = np.percentile(mix, 90)
    for n, v in L.items():
        if n == "mix":
            continue
        v = np.array(v)
        ref = np.percentile(v, 95)
        present[n] = bool(ref > mix_ref - 28)
        act[n] = ((v > ref - 24) & (v > mix - 30) & (v > -55) & present[n]).tolist()
    return act, present


def structure(A, G, C, L, act, lines):
    import librosa
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.ndimage import gaussian_filter1d
    from scipy.signal import find_peaks
    bars = G["bars"]
    n, metre = len(bars), G["metre"]
    bt_edges = []
    for b in bars:
        bt_edges += list(np.linspace(b["t0"], b["t1"], metre, endpoint=False))
    bt_edges.append(bars[-1]["t1"])
    Cs = sync(C, bt_edges)
    Cs = Cs / (np.linalg.norm(Cs, axis=0, keepdims=True) + 1e-9)
    Fc3 = Cs.T.reshape(n, metre, 12)                              # the harmony of each bar, beat by beat
    M = librosa.feature.mfcc(y=A.mix, sr=SR, n_mfcc=14, hop_length=HOP)[1:]
    edges = [b["t0"] for b in bars] + [bars[-1]["t1"]]
    Fm = sync(M, edges, agg=np.mean).T
    Fm = (Fm - Fm.mean(0)) / (Fm.std(0) + 1e-9)
    Fs = np.array([L[k] for k in L]).T
    Fs = np.clip(Fs, -70, 0)
    Fs = (Fs - Fs.mean(0)) / (Fs.std(0) + 1e-9)

    def cos(F, F2=None):
        F2 = F if F2 is None else F2
        Fn = F / (np.linalg.norm(F, axis=1, keepdims=True) + 1e-9)
        F2n = F2 / (np.linalg.norm(F2, axis=1, keepdims=True) + 1e-9)
        return Fn @ F2n.T
    flat = Fc3.reshape(n, -1)
    # Sc[r][i, j]: bar i against bar j moved up r semitones (so a chorus sung a tone higher still matches)
    Sc = {r: cos(flat, np.roll(Fc3, r, axis=2).reshape(n, -1)) for r in range(-3, 4)}
    rest = 0.3 * cos(Fm) + 0.25 * cos(Fs)
    S = 0.45 * Sc[0] + rest

    def novelty(w, X):  # checkerboard: where the last w bars stop resembling the next w
        g = np.exp(-0.5 * (np.arange(-w, w) + 0.5) ** 2 / (w / 2) ** 2)
        sg = np.sign(np.arange(-w, w) + 0.5)
        ker = np.outer(g, g) * np.outer(sg, sg)
        Sp = np.pad(X, w, mode="edge")
        v = np.maximum(np.array([np.sum(Sp[i:i + 2 * w, i:i + 2 * w] * ker) for i in range(n)]), 0)
        return v / (v.max() + 1e-9)
    nov = gaussian_filter1d(novelty(4, S) + 0.7 * novelty(2, S), 0.5)
    rng = nov.max() - nov.min() + 1e-9
    peaks, _ = find_peaks(nov, distance=4, prominence=0.10 * rng)
    bounds = set(int(p) for p in peaks if 2 <= p <= n - 2)
    # a new chord loop under the same band (verse into pre-chorus) barely moves the curve above:
    # look at the harmony alone and add the changes it shows that sit clear of a boundary
    nov_h = novelty(4, Sc[0])
    ph, _ = find_peaks(nov_h, distance=4, prominence=0.45)
    for p_ in ph:
        if 4 <= p_ <= n - 4 and not any(abs(int(p_) - b) < 4 for b in bounds):
            bounds.add(int(p_))
    # sections come in fours: when the bar next door scores about the same and makes the section
    # a multiple of 4 bars, take that one
    fixed, prev = [], 0
    for b in sorted(bounds):
        if (b - prev) % 4:
            alt = [c for c in (b - 1, b + 1) if (c - prev) % 4 == 0 and 2 <= c <= n - 2 and nov[c] >= 0.85 * nov[b]]
            if alt:
                b = alt[0]
        if b - prev >= 2:
            fixed.append(b)
            prev = b
    bounds = set(fixed)
    # the voice coming in or dropping out for 4+ bars is a boundary whatever the harmony does
    if "vocals" in act:
        v = np.array(act["vocals"], dtype=int)
        for i in range(2, n - 2):
            if v[i] != v[i - 1] and abs(v[i:i + 4].mean() - v[max(0, i - 4):i].mean()) >= 0.75 \
                    and not any(abs(i - b) <= 2 for b in bounds):
                bounds.add(i)
    cuts = [0] + sorted(bounds) + [n]
    segs = [[a, b] for a, b in zip(cuts[:-1], cuts[1:])]
    # fold fragments under 3 bars into the neighbour they resemble
    i = 0
    while i < len(segs) and len(segs) > 1:
        a, b = segs[i]
        if b - a < 3:
            left = S[a:b, segs[i - 1][0]:segs[i - 1][1]].mean() if i > 0 else -9
            right = S[a:b, segs[i + 1][0]:segs[i + 1][1]].mean() if i < len(segs) - 1 else -9
            if left >= right:
                segs[i - 1][1] = b
            else:
                segs[i + 1][0] = a
            segs.pop(i)
            i = max(0, i - 1)
        else:
            i += 1
    k = len(segs)
    texts, sung_share = [], []
    for a, b in segs:
        t0, t1 = bars[a]["t0"], bars[b - 1]["t1"]
        mine = [norm_line(l["text"]) for l in lines if t0 <= (l["t0"] + l["t1"]) / 2 < t1]
        texts.append(" ".join(mine) if len(mine) >= 2 else "")
        sung_share.append(float(np.mean(act["vocals"][a:b])) if "vocals" in act else 0.5)

    def sim(x, y):
        """How alike two sections are, bar against bar from their starts, and the transposition that fits."""
        (a0, a1), (b0, b1) = segs[x], segs[y]
        la, lb = a1 - a0, b1 - b0
        if min(la, lb) / max(la, lb) < 0.45:
            return 0.0, 0
        m = min(la, lb)
        ia, ib = np.arange(a0, a0 + m), np.arange(b0, b0 + m)
        base = float(np.mean(rest[ia, ib]))
        v = {r: base + 0.45 * float(np.mean(Sc[r][ib, ia])) for r in Sc}
        r = max(v, key=v.get)
        if r != 0 and v[r] < v[0] + 0.1:
            r = 0
        val = v[r]
        if abs(sung_share[x] - sung_share[y]) >= 0.5:      # with and without the singer: not the same section
            val *= 0.6
        if texts[x] and texts[y]:                           # the same words sung again are the same section
            ts = difflib.SequenceMatcher(None, texts[x], texts[y]).ratio()
            if ts >= 0.6:
                val = max(val, 0.5 + 0.5 * ts)
        return val, r
    shift = np.zeros((k, k), dtype=int)
    if k > 1:
        D = np.zeros((k, k))
        for x in range(k):
            for y in range(x + 1, k):
                v, r = sim(x, y)
                D[x, y] = D[y, x] = 1 - v
                shift[x, y] = r
        iu = np.triu_indices(k, 1)
        cl = fcluster(linkage(D[iu], "average"), t=ARGS.section_link, criterion="distance")
    else:
        D = np.zeros((1, 1))
        cl = np.array([1])
    order, letters, first = {}, [], {}
    for i, c in enumerate(cl):
        order.setdefault(int(c), chr(ord("A") + len(order)))
        first.setdefault(int(c), i)
        letters.append(order[int(c)])
    out = []
    for i, ((a, b), let) in enumerate(zip(segs, letters)):
        f = first[int(cl[i])]
        out.append({"letter": let, "bar0": a, "bar1": b, "bars": b - a, "t0": bars[a]["t0"], "t1": bars[b - 1]["t1"],
                    "semitones_vs_first": int(shift[f, i]) if f != i else 0,
                    "likeness_to_first": round(1 - float(D[f, i]), 2) if f != i else None})
    return {"sections": out, "novelty": [round(float(x), 3) for x in nov],
            "novelty_harmony": [round(float(x), 3) for x in nov_h],
            "likeness": [[round(1 - float(D[x, y]), 2) if x != y else 1.0 for y in range(k)] for x in range(k)]}


def name_sections(secs, L, act, vp, lines):
    """A first guess at what each section is, from what repeats (music and words), how loud it is and where
    the voice is. It's a guess: read lyrics.txt and the map before trusting it."""
    mix = np.array(L["mix"])
    has_v = "vocals" in act
    for s in secs:
        a, b = s["bar0"], s["bar1"]
        s["level_db"] = round(float(np.mean(mix[a:b])), 1)
        s["vocal_bars_pct"] = round(float(np.mean(act["vocals"][a:b])) * 100) if has_v else None
        s["active"] = [n for n in act if np.mean(act[n][a:b]) >= 0.5]
        pm = [p for p in vp[a:b] if p] if vp else []
        s["vocal_median_midi"] = round(float(np.median(pm)), 1) if len(pm) >= 2 else None
        mine = [l for l in lines if s["t0"] <= (l["t0"] + l["t1"]) / 2 < s["t1"]]
        s["_text"] = " ".join(norm_line(l["text"]) for l in mine)
        s["lines"] = len(mine)
        s["repeated_lines_pct"] = round(np.mean([l.get("repeats", 1) >= 2 for l in mine]) * 100) if mine else None
    song = float(np.mean([s["level_db"] for s in secs]))
    pitches = [s["vocal_median_midi"] for s in secs if s["vocal_median_midi"]]
    song_pitch = float(np.median(pitches)) if pitches else 0
    for s in secs:
        s["level_vs_song_db"] = round(s["level_db"] - song, 1)
    by = {}
    for i, s in enumerate(secs):
        by.setdefault(s["letter"], []).append(i)

    def sung(s):
        if not has_v:
            return True
        return (s["vocal_bars_pct"] or 0) >= 40 or s["lines"] >= 2
    names = [None] * len(secs)
    for i, s in enumerate(secs):
        if not sung(s):
            names[i] = "intro" if i == 0 else "outro" if i == len(secs) - 1 else "instrumental"
    sung_letters = {l: [i for i in idx if sung(secs[i])] for l, idx in by.items()}
    sung_letters = {l: idx for l, idx in sung_letters.items() if idx}
    same = {}
    for l, idx in sung_letters.items():
        texts = [secs[i]["_text"] for i in idx if secs[i]["_text"]]
        if len(texts) >= 2:
            same[l] = float(np.mean([difflib.SequenceMatcher(None, texts[0], t).ratio() for t in texts[1:]]))
    chorus = None
    if sung_letters:
        def score(l):
            idx = sung_letters[l]
            lvl = np.mean([secs[i]["level_vs_song_db"] for i in idx])
            pit = np.mean([(secs[i]["vocal_median_midi"] or song_pitch) - song_pitch for i in idx])
            rep = np.mean([(secs[i]["repeated_lines_pct"] or 0) / 100 for i in idx])
            return lvl + 0.3 * pit + 4 * same.get(l, 0) + 3 * rep + (1.5 if len(idx) >= 2 else 0)
        chorus = max(sung_letters, key=score)
    ch_idx = sung_letters.get(chorus, [])
    for l, idx in sung_letters.items():
        always_before_chorus = all(i + 1 in ch_idx for i in idx)
        for i in idx:
            if names[i]:
                continue
            prev = secs[i - 1] if i > 0 else None
            if l == chorus:
                names[i] = "chorus"
            elif len(idx) == 1 and len(ch_idx) >= 2 and ch_idx[1] < i < ch_idx[-1]:
                names[i] = "bridge"
            elif len(idx) == 1 and ch_idx and i > ch_idx[-1]:
                names[i] = "outro"
            elif always_before_chorus and secs[i]["bars"] <= 8 and prev is not None and sung(prev) \
                    and prev["letter"] not in (l, chorus):
                names[i] = "pre-chorus"
            else:
                names[i] = "verse"
    tot = Counter(n or "section" for n in names)
    count = Counter()
    for i, s in enumerate(secs):
        s["guess"] = names[i] or "section"
        count[s["guess"]] += 1
        s["name"] = s["guess"] if tot[s["guess"]] == 1 else f"{s['guess']} {count[s['guess']]}"
        s.pop("_text")
    return secs, {k: round(v, 2) for k, v in same.items()}


def key_changes(secs, C, G, K):
    """A repeat of a section that matches its first instance only when moved up or down is a key change,
    if the rest of the song from there on really is in the moved key (a pre-chorus on ii-V is not one)."""
    bars = G["bars"]
    out = []
    by = {}
    for s in secs:
        by.setdefault(s["letter"], []).append(s)

    def mean_chroma(b0, b1):
        a = int(bars[b0]["t0"] * SR / HOP)
        b = int(bars[b1 - 1]["t1"] * SR / HOP)
        return C[:, a:b].mean(axis=1)
    for let, group in by.items():
        if len(group) < 2:
            continue
        ref = mean_chroma(group[0]["bar0"], group[0]["bar1"])
        for s in group[1:]:
            cur = mean_chroma(s["bar0"], s["bar1"])
            cors = [float(np.corrcoef(cur, np.roll(ref, r))[0, 1]) for r in range(12)]
            r = int(np.argmax(cors))
            if r == 0 or cors[r] < 0.8 or cors[r] - cors[0] < 0.2:
                continue
            up = r if r <= 6 else r - 12
            after = key_of(mean_chroma(s["bar0"], len(bars)))[:2]
            want = (K["pc"] + up) % 12
            if not any(k["pc"] == want and k["mode"] == K["mode"] for k in after):
                continue
            out.append({"section": s["name"], "at_s": s["t0"], "semitones": up, "match": round(cors[r], 2),
                        "unshifted_match": round(cors[0], 2), "key_from_here": f"{after[0]['tonic']} {after[0]['mode']}",
                        "agrees_with_bar_matching": bool(s.get("semitones_vs_first") == up)})
    out.sort(key=lambda k: k["at_s"])
    return [k for i, k in enumerate(out) if i == 0 or k["semitones"] != out[i - 1]["semitones"]]


# ---------------------------------------------------------------- drums
def drum_patterns(hits, B, G, secs):
    bt = np.array(B["beat_times"])
    metre, phase, bars = G["metre"], G["phase"], G["bars"]
    steps = metre * 4
    nb = len(bars)
    grid = {k: np.zeros((nb, steps), dtype=np.int8) for k in ("kick", "snare", "hat")}
    fr_off, n_tri, n_str = [], 0, 0
    thirtysecond = 0
    for h in hits:
        k = int(np.searchsorted(bt, h["t"] + 0.02) - 1)
        if k < 0 or k >= len(bt) - 1:
            continue
        f = (h["t"] - bt[k]) / (bt[k + 1] - bt[k])
        f = min(max(f, 0), 0.999)
        if min(abs(f - 1 / 3), abs(f - 2 / 3)) < 0.055:
            n_tri += 1
        elif min(abs(f - 0.25), abs(f - 0.5), abs(f - 0.75)) < 0.055:
            n_str += 1
        if "hat" in h["k"] and 0.38 < f < 0.78:
            fr_off.append(f)
        if "hat" in h["k"] and min(abs(f - x) for x in (0.125, 0.375, 0.625, 0.875)) < 0.04:
            thirtysecond += 1
        st = int(round(f * 4))
        kb = k
        if st == 4:
            st, kb = 0, k + 1
        bi, pos = divmod(kb - phase, metre)
        if 0 <= bi < nb:
            for kind in h["k"]:
                grid[kind][bi, pos * 4 + st] = 1

    def pat(rows):
        p = rows.mean(axis=0) if len(rows) else np.zeros(steps)
        return "".join("x" if v >= 0.5 else "o" if v >= 0.25 else "." for v in p), p
    out = {"sections": {}, "steps_per_bar": steps}
    seen = set()
    for s in secs:
        if s["guess"] in seen or "drums" not in s["active"]:
            continue
        seen.add(s["guess"])
        d = {}
        for kind in ("kick", "snare", "hat"):
            st_, p = pat(grid[kind][s["bar0"]:s["bar1"]])
            d[kind] = st_
            d[kind + "_p"] = [round(float(v), 2) for v in p]
        feel = []
        kp, sp, hp = (np.array(d[k + "_p"]) for k in ("kick", "snare", "hat"))
        if metre == 4:
            if all(kp[[0, 4, 8, 12]] >= 0.5):
                feel.append("four-on-the-floor kick")
            if sp[4] >= 0.5 and sp[12] >= 0.5:
                feel.append("backbeat on 2 and 4")
            elif sp[8] >= 0.5 and sp[4] < 0.3 and sp[12] < 0.3:
                feel.append("half-time (snare on 3)")
            off16 = int((hp[1::2] >= 0.5).sum())          # the "e" and "a" of each beat
            off8 = int((hp[[2, 6, 10, 14]] >= 0.5).sum())  # the "and" of each beat
            if off16 >= 6:
                feel.append("16th-note hats")
            elif off8 >= 3:
                feel.append("8th-note hats")
            elif off8 == 0 and off16 == 0:
                feel.append("few or no hats")
            if int((kp >= 0.5).sum()) >= 5 and any(kp[[3, 6, 7, 10, 11, 14]] >= 0.5):
                feel.append("syncopated kick")
        d["feel"] = feel
        out["sections"][s["guess"]] = d
    out["triplet_share_pct"] = round(n_tri / max(1, n_tri + n_str) * 100)
    out["subdivision"] = "triplet (shuffle, 6/8 or 12/8 feel)" if n_tri > 1.3 * n_str and n_tri >= 20 else "straight"
    if len(fr_off) >= 20 and out["subdivision"] == "straight":
        m = float(np.median(fr_off))
        out["swing_pct"] = round(m * 100)   # 50 = straight 8ths, 66 = full triplet swing
    out["hat_rolls"] = bool(thirtysecond >= 24)
    out["hits"] = {k: int(grid[k].sum()) for k in grid}
    return out


# ---------------------------------------------------------------- vocals
def vocals(A, G):
    import librosa
    if not A.has("vocals"):
        return None
    v = A.s["vocals"]
    if rms(v) < 1e-3:
        return {"present": False}
    sr2 = 11025
    v2 = librosa.resample(v, orig_sr=SR, target_sr=sr2)
    f0, voiced, prob = librosa.pyin(v2, fmin=65, fmax=1100, sr=sr2, frame_length=1024, hop_length=256,
                                    fill_na=np.nan)
    r = librosa.feature.rms(y=v2, frame_length=1024, hop_length=256)[0][:len(f0)]
    ok = voiced[:len(r)] & (prob[:len(r)] > 0.5) & (r > 0.1 * np.percentile(r, 95))
    f = f0[:len(r)][ok]
    if len(f) < 50:
        return {"present": False}
    t = np.arange(len(r)) * 256 / sr2
    midi = hz_to_midi(f)
    per_bar = []
    for b in G["bars"]:
        m = ok & (t >= b["t0"]) & (t < b["t1"])
        per_bar.append(round(float(np.median(hz_to_midi(f0[:len(r)][m]))), 1) if m.sum() >= 6 else None)
    p5, p50, p95 = (float(np.percentile(f, q)) for q in (5, 50, 95))
    reg = "low (likely male)" if p50 < 165 else "high (likely female)" if p50 > 215 else "middle (tenor or alto: check by ear)"
    # width of the vocal stem: doubles, harmonies and wide reverb all push it up
    st = audio_array(WD / "stems" / "vocals.wav", SR, ch=2)
    mid, side = (st[:, 0] + st[:, 1]) / 2, (st[:, 0] - st[:, 1]) / 2
    return {"present": True, "low": hz_to_note(p5), "median": hz_to_note(p50), "high": hz_to_note(p95),
            "low_hz": round(p5, 1), "median_hz": round(p50, 1), "high_hz": round(p95, 1),
            "range_semitones": round(float(np.percentile(midi, 95) - np.percentile(midi, 5)), 1),
            "register": reg, "sung_pct_of_song": round(float(ok.mean()) * 100, 1),
            "width_side_vs_mid_db": round(db(rms(side)) - db(rms(mid)), 1), "per_bar_midi": per_bar}


# ---------------------------------------------------------------- lyrics
HALLUC = re.compile(r"subscribe|đăng ký kênh|ghiền mì gõ|cảm ơn (các bạn )?đã (theo dõi|xem)|thanks for watching|"
                    r"hẹn gặp lại|like và share|amara\.org|phụ đề", re.I)


def transcribe(A):
    if ARGS.no_lyrics or not A.has("vocals"):
        return {"lines": [], "language": None, "skipped": True}
    from faster_whisper import WhisperModel
    v16 = audio_array(WD / "stems" / "vocals.wav", 16000)
    model = WhisperModel(ARGS.model, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
    lang = None if ARGS.lang == "auto" else ARGS.lang
    segs, info = model.transcribe(v16, language=lang, word_timestamps=True, vad_filter=False, beam_size=5,
                                  condition_on_previous_text=False, no_speech_threshold=0.6)
    lines, dropped = [], []
    for s in segs:
        text = s.text.strip()
        if not text:
            continue
        if HALLUC.search(text) or s.no_speech_prob > 0.8:
            dropped.append(text)
            continue
        ws = [{"w": w.word.strip(), "t0": round(w.start, 2), "t1": round(w.end, 2), "p": round(w.probability, 2)}
              for w in (s.words or []) if w.word.strip()]
        # one Whisper segment can hold several sung lines: break at a breath, or at punctuation once
        # the line has 4 words (so "Em ơi, ..." stays whole)
        cur = []
        for w in ws:
            if cur and (w["t0"] - cur[-1]["t1"] >= 0.6 or (len(cur) >= 4 and cur[-1]["w"][-1:] in ",.!?;")):
                lines.append(cur)
                cur = []
            cur.append(w)
        if cur:
            lines.append(cur)
    out = []
    for ws in lines:
        text = " ".join(w["w"] for w in ws)
        text = re.sub(r"\s+([,.!?])", r"\1", text).strip(" ,.;")
        text = text[:1].upper() + text[1:]
        out.append({"t0": ws[0]["t0"], "t1": ws[-1]["t1"], "text": text,
                    "p": round(float(np.mean([w["p"] for w in ws])), 2)})
    return {"lines": out, "language": info.language, "language_p": round(float(info.language_probability), 2),
            "dropped": dropped, "model": ARGS.model}


def norm_line(s):
    return " ".join(w.lower() for w in vi.words(s))


def clean_lines(tx, act, G):
    """Whisper's lines minus the ones it heard where the vocal stem is silent; syllables; which lines repeat."""
    lines = [dict(l) for l in tx.get("lines") or []]
    bars = G["bars"]
    if "vocals" in act:
        kept = []
        for ln in lines:
            idx = [i for i, b in enumerate(bars) if b["t1"] > ln["t0"] and b["t0"] < ln["t1"]]
            if idx and not any(act["vocals"][i] for i in idx):
                tx.setdefault("dropped", []).append(ln["text"])
            else:
                kept.append(ln)
        lines = kept
    norm = [norm_line(l["text"]) for l in lines]
    groups = []
    for i, a in enumerate(norm):
        lines[i]["syllables"] = vi.count_syllables(lines[i]["text"])
        if len(a.split()) < 2:
            continue
        for g in groups:
            if difflib.SequenceMatcher(None, a, norm[g[0]]).ratio() >= 0.8:
                g.append(i)
                break
        else:
            groups.append([i])
    for g in groups:
        for i in g:
            lines[i]["repeats"] = len(g)
    return lines, groups


def lyric_stats(tx, lines, groups, secs, same):
    if not lines:
        return {"lines": 0}
    for ln in lines:
        mid = (ln["t0"] + ln["t1"]) / 2
        ln["section"] = next((s["name"] for s in secs if s["t0"] <= mid < s["t1"]), None)
    toks, kinds = [], []
    for l in lines:
        t = vi.words(l["text"])
        toks += t
        kinds += vi.classify(t)
    per = {}
    for s in secs:
        ls = [l for l in lines if l.get("section") == s["name"]]
        if not ls:
            continue
        sch, tones = vi.rhyme_scheme([l["text"] for l in ls])
        syl = [l["syllables"] for l in ls]
        per[s["name"]] = {"lines": len(ls), "syllables_per_line": syl, "syllables_median": float(np.median(syl)),
                          "rhyme_scheme": sch, "end_tones": tones,
                          "syllables_per_bar": round(sum(syl) / s["bars"], 1),
                          "repeated_lines_pct": round(np.mean([l.get("repeats", 1) >= 2 for l in ls]) * 100)}
    hooks = sorted(({"count": len(g), "syllables": lines[g[0]]["syllables"], "first_at_s": lines[g[0]]["t0"],
                     "section": lines[g[0]].get("section")} for g in groups if len(g) >= 3),
                   key=lambda h: -h["count"])
    n_en = len(kinds) if tx.get("language") == "en" else sum(k == "en" for k in kinds)
    all_syl = [l["syllables"] for l in lines]
    n_groups = len(groups) + sum(1 for l in lines if "repeats" not in l)
    return {"lines": len(lines), "words": len(toks), "language": tx.get("language"),
            "english_words_pct": round(n_en / max(1, len(toks)) * 100, 1),
            "syllables_per_line_median": float(np.median(all_syl)),
            "mean_word_confidence": round(float(np.mean([l["p"] for l in lines])), 2),
            "per_section": per, "same_words_across_repeats": same, "hook_lines": hooks[:6],
            "unique_lines_pct": round(min(1, n_groups / max(1, len(lines))) * 100), "_lines": lines}


# ---------------------------------------------------------------- mix
def mix(A, L, act):
    from scipy.signal import welch
    st = audio_array(WD / "audio.wav", 44100, ch=2)
    l, r = st[:, 0].astype(np.float64), st[:, 1].astype(np.float64)
    mid, side = (l + r) / 2, (l - r) / 2
    f, P = welch(mid, 44100, nperseg=8192)
    _, Ps = welch(side, 44100, nperseg=8192)
    tot = P[(f >= 20) & (f < 20000)].sum() + 1e-18
    bands = [("sub_20_60", 20, 60), ("bass_60_250", 60, 250), ("low_mid_250_500", 250, 500), ("mid_500_2k", 500, 2000),
             ("high_mid_2k_6k", 2000, 6000), ("air_6k_20k", 6000, 20000)]
    bal = {n: round(10 * np.log10(P[(f >= lo) & (f < hi)].sum() / tot + 1e-18), 1) for n, lo, hi in bands}
    peak = float(max(np.abs(l).max(), np.abs(r).max()))
    out = {"band_db_vs_total": bal, "crest_db": round(db(peak) - db(rms(np.r_[l, r])), 1),
           "stereo_correlation": round(float(np.corrcoef(l, r)[0, 1]), 2) if l.std() > 0 and r.std() > 0 else 1.0,
           "side_vs_mid_db": round(db(rms(side)) - db(rms(mid)), 1),
           "low_end_side_vs_mid_db": round(10 * np.log10((Ps[f < 120].sum() + 1e-18) / (P[f < 120].sum() + 1e-18)), 1),
           "rolloff_hz": int(f[np.searchsorted(np.cumsum(P) / P.sum(), 0.99)])}
    if A.names:
        mix_lvl = db(rms(A.mix))
        out["stem_db_vs_mix"] = {n: round(db(rms(A.s[n])) - mix_lvl, 1) for n in A.names}
        if "vocals" in act and any(act["vocals"]):
            va = np.array(act["vocals"])
            v = np.array(L["vocals"])[va]
            others = [np.array(L[n])[va] for n in A.names if n != "vocals"]
            back = 10 * np.log10(np.sum([10 ** (o / 10) for o in others], axis=0) + 1e-12)
            out["vocal_vs_band_db"] = round(float(np.median(v - back)), 1)
        if A.has("bass"):
            fb, Pb = welch(A.s["bass"].astype(np.float64), SR, nperseg=8192)
            out["bass_sub_share_pct"] = round(float(Pb[fb < 60].sum() / (Pb.sum() + 1e-18)) * 100)
    return out


# ---------------------------------------------------------------- the map
SEC_COL = {"verse": "#257de0", "chorus": "#f47230", "pre-chorus": "#00b894", "instrumental": "#f2a600",
           "bridge": "#6a4ce2", "intro": "#b9b9b9", "outro": "#b9b9b9", "section": "#b9b9b9"}


def arrangement_map(M):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    ink, ink2, grid = "#191919", "#666666", "#e6e6e6"
    bars, secs, L = M["bars"], M["sections"], M["bar_levels"]
    n = len(bars)
    names = [s for s in M["stems"]["names"]]
    rows = len(names)
    fig, ax = plt.subplots(4, 1, figsize=(16, 9.2), sharex=True,
                           gridspec_kw={"height_ratios": [0.9, max(1.6, 0.42 * rows + 0.4), 1.5, 1.5], "hspace": 0.16})
    for a in ax:
        a.set_facecolor("white")
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            a.spines[sp].set_color(grid)
        a.tick_params(colors=ink2, labelsize=9, length=0)
        for s in secs[1:]:
            a.axvline(s["bar0"], color="white" if a is ax[0] else grid, lw=2 if a is ax[0] else 1, zorder=3)
    # sections
    a = ax[0]
    for s in secs:
        a.barh(0, s["bars"] - 0.12, left=s["bar0"] + 0.06, height=0.8, color=SEC_COL.get(s["guess"], "#b9b9b9"), zorder=2)
        lab = s["name"] if s["bars"] >= 6 else s["name"].replace("pre-chorus", "pre").replace("instrumental", "inst")
        on_dark = s["guess"] in ("verse", "bridge")
        a.text(s["bar0"] + s["bars"] / 2, 0, f"{lab}\n{s['bars']} bars", ha="center", va="center", fontsize=8.5,
               color="white" if on_dark else ink, zorder=4, linespacing=1.15)
        loop = s.get("loop_roman") or []
        if loop and s["bars"] >= 4:
            a.text(s["bar0"] + s["bars"] / 2, -0.62, "  ".join(loop)[:max(8, int(s["bars"] * 2.4))], ha="center",
                   va="top", fontsize=7.5, color=ink2, zorder=4)
    a.set_ylim(-1.15, 0.5)
    a.set_yticks([])
    a.spines["left"].set_visible(False)
    a.set_title(M["_title"], loc="left", fontsize=13, color=ink, pad=22)
    top = a.secondary_xaxis("top", functions=(lambda x: x, lambda x: x))
    tick_b = list(range(0, n, max(4, (n // 12) // 4 * 4)))
    top.set_xticks(tick_b)
    top.set_xticklabels([tc(bars[b]["t0"])[:-2] for b in tick_b], fontsize=8.5, color=ink2)
    top.tick_params(length=0)
    top.spines["top"].set_visible(False)
    # who plays: one lane per stem, darker = louder in that bar
    a = ax[1]
    if rows:
        cmap = LinearSegmentedColormap.from_list("seq", ["#ffffff", "#cce3fd", "#6aabf1", "#257de0", "#0e3d7e"])
        H = np.zeros((rows, n))
        for i, nm in enumerate(names):
            v = np.array(L[nm])
            ref = np.percentile(v, 95)
            H[i] = np.clip((v - (ref - 24)) / 24, 0, 1) * np.array(M["activity"][nm])
        a.imshow(H, aspect="auto", cmap=cmap, vmin=0, vmax=1, extent=(0, n, rows, 0), interpolation="nearest", zorder=1)
        for i in range(1, rows):
            a.axhline(i, color="white", lw=2, zorder=2)
        a.set_yticks(np.arange(rows) + 0.5)
        a.set_yticklabels(names, fontsize=9.5, color=ink)
        a.set_ylim(rows, 0)
    a.text(0, 1.02, "Who plays (darker = louder in that bar)", transform=a.transAxes, fontsize=9, color=ink2)
    # energy
    a = ax[2]
    lv = np.array(L["mix"])
    x = np.arange(n) + 0.5
    a.plot(x, lv, color="#257de0", lw=2, zorder=3)
    a.fill_between(x, lv, lv.min() - 1, color="#cce3fd", zorder=1, lw=0)
    a.set_ylim(max(lv.min() - 1, lv.max() - 30), lv.max() + 1.5)
    a.yaxis.grid(True, color=grid, lw=0.8)
    a.set_axisbelow(True)
    a.text(0, 1.02, "Loudness per bar (dB)", transform=a.transAxes, fontsize=9, color=ink2)
    # vocal pitch
    a = ax[3]
    vp = (M.get("vocals") or {}).get("per_bar_midi") or []
    pts = [(i + 0.5, p) for i, p in enumerate(vp) if p]
    if pts:
        px, py = zip(*pts)
        a.scatter(px, py, s=16, color="#257de0", zorder=3, linewidths=0)
        lo, hi = int(min(py)) - 2, int(max(py)) + 3
        ticks = [m for m in range(lo, hi) if m % 12 in ((0, 2, 4, 5, 7, 9, 11) if hi - lo <= 14 else (0, 4, 7))]
        a.set_yticks(ticks)
        a.set_yticklabels([f"{NOTES[m % 12]}{m // 12 - 1}" for m in ticks])
        a.set_ylim(lo, hi)
        a.yaxis.grid(True, color=grid, lw=0.8)
        a.set_axisbelow(True)
    a.text(0, 1.02, "Where the voice sits (median note per bar)", transform=a.transAxes, fontsize=9, color=ink2)
    a.set_xlim(0, n)
    a.set_xticks(tick_b)
    a.set_xticklabels([str(b + 1) for b in tick_b])
    a.set_xlabel("bar", fontsize=9, color=ink2)
    fig.savefig(IMG / "arrangement_map.png", dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ---------------------------------------------------------------- summary
def write_lyrics(M):
    ly = M["lyrics"]
    out = ["# Lyrics as Whisper heard them (sung words are often misheard: check before quoting)",
           "# This file is the songwriter's text. It stays in work/ and is never copied into a prompt.", ""]
    cur = None
    for l in ly.get("_lines", []):
        if l.get("section") != cur:
            cur = l.get("section")
            sec = next((s for s in M["sections"] if s["name"] == cur), None)
            out += ["", f"[{cur}]  {tc(sec['t0']) if sec else ''}"]
        rep = f"  x{l['repeats']}" if l.get("repeats", 1) >= 2 else ""
        out.append(f"{tc(l['t0'])}  ({l['syllables']:2d})  {l['text']}{rep}")
    (WD / "lyrics.txt").write_text("\n".join(out) + "\n", encoding="utf-8")


def write_summary(M):
    src, lo, B, K, G = M["source"], M["loudness"], M["tempo"], M["key"], M["grid"]
    S = [f"# {M['_title']}", ""]
    S += [f"Source: {src.get('webpage_url') or src.get('source')}  |  views {src.get('view_count')}  |  "
          f"uploaded {src.get('upload_date')}", ""]
    S += ["## The numbers", "", "| | |", "|---|---|",
          f"| Length | {tc(M['duration_s'])} ({len(M['bars'])} bars) |",
          f"| Tempo | **{B['bpm_rounded']} BPM** ({B['bpm']}; half-time reading {B['half_time_bpm']}, double {B['double_time_bpm']}); "
          f"{'steady' if B['steady'] else 'drifts'} {B['tempo_min']}-{B['tempo_max']} |",
          f"| Metre | {G['metre']}/4, {M['drums']['subdivision']} subdivision"
          + (f", swing {M['drums']['swing_pct']}% (50 = straight)" if M['drums'].get('swing_pct') else "") + " |",
          f"| Key | **{K['name']}** (score {K['score']}, margin {K['margin']} over {K['runner_up']}"
          f"{', its relative' if K['runner_up_is_relative'] else ''}); tuning {K['tuning_cents']:+} cents |",
          f"| Loudness | {lo['lufs']} LUFS integrated, range {lo['lra_lu']} LU, true peak {lo['true_peak_dbfs']} dBFS |"]
    if M.get("key_changes"):
        for kc in M["key_changes"]:
            S.append(f"| Key change | {kc['section']} at {tc(kc['at_s'])}: {kc['semitones']:+d} semitones "
                     f"(match {kc['match']} shifted vs {kc['unshifted_match']} unshifted), {kc['key_from_here']} from there |")
    else:
        S.append("| Key change | none found between repeats of a section |")
    v = M.get("vocals") or {}
    if v.get("present"):
        S.append(f"| Voice | {v['low']} to {v['high']} (5th-95th percentile, {v['range_semitones']} semitones), median {v['median']}; "
                 f"register: {v['register']}; sung {v['sung_pct_of_song']}% of the song |")
    S += ["", "## Sections", "",
          "Names are a first guess from repetition, loudness and where the voice is. Letters are what actually repeats.",
          "", "| # | Guess | Rep | Time | Bars | Level vs song | Playing | Chord loop | Roman | Voice | Lines | Syll/line | Rhyme |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    per = (M["lyrics"].get("per_section") or {})
    for i, s in enumerate(M["sections"]):
        p = per.get(s["name"], {})
        vm = s.get("vocal_median_midi")
        vn = f"{NOTES[int(round(vm)) % 12]}{int(round(vm)) // 12 - 1}" if vm else ""
        S.append(f"| {i + 1} | {s['name']} | {s['letter']} | {tc(s['t0'])}-{tc(s['t1'])} | {s['bars']} | {s['level_vs_song_db']:+} dB | "
                 f"{', '.join(s['active'])} | {' / '.join(s['loop'])} ({s['loop_cover_pct']}%) | {' / '.join(s['loop_roman'])} | {vn} | "
                 f"{p.get('lines', '')} | {' '.join(str(x) for x in p.get('syllables_per_line', []))[:40]} | "
                 f"`{p.get('rhyme_scheme', '')}` |")
    ch = M["chords"]
    S += ["", "## Harmony", "", f"- Chords by time: " + ", ".join(f"{c} {p}%" for c, p in ch["share_pct"].items()),
          f"- {ch['changes_per_bar']} chord changes per bar; sevenths {ch['sevenths_pct']}% of the time; "
          f"fit {ch['fit']} (1 = the notes heard are exactly the chord; under 0.75 = shaky labels)",
          "- Bar by bar: " + " | ".join(ch["per_bar"][:64]) + (" ..." if len(ch["per_bar"]) > 64 else "")]
    d = M["drums"]
    S += ["", "## Drums (one 16th per character; x = most bars, o = some bars)", "",
          "A hat mark under a snare can be the snare's own sizzle; judge the hats by the steps between.", ""]
    if d["sections"]:
        S.append("```")
        for name, p in d["sections"].items():
            S.append(f"{name:13s} hat   {p['hat']}")
            S.append(f"{'':13s} snare {p['snare']}")
            S.append(f"{'':13s} kick  {p['kick']}    {'; '.join(p['feel'])}")
        S.append("```")
    else:
        S.append("No drums found in any section.")
    S.append(f"- Triplet placements {d['triplet_share_pct']}% of off-beat hits; hat rolls (32nds): {'yes' if d['hat_rolls'] else 'no'}")
    S += ["", "## Arrangement", ""]
    pres = M["stems"].get("present") or {}
    if pres:
        S.append("- In the song: " + ", ".join(n for n, p in pres.items() if p) + ". Trace or absent: "
                 + (", ".join(n for n, p in pres.items() if not p) or "none"))
        for n, b in (M.get("entries") or {}).items():
            S.append(f"- {n} first enters at bar {b + 1} ({tc(M['bars'][b]['t0'])})")
        for e in M.get("drum_dropouts") or []:
            S.append(f"- drums drop out at bar {e['bar'] + 1} ({tc(e['t'])}) for {e['bars']} bar(s), {e['where']}")
    ly = M["lyrics"]
    S += ["", "## Lyrics (words in lyrics.txt; these are the shapes)", ""]
    if ly.get("lines"):
        S += [f"- {ly['lines']} lines, {ly['words']} words, language {ly['language']}, English words {ly['english_words_pct']}%; "
              f"median {ly['syllables_per_line_median']:g} syllables per line; {ly['unique_lines_pct']}% of lines are unique",
              f"- Whisper's mean word confidence {ly['mean_word_confidence']} (under 0.6 = misheard a lot)",
              "- Same words when a section repeats (1 = identical, a chorus; near 0 = new words, a verse): "
              + (", ".join(f"{k} {v}" for k, v in ly["same_words_across_repeats"].items()) or "no repeats with words")]
        for h in ly["hook_lines"]:
            S.append(f"- A line of {h['syllables']} syllables comes back {h['count']} times (first at {tc(h['first_at_s'])}, {h['section']})")
        for name, p in ly["per_section"].items():
            S.append(f"- {name}: {p['lines']} lines, rhyme `{p['rhyme_scheme']}`, end tones `{p['end_tones']}` (B bằng, T trắc, e English), "
                     f"{p['syllables_per_bar']} syllables per bar")
    else:
        S.append("No lyrics transcribed (instrumental, --no-lyrics, or no vocal stem).")
    m = M["mix"]
    S += ["", "## Mix", "", "- Balance (dB vs whole spectrum): " + ", ".join(f"{k} {v}" for k, v in m["band_db_vs_total"].items()),
          f"- Crest factor {m['crest_db']} dB; stereo correlation {m['stereo_correlation']}; side vs mid {m['side_vs_mid_db']} dB; "
          f"low end side vs mid {m['low_end_side_vs_mid_db']} dB; 99% of energy below {m['rolloff_hz']} Hz"]
    if m.get("stem_db_vs_mix"):
        S.append("- Stems vs mix (dB): " + ", ".join(f"{k} {v}" for k, v in m["stem_db_vs_mix"].items()))
    if m.get("vocal_vs_band_db") is not None:
        S.append(f"- Voice sits {m['vocal_vs_band_db']:+} dB against the band while singing; vocal stem width {v.get('width_side_vs_mid_db')} dB side vs mid")
    if m.get("bass_sub_share_pct") is not None:
        S.append(f"- {m['bass_sub_share_pct']}% of the bass stem's energy is below 60 Hz")
    S += ["", "## Warnings", ""] + ([f"- {w}" for w in M["warnings"]] or ["- none"])
    (WD / "summary.md").write_text("\n".join(S) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- main
def main():
    global WD, CACHE, IMG, ARGS
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("workdir")
    ap.add_argument("--stems", choices=["6", "4", "off"], default="6")
    ap.add_argument("--model", default="medium")
    ap.add_argument("--lang", default="vi")
    ap.add_argument("--no-lyrics", action="store_true")
    ap.add_argument("--redo", default="", help="comma-separated steps to run again")
    ap.add_argument("--section-link", type=float, default=0.30,
                    help="how alike two sections must be to share a letter (lower = stricter)")
    ARGS = ap.parse_args()
    ARGS.redo = set(x for x in ARGS.redo.split(",") if x)
    WD = Path(ARGS.workdir)
    CACHE, IMG = WD / "cache", WD / "img"
    CACHE.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(exist_ok=True)
    if not (WD / "audio.wav").exists():
        raise SystemExit(f"{WD}/audio.wav not found: run fetch.py first")
    meta = load(WD / "meta.json", {})
    t0 = time.time()
    lo = memo("loudness", loudness)
    st = memo("stems", stems)
    if st["names"] and not all((WD / "stems" / f"{n}.wav").exists() for n in st["names"]):
        ARGS.redo.add("stems")
        st = memo("stems", stems)
    A = Audio(st)
    hits = memo("drum_hits", lambda: onset_times_drums(A))
    B = memo("beats", lambda: beats(A, hits))
    C, Cb, tuning = chroma_feats(A)
    G = memo("grid", lambda: bar_grid(A, B, C, Cb, hits))
    K = memo("key", lambda: key(C, tuning))
    CH = memo("chords", lambda: chords(C, Cb, B, G, K))
    L = memo("bar_levels", lambda: bar_levels(A, G))
    act, present = activity(L)
    V = memo("vocals", lambda: vocals(A, G))
    TX = memo("transcript", lambda: transcribe(A))
    lines, groups = clean_lines(TX, act, G)
    ST = memo("structure", lambda: structure(A, G, C, L, act, lines))
    secs, same = name_sections(ST["sections"], L, act, (V or {}).get("per_bar_midi"), lines)
    KC = key_changes(secs, C, G, K)
    bar_shift = np.zeros(len(G["bars"]), dtype=int)       # Roman numerals follow the key after a key change
    for kc in sorted(KC, key=lambda k: k["at_s"]):
        b0 = next(s["bar0"] for s in secs if s["name"] == kc["section"])
        bar_shift[b0:] = kc["semitones"]
    CH["per_bar_roman"] = [roman_label(c, K, int(sh)) for c, sh in zip(CH["per_bar"], bar_shift)]
    for s in secs:
        s["loop"], s["loop_cover_pct"] = loop_of(CH["per_bar"][s["bar0"]:s["bar1"]])
        s["loop_roman"], _ = loop_of(CH["per_bar_roman"][s["bar0"]:s["bar1"]])
    D = drum_patterns(hits, B, G, secs)
    LY = lyric_stats(TX, lines, groups, secs, same)
    MX = memo("mix", lambda: mix(A, L, act))

    entries = {n: int(np.argmax(a)) for n, a in act.items() if any(a)}
    drops = []
    if "drums" in act:
        d = np.array(act["drums"], dtype=int)
        i = 4
        while i < len(d):
            if not d[i] and d[i - 4:i].all():
                j = i
                while j < len(d) and not d[j]:
                    j += 1
                if j - i <= 4 and j < len(d):
                    nxt = next((s["name"] for s in secs if s["bar0"] == j), None)
                    cur = next((s["name"] for s in secs if s["bar0"] <= i < s["bar1"]), "")
                    drops.append({"bar": i, "t": G["bars"][i]["t0"], "bars": j - i,
                                  "where": f"right before {nxt}" if nxt else f"inside {cur}"})
                i = j
            i += 1

    # warnings a reader needs before trusting a section
    if B["octave_note"]:
        WARN.append("Tempo: " + B["octave_note"] + ". Check the feel by ear; the other reading is in the table.")
    if K["margin"] < 0.05:
        WARN.append(f"Key: {K['name']} and {K['runner_up']} score almost the same. "
                    + ("They share the same notes (relative keys): decide by which chord feels like home."
                       if K["runner_up_is_relative"] else "Treat the key as uncertain."))
    if G["downbeat_margin"] < 0.15:
        WARN.append("Bar lines: beat 1 was a close call, so chords and drum patterns may be shifted by a beat or two.")
    if CH["fit"] < 0.75:
        WARN.append("Chords: the notes heard fit the chord labels loosely (dense, distorted or detuned harmony). "
                    "Trust the loop shape more than each label.")
    if not st["names"]:
        WARN.append("No stems (--stems off): arrangement, vocals, lyrics and the vocal level were not measured.")
    elif st["model"] == "htdemucs_6s":
        WARN.append("The guitar and piano stems are Demucs' weakest: synths, strings and pads land in 'other', and a "
                    "piano can leak into 'guitar'. Use listen.py to name the instruments.")
    if not B["steady"]:
        WARN.append(f"Tempo drifts ({B['tempo_min']}-{B['tempo_max']} BPM): a live or rubato performance, or a tempo change.")
    if LY.get("lines") and LY["mean_word_confidence"] < 0.6:
        WARN.append("Lyrics: Whisper was unsure of many words. Line counts and syllable counts hold up better than the words.")
    if TX.get("dropped"):
        WARN.append(f"Lyrics: dropped {len(TX['dropped'])} line(s) Whisper invented over silence or as an outro.")
    if len(secs) <= 2:
        WARN.append("Structure: almost no section boundaries found. Try --redo structure --section-link 0.2, or read the map.")
    letters = Counter(s["letter"] for s in secs)
    if len(secs) >= 5 and max(letters.values()) == 1:
        WARN.append("Structure: no section was matched with another. Try --redo structure --section-link 0.4.")
    if MX["side_vs_mid_db"] < -40:
        WARN.append("The source is mono: nothing can be said about stereo width.")
    if meta.get("source_audio", {}).get("bitrate_kbps", 999) < 100:
        WARN.append("Low-bitrate source: the top of the spectrum and the stereo width are the codec's, not the mix's.")

    title = (meta.get("track") or meta.get("title") or WD.name)
    artist = meta.get("artist") or meta.get("channel") or meta.get("uploader") or ""
    M = {"_title": f"{artist + ' - ' if artist and artist not in title else ''}{title}"[:110], "source": meta,
         "duration_s": round(A.dur, 2), "loudness": lo, "tempo": {k: v for k, v in B.items() if k != "beat_times"},
         "beat_times": B["beat_times"], "grid": {k: v for k, v in G.items() if k != "bars"}, "bars": G["bars"],
         "key": K, "key_changes": KC, "chords": CH, "sections": secs, "novelty": ST["novelty"],
         "stems": {"model": st["model"], "names": st["names"], "present": present}, "bar_levels": L, "activity": act,
         "entries": entries, "drum_dropouts": drops, "drums": D, "vocals": V,
         "lyrics": LY, "mix": MX, "warnings": WARN}
    write_lyrics(M)
    write_summary(M)
    arrangement_map(M)
    M["lyrics"] = {k: v for k, v in LY.items() if k != "_lines"}   # the words stay in lyrics.txt
    save(WD / "measures.json", M)
    log(f"done in {time.time() - t0:.0f}s: {WD / 'summary.md'}")


if __name__ == "__main__":
    main()
