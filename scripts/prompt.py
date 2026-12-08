"""Turn the measurements into the raw material of a Suno / Udio prompt, and check a finished prompt.

  python -I prompt.py <workdir>                      write <workdir>/prompt_draft.md
  python -I prompt.py --check <prompts.md> <workdir> [<workdir> ...] [--style-limit 1000] [--lyrics-limit 5000]

The draft is facts in prompt order, not a finished prompt: the style tags each measurement supports (with
where it came from), a section-by-section skeleton with bar counts, line counts, syllables per line and
rhyme letters, and what to leave out. Claude writes the real prompt from it (references/prompt-guide.md).

--check reads the fenced blocks of a prompts file (```style, ```lyrics, ```exclude) and reports:
  - characters used against the field limits (anything past the limit is cut off silently by Suno)
  - the source's artist, title or channel named in a style block (Suno rejects artist names; so do we)
  - any run of 4 or more words in a row that is also in the source's lyrics (new words only)
  - per lyric section: lines, syllables per line, rhyme letters and end tones, to hold against the template
  - section tags that aren't in square brackets on their own line
Exit code 1 when a hard check fails."""
import argparse
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vi  # noqa: E402
from common import load, tc  # noqa: E402


def tempo_word(bpm):
    return ("very slow" if bpm < 66 else "slow" if bpm < 84 else "mid-tempo" if bpm < 108 else
            "upbeat" if bpm < 128 else "fast" if bpm < 150 else "very fast")


def top(xs, floor, key):
    return [x for x in (xs or []) if x.get(key, 0) >= floor]


