"""Vietnamese lyric helpers: split a syllable into onset / rhyme (van) / tone, count syllables, tell
Vietnamese from English words in a mixed line, and letter a block of lines by rhyme.

A written Vietnamese word is one syllable, so "syllables per line" is a word count for Vietnamese and
a vowel-group count for English words. Rhyme is judged on the line's last syllable:
  exact  = same van (everything after the first consonant, tone removed): "tình" / "mình"
  near   = same main vowel and same kind of ending (nasal, stop, glide, open): "tình" / "xanh" is not,
           "thương" / "vương" is exact, "yêu" / "chiều" is exact, "lòng" / "mong" is near
Tone class: bằng (level: no mark, huyền) or trắc (sharp: sắc, hỏi, ngã, nặng)."""
import re
import unicodedata

ONSETS = ["ngh", "ng", "nh", "gh", "gi", "kh", "ph", "th", "tr", "ch", "qu",
          "b", "c", "d", "đ", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "v", "x"]
CODAS = ["ng", "nh", "ch", "c", "m", "n", "p", "t"]
VOWELS = set("aăâeêioôơuưy")
TONES = {"̀": "huyền", "́": "sắc", "̃": "ngã", "̉": "hỏi", "̣": "nặng"}
QUALITY = {"̂", "̆", "̛"}  # circumflex, breve, horn: part of the vowel, not the tone
EN_COMMON = {"i", "you", "me", "my", "we", "the", "a", "and", "to", "of", "in", "on", "it", "is", "be", "so", "no",
             "love", "baby", "oh", "yeah", "hey", "go", "do", "don't", "for", "your", "all", "now", "one", "day",
             "night", "say", "let", "know", "see", "feel", "like", "just", "want", "need", "heart", "time", "way"}
WORD_RE = re.compile(r"[0-9A-Za-zÀ-ỹĐđ']+", re.UNICODE)


def words(line):
    return WORD_RE.findall(line)


def split_tone(syl):
    """'tình' -> ('tinh', 'huyền'); vowel-quality marks (ê, ơ, ă) are kept."""
    s = unicodedata.normalize("NFD", syl.lower())
    tone = "ngang"
    out = []
    for ch in s:
        if ch in TONES:
            tone = TONES[ch]
        else:
            out.append(ch)
    return unicodedata.normalize("NFC", "".join(out)), tone


def parse(syl):
    """-> dict(onset, rhyme, tone, tone_class, valid). valid=False when it isn't shaped like a
    Vietnamese syllable (an English word, a number, a name)."""
    base, tone = split_tone(syl)
    onset = ""
    for o in ONSETS:
        if base.startswith(o):
            # "gi" before a consonant or alone is g + i ("gìn" is rare; "gì" keeps i as the vowel)
            if o == "gi" and (len(base) == 2 or base[2] not in VOWELS):
                onset = "g" if len(base) > 2 else "gi"
                break
            onset = o
            break
    rest = base[len(onset):]
    if onset == "gi" and not rest:
        rest = "i"
    if onset == "qu":
        rest = "u" + rest  # qua -> ua, treated as the same van as "oa" below
    coda = ""
    for c in CODAS:
        if rest.endswith(c) and len(rest) > len(c):
            coda = c
            break
    nucleus = rest[:len(rest) - len(coda)] if coda else rest
    valid = bool(nucleus) and 1 <= len(nucleus) <= 3 and all(ch in VOWELS for ch in nucleus)
    if onset == "qu" and nucleus.startswith("u") and len(nucleus) > 1:
        nucleus = "o" + nucleus[1:] if nucleus[1] in "aăe" else nucleus  # qua~hoa, que~hoe
    if nucleus.startswith("yê"):
        nucleus = "iê" + nucleus[2:]  # yêu and chiều share the van iêu
    rhyme = nucleus + coda
    return {"onset": onset, "rhyme": rhyme, "nucleus": nucleus, "coda": coda, "tone": tone,
            "tone_class": "bằng" if tone in ("ngang", "huyền") else "trắc", "valid": valid}


def has_vi_marks(w):
    s = unicodedata.normalize("NFD", w.lower())
    return "đ" in s or any(ch in TONES or ch in QUALITY for ch in s)


