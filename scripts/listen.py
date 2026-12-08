"""Listen to a measured song with free, local models and put words on what numbers can't: genre, mood,
instruments, the kind of voice, the production. These words are what a Suno or Udio style prompt is made of.

Two open models, both run on the CPU, no account or key:
  AST  (MIT/ast-finetuned-audioset-10-10-0.4593) tags audio with AudioSet's 527 classes: genres, moods,
       instruments, kinds of singing.
  CLAP (laion/larger_clap_general) scores a clip against labels written in plain English, for what
       AudioSet has no class for (a V-pop ballad, a breathy voice, a đàn tranh, a lo-fi mix).
The first run downloads about 1.2 GB of weights (cached after that).

Usage: python -I listen.py <workdir> [--no-clap] [--labels "label one; label two"]
Run measure.py first. With its stems, instruments are judged on the song without the voice and the voice
on the vocal stem; without stems everything is judged on the mix.
--labels adds your own plain-English labels (a sub-genre, an instrument you suspect) to CLAP's lists.
Writes listen.json, adds a "listen" block to measures.json and a Listening section to summary.md.
These are model judgements, not hearing: every label carries its score, and close scores mean "unsure"."""
import argparse
import os
import sys
import time
from pathlib import Path

import numpy as np

# public models, no token needed: keep Hugging Face from asking for one
os.environ.setdefault("HF_HUB_VERBOSITY", "error")
os.environ.setdefault("TRANSFORMERS_VERBOSITY", "error")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import audio_array, db, load, log, rms, save, tc  # noqa: E402

AST_ID = "MIT/ast-finetuned-audioset-10-10-0.4593"
CLAP_ID = "laion/larger_clap_general"

# ---- AudioSet classes (AST) ----
GENRES = ["Pop music", "Hip hop music", "Rock music", "Heavy metal", "Punk rock", "Rhythm and blues", "Soul music",
          "Reggae", "Country", "Funk", "Folk music", "Jazz", "Disco", "Classical music", "Opera", "Electronic music",
          "House music", "Techno", "Dubstep", "Drum and bass", "Electronica", "Electronic dance music", "Ambient music",
          "Trance music", "Music of Latin America", "Blues", "Music for children", "New-age music", "Vocal music",
          "A capella", "Gospel music", "Music of Asia", "Ska", "Independent music", "Swing music", "Traditional music",
          "Rock and roll", "Progressive rock", "Grunge", "Bluegrass"]
MOODS = ["Happy music", "Funny music", "Sad music", "Tender music", "Exciting music", "Angry music", "Scary music"]
INSTRUMENTS = ["Piano", "Electric piano", "Keyboard (musical)", "Synthesizer", "Sampler", "Guitar", "Electric guitar",
               "Acoustic guitar", "Steel guitar, slide guitar", "Bass guitar", "Double bass", "Drum kit", "Drum machine",
               "Snare drum", "Bass drum", "Hi-hat", "Cymbal", "Tambourine", "Percussion", "Orchestra", "String section",
               "Violin, fiddle", "Cello", "Brass instrument", "Trumpet", "Trombone", "Saxophone", "Flute", "Clarinet",
               "Organ", "Harp", "Glockenspiel", "Marimba, xylophone", "Vibraphone", "Ukulele", "Banjo", "Mandolin",
               "Zither", "Accordion", "Harmonica", "Bell", "Chime", "Clapping", "Finger snapping", "Whistling",
               "Scratching (performance technique)"]
SINGING = ["Singing", "Male singing", "Female singing", "Child singing", "Synthetic singing", "Rapping", "Humming",
           "Choir", "Chant", "Whispering", "Yodeling", "Speech", "Male speech, man speaking",
           "Female speech, woman speaking", "Speech synthesizer", "Shout", "Laughter"]

# ---- plain-English labels (CLAP). Phrase them the way you'd describe a recording. ----
GENRE_VOCAB = ["a Vietnamese pop ballad", "a sentimental piano ballad", "an upbeat dance-pop song", "an R&B slow jam",
               "a lo-fi hip hop track", "a trap rap song", "melodic rap over a pop beat", "an EDM festival anthem",
               "a tropical house song", "a future bass track", "a city pop song with funky bass", "a disco funk groove",
               "an acoustic guitar folk-pop song", "a mellow indie pop song", "a pop rock song with electric guitars",
               "a rock ballad", "a slow sentimental bolero", "Vietnamese folk music with traditional instruments",
               "a synth-pop song with 80s synthesizers", "a K-pop style dance track", "a house music track",
               "a boom bap hip hop beat", "a jazzy pop song", "a cinematic orchestral pop song", "a reggaeton beat",
               "a drum and bass track", "fast club dance music with a pounding kick", "a children's song",
               "a chill acoustic cafe song", "a country song", "a hard rock song", "an ambient instrumental"]
