"""Several measured songs side by side. What holds steady across an artist's songs is the style; what
moves from song to song is that song. Reads each <workdir>/measures.json.

Usage: python -I compare.py <workdir> <workdir> [...] [--out compare.md]
A row is STEADY when the songs agree (numbers within ±15% of their median, or the same label in at least
3 of 4 songs) and VARIES when they spread wide (beyond ±40%, or no majority label)."""
import argparse
import sys
from collections import Counter
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load  # noqa: E402

ROWS = [
    ("Length (s)", "duration_s"), ("Bars", "_bars"), ("Tempo (BPM)", "tempo.bpm_rounded"), ("Metre", "grid.metre"),
    ("Subdivision", "drums.subdivision"), ("Key mode", "key.mode"), ("Key", "key.name"), ("Key change", "_keychange"),
    ("Chord changes / bar", "chords.changes_per_bar"), ("Sevenths (%)", "chords.sevenths_pct"),
    ("Chorus loop (Roman)", "_chorus_loop"), ("Verse loop (Roman)", "_verse_loop"),
    ("Section order", "_order"), ("Intro (bars)", "_intro_bars"), ("First chorus at (s)", "_first_chorus"),
    ("Chorus vs verse (dB)", "_lift"), ("Chorus drums", "_chorus_drums"), ("Verse drums", "_verse_drums"),
    ("Voice register", "vocals.register"), ("Voice low", "vocals.low"), ("Voice high", "vocals.high"),
    ("Voice range (semitones)", "vocals.range_semitones"), ("Sung (% of song)", "vocals.sung_pct_of_song"),
    ("Syllables / line", "lyrics.syllables_per_line_median"), ("English words (%)", "lyrics.english_words_pct"),
    ("Unique lines (%)", "lyrics.unique_lines_pct"), ("Stems present", "_stems"),
    ("Loudness (LUFS)", "loudness.lufs"), ("Loudness range (LU)", "loudness.lra_lu"), ("Crest (dB)", "mix.crest_db"),
    ("Voice vs band (dB)", "mix.vocal_vs_band_db"), ("Side vs mid (dB)", "mix.side_vs_mid_db"),
    ("Top genre (AST)", "_ast_genre"), ("Top genre (CLAP)", "_clap_genre"), ("Top voice (CLAP)", "_clap_voice"),
]


def first(m, guess):
    return next((s for s in m["sections"] if s["guess"] == guess), None)


def get(m, path):
    if path == "_bars":
        return len(m["bars"])
    if path == "_keychange":
        kc = m.get("key_changes") or []
        return f"{kc[0]['semitones']:+d} at {kc[0]['section']}" if kc else "none"
    if path in ("_chorus_loop", "_verse_loop"):
        s = first(m, path[1:-5])
        return " - ".join(s["loop_roman"]) if s else None
    if path == "_order":
        return " ".join({"intro": "I", "verse": "V", "pre-chorus": "P", "chorus": "C", "bridge": "B",
                         "instrumental": "X", "outro": "O"}.get(s["guess"], "?") for s in m["sections"])
    if path == "_intro_bars":
        s = first(m, "intro")
        return s["bars"] if s else 0
    if path == "_first_chorus":
        s = first(m, "chorus")
        return s["t0"] if s else None
    if path == "_lift":
        c, v = first(m, "chorus"), first(m, "verse")
        return round(c["level_db"] - v["level_db"], 1) if c and v else None
    if path in ("_chorus_drums", "_verse_drums"):
        p = (m["drums"]["sections"] or {}).get(path[1:-6])
        return "; ".join(p["feel"]) if p else "none"
    if path == "_stems":
        return ", ".join(n for n, p in (m["stems"].get("present") or {}).items() if p)
    if path in ("_ast_genre", "_clap_genre", "_clap_voice"):
        src, key = path[1:].split("_")
        xs = ((m.get("listen") or {}).get(src) or {}).get(key) or []
        return xs[0]["label"] if xs else None
    cur = m
    for k in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def verdict(vals):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return "", ""
    if all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vals):
        med = float(np.median(vals))
        spread = max(abs(v - med) for v in vals) / (abs(med) if med else 1)
        return f"{med:g}", "STEADY" if spread <= 0.15 else "VARIES" if spread > 0.4 else ""
    c = Counter(str(v) for v in vals).most_common(1)[0]
    share = c[1] / len(vals)
    return c[0], "STEADY" if share >= 0.75 else "VARIES" if share < 0.5 else ""


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("workdirs", nargs="+")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    ms = []
    for w in a.workdirs:
        m = load(Path(w) / "measures.json")
        if m is None:
            print(f"skip {w}: no measures.json")
            continue
        ms.append((Path(w), m))
    heads = [(m["_title"] or w.name)[:18] for w, m in ms]
    L = ["| Metric | " + " | ".join(heads) + " | Median / mode | |", "|---" * (len(heads) + 3) + "|"]
    for name, path in ROWS:
        vals = [get(m, path) for _, m in ms]
        if all(v is None for v in vals):
            continue
        med, tag = verdict(vals)
        cells = [("" if v is None else f"{v:g}" if isinstance(v, float) else str(v)) for v in vals]
        L.append(f"| {name} | " + " | ".join(cells) + f" | {med} | {tag} |")
    out = "\n".join(L) + "\n"
    if a.out:
        Path(a.out).write_text(out, encoding="utf-8")
        print("wrote", a.out)
    print(out)


if __name__ == "__main__":
    main()