def classify(tokens):
    """One of 'vi' / 'en' / 'num' per token. An unmarked word shaped like a Vietnamese syllable ("em",
    "anh", "to") is Vietnamese unless it's a common English word sitting next to a clearly English one."""
    kinds = []
    for t in tokens:
        low = t.lower()
        if low.isdigit():
            kinds.append("num")
        elif has_vi_marks(low):
            kinds.append("vi")
        elif not parse(low)["valid"] or "'" in low:
            kinds.append("en")
        else:
            kinds.append("?")
    for i, k in enumerate(kinds):
        if k != "?":
            continue
        near_en = any(0 <= j < len(kinds) and kinds[j] == "en" for j in (i - 1, i + 1))
        kinds[i] = "en" if (tokens[i].lower() in EN_COMMON and near_en) else "vi"
    return kinds


def en_syllables(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    if not w:
        return 1
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not w.endswith(("le", "ee")) and n > 1:
        n -= 1
    return max(1, n)


def count_syllables(line):
    toks = words(line)
    kinds = classify(toks)
    return sum(1 if k != "en" else en_syllables(t) for t, k in zip(toks, kinds))


CODA_KIND = {"m": "nasal", "n": "nasal", "ng": "nasal", "nh": "nasal", "p": "stop", "t": "stop", "c": "stop", "ch": "stop"}


def _plain(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))


def rhyme_keys(word, kind="vi"):
    """(exact, near) keys for the last syllable of a line."""
    if kind == "en":
        w = re.sub(r"[^a-z]", "", word.lower())
        m = re.search(r"[aeiouy]+[^aeiouy]*e?$", w)
        tail = m.group(0) if m else w
        return "en:" + tail, "en:" + tail[-2:]
    p = parse(word)
    nuc = _plain(p["nucleus"])
    main = nuc[-1] if p["coda"] or len(nuc) == 1 else nuc[-2]  # the vowel that carries the rhyme
    glide = "" if p["coda"] or len(nuc) == 1 else nuc[-1].replace("y", "i").replace("o", "u")
    return "vi:" + p["rhyme"], f"vi:{main}{glide}/{CODA_KIND.get(p['coda'], 'open')}"


def rhyme_scheme(lines):
    """Letter each line by its last syllable. Capital letter = exact rhyme with an earlier line in the
    block, lower-case = near rhyme only, '-' = rhymes with nothing here. Also returns the end tones."""
    ends = []
    for ln in lines:
        toks = words(ln)
        if not toks:
            ends.append(None)
            continue
        kinds = classify(toks)
        ends.append((toks[-1], kinds[-1]))
    keys = [rhyme_keys(*e) if e else (None, None) for e in ends]
    groups, member = [], [None] * len(lines)  # group: {"exact": set, "near": key, "lines": [(i, is_exact)]}
    for i, (ex, nr) in enumerate(keys):
        if ex is None:
            continue
        g = next((g for g in groups if ex in g["exact"]), None)
        exact = g is not None
        if g is None:
            g = next((g for g in groups if g["near"] == nr), None)
        if g is None:
            g = {"exact": set(), "near": nr, "lines": []}
            groups.append(g)
            exact = True
        g["exact"].add(ex)
        g["lines"].append((i, exact))
    letters, nxt = [" " if k[0] is None else "-" for k in keys], 0
    for g in groups:
        if len(g["lines"]) < 2:
            continue
        ch = chr(ord("A") + nxt % 26)
        nxt += 1
        for i, exact in g["lines"]:
            letters[i] = ch if exact else ch.lower()
    tones = []
    for e in ends:
        if not e:
            tones.append(" ")
        elif e[1] == "vi":
            tones.append("B" if parse(e[0])["tone_class"] == "bằng" else "T")
        else:
            tones.append("e")
    return "".join(letters), "".join(tones)


if __name__ == "__main__":
    import sys
    block = [l for l in sys.stdin.read().splitlines() if l.strip()]
    sch, tn = rhyme_scheme(block)
    for l, a, b in zip(block, sch, tn):
        print(f"{a} {b} {count_syllables(l):2d}  {l}")