MOOD_VOCAB = ["sad and heartbroken", "nostalgic and wistful", "romantic and tender", "happy and bright",
              "energetic and danceable", "dark and moody", "dreamy and floating", "epic and triumphant",
              "calm and peaceful", "playful and cute", "angry and intense", "sensual and smooth",
              "hopeful and uplifting", "melancholic and lonely", "carefree and laid-back"]
INSTR_VOCAB = ["acoustic piano", "electric piano", "strummed acoustic guitar", "fingerpicked acoustic guitar",
               "clean electric guitar", "distorted electric guitar", "an electric guitar solo", "a string section",
               "a solo violin", "a cello", "a soft synth pad", "a bright synth lead", "a plucked synth arpeggio",
               "a deep 808 sub bass", "an electric bass guitar", "a slap bass", "a synth bass", "an acoustic drum kit",
               "an electronic drum machine", "fast trap hi-hats", "finger snaps and hand claps", "a brass section",
               "a saxophone", "a flute", "a bamboo flute", "a plucked zither like a guzheng or dan tranh",
               "a bending monochord like a dan bau", "a two-string fiddle like an erhu", "a harp", "a music box or bells",
               "an organ", "a choir pad", "vinyl crackle", "orchestral timpani and cymbals", "a harmonica", "a ukulele",
               "a banjo or mandolin", "a pedal steel guitar", "brushed drums", "a shaker or tambourine"]
VOCAL_VOCAB = ["a man singing with a soft breathy voice", "a man singing with a powerful belting voice",
               "a man singing with a warm low voice", "a woman singing with a soft breathy voice",
               "a woman singing with a powerful belting voice", "a woman singing with a sweet clear voice",
               "a high falsetto voice", "rapping", "melodic rap with autotune", "heavily autotuned singing",
               "whispered vocals", "layered vocal harmonies", "a choir singing", "a man and a woman singing a duet",
               "a child singing", "humming or wordless vocalizing", "a raspy gritty voice", "an operatic voice",
               "folk singing with heavy ornamentation and vibrato", "a person speaking, not singing",
               "a computer voice speaking"]
PROD_VOCAB = ["a polished modern studio pop production", "a lo-fi, warm, tape-saturated recording",
              "a live band recorded in a room", "an acoustic unplugged recording", "a spacious mix with big reverb",
              "a dry, intimate, close-mic recording", "a loud, heavily compressed club mix", "a retro 80s production",
              "a cheap karaoke backing track", "a cinematic orchestral production", "a minimal, sparse arrangement",
              "a dense wall of sound"]


class Ast:
    def __init__(self):
        import torch
        from transformers import ASTForAudioClassification, AutoFeatureExtractor
        torch.set_num_threads(os.cpu_count() or 8)
        self.torch = torch
        self.fe = AutoFeatureExtractor.from_pretrained(AST_ID)
        self.m = ASTForAudioClassification.from_pretrained(AST_ID).eval()
        self.labels = [self.m.config.id2label[i] for i in range(len(self.m.config.id2label))]
        self.idx = {l: i for i, l in enumerate(self.labels)}

    def probs(self, clips, batch=8):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(clips), batch):
                x = self.fe([c.astype(np.float32) for c in clips[i:i + batch]], sampling_rate=16000, return_tensors="pt")
                out.append(self.torch.sigmoid(self.m(**x).logits).numpy())
        return np.concatenate(out) if out else np.zeros((0, len(self.labels)))

    def pick(self, p, names, k=5, floor=0.03):
        ids = [self.idx[n] for n in names if n in self.idx]
        sc = sorted(((float(p[i]), self.labels[i]) for i in ids), reverse=True)
        return [{"label": l, "score": round(s, 3)} for s, l in sc[:k] if s >= floor]