def draft(WD):
    M = load(WD / "measures.json")
    if M is None:
        raise SystemExit("run measure.py first")
    L = M.get("listen") or {}
    T, K, D, V, X = M["tempo"], M["key"], M["drums"], M.get("vocals") or {}, M["mix"]
    secs = M["sections"]
    by = {}
    for s in secs:
        by.setdefault(s["guess"], []).append(s)
    tags = []  # (tag, why, kind)

    def add(tag, why, kind="measured"):
        tags.append((tag, why, kind))
    # --- genre and mood: the listening models propose, the reader decides
    for src, key, floor in (("ast", "score", 0.08), ("clap", "cos", 0.25)):
        for g in top((L.get(src) or {}).get("genre"), floor, key)[:3]:
            add(g["label"], f"{src.upper()} genre {g[key]}", "heard")
        for g in top((L.get(src) or {}).get("mood"), floor * 0.6, key)[:2]:
            add(g["label"], f"{src.upper()} mood {g[key]}", "heard")
    # --- tempo, metre, feel
    bpm = T["bpm_rounded"]
    add(f"{tempo_word(bpm)}, {bpm} BPM", f"beat grid {T['bpm']} BPM" + ("" if T["steady"] else ", drifting"))
    if M["grid"]["metre"] == 3:
        add("3/4 waltz time (or 6/8)", "bars group in threes", "measured")
    if D["subdivision"].startswith("triplet"):
        add("6/8 or shuffle feel", f"{D['triplet_share_pct']}% of off-beat drum hits sit on triplets")
    elif D.get("swing_pct") and D["swing_pct"] >= 57:
        add("swung groove", f"off-beat hats at {D['swing_pct']}% of the beat")
    feels = {}
    for name, p in D["sections"].items():
        for f in p["feel"]:
            feels.setdefault(f, []).append(name)
    for f, where in feels.items():
        add(f, "drum pattern in " + ", ".join(where))
    if D.get("hat_rolls"):
        add("trap hi-hat rolls", "32nd-note hat hits")
    if not D["sections"]:
        add("no drums", "no section has an active drum stem")
    # --- key and harmony
    add(f"{K['mode']} key ({K['name']})", f"key score {K['score']}, margin {K['margin']}"
        + (" (could be the relative key)" if K["runner_up_is_relative"] and K["margin"] < 0.08 else ""))
    for kc in M.get("key_changes") or []:
        add(f"key change {kc['semitones']:+d} semitones at the {kc['section']}", f"match {kc['match']} shifted")
    if M["chords"]["sevenths_pct"] >= 25:
        add("jazzy seventh chords", f"sevenths {M['chords']['sevenths_pct']}% of the time")
    # --- voice
    if V.get("present"):
        add(f"voice register: {V['register']}", f"median {V['median']}, range {V['low']}-{V['high']}")
        for v in top((L.get("ast") or {}).get("voice"), 0.05, "score")[:3]:
            add(v["label"], f"AST voice {v['score']}", "heard")
        for v in top((L.get("clap") or {}).get("voice"), 0.2, "cos")[:3]:
            add(v["label"], f"CLAP voice {v['cos']}", "heard")
        if (V.get("width_side_vs_mid_db") or -99) > -12:
            add("wide vocals (doubles, harmonies or big reverb)", f"vocal stem side vs mid {V['width_side_vs_mid_db']} dB")
        ch, ve = by.get("chorus"), by.get("verse")
        if ch and ve and ch[0].get("vocal_median_midi") and ve[0].get("vocal_median_midi"):
            lift = ch[0]["vocal_median_midi"] - ve[0]["vocal_median_midi"]
            if abs(lift) >= 2:
                add(f"chorus melody sits {abs(lift):.0f} semitones {'higher' if lift > 0 else 'lower'} than the verse",
                    "median vocal pitch per section")
    else:
        add("instrumental (no lead vocal)", "vocal stem empty or missing")
    # --- instruments
    pres = M["stems"].get("present") or {}
    for n, p in pres.items():
        if p and n not in ("vocals", "other"):
            add({"drums": "drums", "bass": "bass", "guitar": "guitar", "piano": "piano"}[n],
                f"{n} stem present ({X.get('stem_db_vs_mix', {}).get(n)} dB vs mix)")
    for src, key, floor in (("ast", "score", 0.06), ("clap", "cos", 0.2)):
        for g in top((L.get(src) or {}).get("instruments"), floor, key)[:5]:
            add(g["label"], f"{src.upper()} instrument {g[key]}", "heard")
    # --- arrangement and dynamics
    if "intro" in by and by["intro"][0]["active"]:
        add("intro: " + " + ".join(by["intro"][0]["active"]) + f", {by['intro'][0]['bars']} bars", "stems active in the intro")
    ch, ve = by.get("chorus"), by.get("verse")
    if ch and ve:
        d = ch[0]["level_db"] - ve[0]["level_db"]
        add(f"chorus {d:+.1f} dB against the verse" + (" (big lift)" if d >= 3 else " (flat dynamics)" if abs(d) < 1 else ""),
            "bar loudness per section")
        added = [n for n in ch[0]["active"] if n not in ve[0]["active"]]
        if added:
            add("chorus adds " + ", ".join(added), "stems active per section")
    for e in M.get("drum_dropouts") or []:
        add(f"drums stop for {e['bars']} bar(s) {e['where']}", f"bar {e['bar'] + 1}")
    # --- mix
    if X.get("vocal_vs_band_db") is not None:
        v = X["vocal_vs_band_db"]
        add("vocal-forward mix" if v >= 0 else "vocals tucked into the mix" if v < -5 else "balanced vocal level",
            f"voice {v:+} dB against the band")
    if X["side_vs_mid_db"] > -9:
        add("wide stereo mix", f"side vs mid {X['side_vs_mid_db']} dB")
    lo = M["loudness"]
    if lo.get("lufs") is not None:
        add("loud, compressed master" if lo["lufs"] > -9 else "dynamic, uncompressed master" if lo["lufs"] < -14 else
            "modern loudness", f"{lo['lufs']} LUFS, range {lo['lra_lu']} LU, crest {X['crest_db']} dB")
    if X.get("bass_sub_share_pct", 0) >= 45:
        add("deep sub bass (808-like)", f"{X['bass_sub_share_pct']}% of bass energy under 60 Hz")
    for g in top((L.get("clap") or {}).get("production"), 0.2, "cos")[:2]:
        add(g["label"], f"CLAP production {g['cos']}", "heard")

    ly = M.get("lyrics") or {}
    per = ly.get("per_section") or {}
    O = [f"# Prompt draft: {M['_title']}", "",
         "Raw material, in prompt order. Not a prompt yet: pick, merge and word these (references/prompt-guide.md).",
         "", "## Style tags the measurements support", "", "| Tag | From | Kind |", "|---|---|---|"]
    O += [f"| {t} | {w} | {k} |" for t, w, k in tags]
    O += ["", "## Structure skeleton", "",
          f"{len(M['bars'])} bars, {tc(M['duration_s'])}. One tag per section, then one placeholder per line "
          "(syllables, rhyme letter, end tone B bằng / T trắc). Write new words into this shape.", "", "```"]
    for s in secs:
        tag = s["name"].title()
        cue = []
        if s["guess"] in ("intro", "outro", "instrumental"):
            cue = [n for n in s["active"] if n != "vocals"]
        O.append(f"[{tag}]" + (f"  # {s['bars']} bars, {tc(s['t0'])}, level {s['level_vs_song_db']:+} dB, "
                               f"{', '.join(s['active'])}"
                               + (f", loop {' - '.join(s['loop_roman'])}" if s.get("loop_roman") else "")))
        p = per.get(s["name"])
        if p:
            for n, r, t in zip(p["syllables_per_line"], p["rhyme_scheme"], p["end_tones"]):
                O.append(f"({n} syllables, rhyme {r}, ends {t})")
        elif cue:
            O.append(f"(no words: {', '.join(cue)})")
        O.append("")
    O += ["```", ""]
    if ly.get("lines"):
        O += ["## Lyric shape", "",
              f"- Language {ly['language']}; English words {ly['english_words_pct']}%; median {ly['syllables_per_line_median']:g} syllables per line",
              f"- {100 - ly['unique_lines_pct']}% of lines are repeats of another line"]
        for h in ly.get("hook_lines") or []:
            O.append(f"- Hook: a {h['syllables']}-syllable line sung {h['count']} times, first in the {h['section']}")
        for name, p in per.items():
            O.append(f"- {name}: {p['syllables_per_bar']} syllables per bar")
    absent = [n for n, p in pres.items() if not p]
    O += ["", "## Leave out (candidates for the exclude field)", "",
          "- Stems that are trace or absent: " + (", ".join(absent) or "none"),
          "- Add what the listening scores rule out (e.g. no rap, no distorted guitar) after reading summary.md.", ""]
    if M.get("warnings"):
        O += ["## Read before trusting", ""] + [f"- {w}" for w in M["warnings"]] + [""]
    (WD / "prompt_draft.md").write_text("\n".join(O), encoding="utf-8")
    print(f"wrote {WD / 'prompt_draft.md'} ({len(tags)} tags, {len(secs)} sections)")