class Clap:
    def __init__(self):
        import torch
        from transformers import ClapModel, ClapProcessor
        self.torch = torch
        self.p = ClapProcessor.from_pretrained(CLAP_ID)
        self.m = ClapModel.from_pretrained(CLAP_ID).eval()
        self.cache = {}

    @staticmethod
    def _t(x, attr):
        if hasattr(x, attr):
            return getattr(x, attr)
        if hasattr(x, "pooler_output"):
            return x.pooler_output
        return x

    def text(self, labels):
        key = tuple(labels)
        if key not in self.cache:
            with self.torch.no_grad():
                t = self.p(text=list(labels), return_tensors="pt", padding=True)
                e = self._t(self.m.get_text_features(**t), "text_embeds")
            self.cache[key] = e / e.norm(dim=-1, keepdim=True)
        return self.cache[key]

    def audio(self, clips48, batch=8):
        out = []
        with self.torch.no_grad():
            for i in range(0, len(clips48), batch):
                cl = [c.astype(np.float32) for c in clips48[i:i + batch]]
                try:
                    a = self.p(audio=cl, sampling_rate=48000, return_tensors="pt")
                except TypeError:
                    a = self.p(audios=cl, sampling_rate=48000, return_tensors="pt")
                e = self._t(self.m.get_audio_features(**a), "audio_embeds")
                out.append(e / e.norm(dim=-1, keepdim=True))
        return self.torch.cat(out) if out else None

    def rank(self, aemb, labels, k=5):
        """aemb: one or more clip embeddings (averaged). p = share across this list (softmax at CLAP's own
        temperature, so the top label can be merely the least bad); cos = raw similarity (about 0.3+ is a
        real match, under 0.15 is nothing)."""
        a = aemb.mean(0, keepdim=True)
        a = a / a.norm(dim=-1, keepdim=True)
        scale = float(self.m.logit_scale_a.exp().detach()) if hasattr(self.m, "logit_scale_a") else 100.0
        cos = (a @ self.text(labels).T)[0]
        pr = self.torch.softmax(cos * scale, dim=0).numpy()
        cos = cos.numpy()
        order = np.argsort(-cos)[:k]
        return [{"label": labels[i], "p": round(float(pr[i]), 3), "cos": round(float(cos[i]), 3)} for i in order]


def chunks(a, sr, t0, t1, win=10.0, floor_db=-45.0):
    """Clips of up to win seconds between t0 and t1, skipping near-silent ones."""
    out = []
    t = t0
    while t < t1 - 2.0:
        c = a[int(t * sr):int(min(t + win, t1) * sr)]
        if len(c) >= 2 * sr and db(rms(c)) > floor_db:
            out.append(c)
        t += win
    return out


def main():
    ap = argparse.ArgumentParser(usage=__doc__)
    ap.add_argument("workdir")
    ap.add_argument("--no-clap", action="store_true")
    ap.add_argument("--labels", default="", help="extra CLAP labels, separated by ;")
    a = ap.parse_args()
    WD = Path(a.workdir)
    M = load(WD / "measures.json")
    if M is None:
        raise SystemExit("run measure.py first")
    t0 = time.time()
    names = M["stems"]["names"]
    dur = M["duration_s"]
    extra = [x.strip() for x in a.labels.split(";") if x.strip()]

    def source(sr):
        mix = audio_array(WD / "audio.wav", sr)
        if not names:
            return mix, mix, None
        st = {n: audio_array(WD / "stems" / f"{n}.wav", sr) for n in names}
        n = min(len(mix), *(len(v) for v in st.values()))
        band = sum(st[k][:n] for k in names if k != "vocals")
        return mix[:n], band, st["vocals"][:n]

    L = {"models": [AST_ID] + ([] if a.no_clap else [CLAP_ID]), "stems": bool(names), "extra_labels": extra}
    secs = M["sections"]
    firsts = {}
    for s in secs:
        firsts.setdefault(s["guess"], s)

    log("AST ...")
    ast = Ast()
    mix, band, vox = source(16000)
    pm = ast.probs(chunks(mix, 16000, 0, dur)).mean(0)
    pb = ast.probs(chunks(band, 16000, 0, dur)).mean(0)
    L["ast"] = {"genre": ast.pick(pm, GENRES), "mood": ast.pick(pm, MOODS, k=4), "instruments": ast.pick(pb, INSTRUMENTS, k=8)}
    if vox is not None and db(rms(vox)) > -50:
        sung = [c for s in secs if (s.get("vocal_bars_pct") or 0) >= 40 for c in chunks(vox, 16000, s["t0"], s["t1"])]
        if sung:
            L["ast"]["voice"] = ast.pick(ast.probs(sung).mean(0), SINGING, k=5)
    del ast

    if not a.no_clap:
        log("CLAP ...")
        clap = Clap()
        mix, band, vox = source(48000)
        em = clap.audio(chunks(mix, 48000, 0, dur))
        eb = clap.audio(chunks(band, 48000, 0, dur))
        L["clap"] = {"genre": clap.rank(em, GENRE_VOCAB + extra, k=6), "mood": clap.rank(em, MOOD_VOCAB, k=4),
                     "production": clap.rank(em, PROD_VOCAB, k=3), "instruments": clap.rank(eb, INSTR_VOCAB + extra, k=8)}
        if vox is not None and db(rms(vox)) > -50:
            per = {}
            for g, s in firsts.items():
                if (s.get("vocal_bars_pct") or 0) < 40:
                    continue
                e = clap.audio(chunks(vox, 48000, s["t0"], s["t1"]))
                if e is not None:
                    per[s["name"]] = clap.rank(e, VOCAL_VOCAB, k=3)
            allv = [c for s in secs if (s.get("vocal_bars_pct") or 0) >= 40 for c in chunks(vox, 48000, s["t0"], s["t1"])]
            if allv:
                L["clap"]["voice"] = clap.rank(clap.audio(allv), VOCAL_VOCAB, k=5)
            L["clap"]["voice_by_section"] = per
        # what each kind of section adds: instruments and mood, first instance of each
        per = {}
        for g, s in firsts.items():
            cb = chunks(band, 48000, s["t0"], s["t1"])
            cm = chunks(mix, 48000, s["t0"], s["t1"])
            if cb and cm:
                per[s["name"]] = {"instruments": clap.rank(clap.audio(cb), INSTR_VOCAB + extra, k=4),
                                  "mood": clap.rank(clap.audio(cm), MOOD_VOCAB, k=2)}
        L["clap"]["by_section"] = per

    save(WD / "listen.json", L)
    M["listen"] = L
    save(WD / "measures.json", M)
    write_summary(WD, L)
    log(f"done in {time.time() - t0:.0f}s: {WD / 'listen.json'}")


def fmt(xs):
    return ", ".join(f"{x['label']} {x.get('score', x.get('cos'))}" for x in xs) or "nothing above the floor"


def write_summary(WD, L):
    S = ["## Listening (model judgements: read the scores)", "",
         "AST scores are 0-1 per AudioSet class. CLAP scores are cosine similarity to a plain-English label: "
         "compare within a line, not across lines. In testing a clear match scored 0.3 or more, labels within 0.03 of "
         "each other were a tie, and a top score under 0.2 meant none of the labels fit.", ""]
    A = L["ast"]
    S += [f"- Genre (AST): {fmt(A['genre'])}", f"- Mood (AST): {fmt(A['mood'])}",
          f"- Instruments (AST, song without the voice): {fmt(A['instruments'])}"]
    if A.get("voice"):
        S.append(f"- Voice (AST, vocal stem): {fmt(A['voice'])}")
    C = L.get("clap")
    if C:
        S += ["", f"- Genre (CLAP): {fmt(C['genre'])}", f"- Mood (CLAP): {fmt(C['mood'])}",
              f"- Production (CLAP): {fmt(C['production'])}", f"- Instruments (CLAP): {fmt(C['instruments'])}"]
        if C.get("voice"):
            S.append(f"- Voice (CLAP, vocal stem): {fmt(C['voice'])}")
        for name, v in (C.get("voice_by_section") or {}).items():
            S.append(f"  - {name}: {fmt(v)}")
        S += ["", "By section (first of each kind):", ""]
        for name, v in (C.get("by_section") or {}).items():
            S.append(f"- {name}: {fmt(v['instruments'])} | mood: {fmt(v['mood'])}")
    p = WD / "summary.md"
    txt = p.read_text(encoding="utf-8") if p.exists() else ""
    if "## Listening" in txt:
        head, _, rest = txt.partition("## Listening")
        tail = rest[rest.find("\n## "):] if "\n## " in rest else ""
        txt = head.rstrip() + "\n\n" + "\n".join(S) + "\n" + tail
    elif "## Warnings" in txt:
        head, _, tail = txt.partition("## Warnings")
        txt = head.rstrip() + "\n\n" + "\n".join(S) + "\n\n## Warnings" + tail
    else:
        txt = txt.rstrip() + "\n\n" + "\n".join(S) + "\n"
    p.write_text(txt, encoding="utf-8")


if __name__ == "__main__":
    main()