# ---------------------------------------------------------------- check
BLOCK = re.compile(r"```(style|lyrics|exclude)[^\n]*\n(.*?)```", re.S)
TAG = re.compile(r"^\s*\[([^\]]+)\]\s*$")


def plain(s):
    s = unicodedata.normalize("NFD", s.lower().replace("đ", "d"))
    return "".join(ch for ch in s if not unicodedata.combining(ch))


def source_names(meta):
    names = set()
    for k in ("artist", "channel", "uploader", "track", "title", "album"):
        v = meta.get(k)
        if not v or not isinstance(v, str):
            continue
        for part in re.split(r"\s*(?:[-|(),\[\]/]|ft\.?|feat\.?|x)\s*", v, flags=re.I):
            part = part.strip()
            if len(part) >= 4 and not re.fullmatch(r"(official|music video|mv|lyrics?|audio|video|topic|records?)( .*)?", part, re.I):
                names.add(part)
    return names


def check(path, workdirs, style_limit, lyrics_limit, ngram=4):
    text = Path(path).read_text(encoding="utf-8")
    blocks = BLOCK.findall(text)
    if not blocks:
        raise SystemExit("no ```style / ```lyrics / ```exclude blocks found")
    src_words, names = [], set()
    for wd in workdirs:
        wd = Path(wd)
        names |= source_names(load(wd / "meta.json", {}))
        for l in (load(wd / "cache" / "transcript.json", {}) or {}).get("lines", []):
            src_words.append([w.lower() for w in vi.words(l["text"])])
    flat = [w for ln in src_words for w in ln]
    grams = {tuple(flat[i:i + ngram]) for i in range(len(flat) - ngram + 1)}
    bad = 0
    for kind, body in blocks:
        body = body.strip("\n")
        n = len(body)
        limit = {"style": style_limit, "lyrics": lyrics_limit, "exclude": style_limit}[kind]
        flag = "OVER: the end is cut off" if n > limit else "ok"
        bad += n > limit
        print(f"\n[{kind}] {n}/{limit} characters  {flag}")
        if kind in ("style", "exclude"):
            for nm in names:
                if plain(nm) in plain(body):
                    print(f"  FAIL names the source: '{nm}'. Describe the sound instead.")
                    bad += 1
            if kind == "style" and n > 200:
                print(f"  note: first 200 characters carry the most weight: \"{body[:200]}\"")
            continue
        # lyrics
        sect, lines = None, []

        def flush():
            if not lines:
                return
            sch, tones = vi.rhyme_scheme(lines)
            syl = [vi.count_syllables(l) for l in lines]
            print(f"  [{sect}] {len(lines)} lines | syllables {' '.join(map(str, syl))} | rhyme {sch} | ends {tones}")
        words = []
        for raw in body.splitlines():
            ln = raw.strip()
            if not ln:
                continue
            m = TAG.match(ln)
            if m:
                flush()
                sect, lines = m.group(1), []
                continue
            if "[" in ln or "]" in ln:
                print(f"  note: a tag sharing a line with words may be sung aloud: {ln[:60]}")
            lines.append(ln)
            words += [w.lower() for w in vi.words(ln)]
        flush()
        hits, i = [], 0
        while i <= len(words) - ngram:
            if tuple(words[i:i + ngram]) in grams:
                j = i + ngram
                while j < len(words) and tuple(words[j - ngram + 1:j + 1]) in grams:
                    j += 1
                hits.append(" ".join(words[i:j]))
                i = j
            else:
                i += 1
        if hits:
            bad += 1
            print(f"  FAIL {len(hits)} run(s) of {ngram}+ words also in the source lyrics (write new words):")
            for h in hits[:8]:
                print(f"    \"{h}\"")
        elif grams:
            print(f"  ok: no run of {ngram}+ words shared with the source lyrics")
        else:
            print("  note: no source transcript to compare against")
    print("\n" + ("FAILED" if bad else "all checks passed"))
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--style-limit", type=int, default=1000)
    ap.add_argument("--lyrics-limit", type=int, default=5000)
    a = ap.parse_args()
    if a.check:
        if len(a.paths) < 2:
            raise SystemExit("usage: prompt.py --check <prompts.md> <workdir> [<workdir> ...]")
        sys.exit(check(a.paths[0], a.paths[1:], a.style_limit, a.lyrics_limit))
    for p in a.paths:
        draft(Path(p))


if __name__ == "__main__":
    main()
