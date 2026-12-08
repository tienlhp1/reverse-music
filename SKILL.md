---
name: reverse-music
description: Reverse-engineer how a song is made from a YouTube / SoundCloud / TikTok link or an audio file, then write Suno and Udio prompts that produce new songs in the same style. Built for V-pop (Vietnamese lyrics, syllable counts, rhyme and tone analysis) and works on any pop song. Measures what numbers can settle - tempo, metre, key, key changes, the chord loop of every section, song structure in bars, drum patterns, which instruments play where, vocal range, lyric shape (lines, syllables per line, rhyme scheme, repeated hooks), loudness and mix balance - names genre, mood, instruments and voice type with free local audio models, and turns it all into a teardown, a machine-readable style spec and ready-to-paste prompts (style field, lyrics with section tags, exclude list). Everything runs locally for free, no accounts or API keys. Use for `reverse-music [url or file ...]`, "phân tích bài hát này", "viết prompt Suno giống bài này", "làm nhạc giống style này", "reverse this song", "what makes this song sound like this", "Suno prompt for this style", or any request to study, match or prompt a song's style. Works on one song, or several by one artist to separate the artist's style from one song's content.
---

# Reverse Music

Take a song apart until every choice in it is named, measured where it can be, and written down as
words a music model can act on. The teardown answers three questions: **what is it made of, what
makes it sound like this, and what do you type into Suno or Udio to get a new song like it.**

Numbers first, models second, your judgement last. A script measures everything a number can settle;
two audio models put words on timbre; you read the map and the lyrics for what neither can decide
(which section is the chorus, what the song is about, what the hook does), then write the prompts.

You cannot hear. Every claim about sound comes from a measurement or a model score, and says which.

Everything here is free and local: yt-dlp downloads, ffmpeg measures loudness, Demucs splits the
stems, librosa finds beats, chords and pitch, Whisper transcribes, AST and CLAP listen.

## What you get

```
teardowns/<slug>/        in the user's current project folder, unless they name another place
  teardown.md      what the song is made of (template: references/teardown-template.md)
  prompts.md       the Suno / Udio prompts, ready to paste (references/prompt-guide.md)
  style.json       the same, as data (references/style-spec.md)
  img/             the arrangement map
  work/            audio, stems, lyrics.txt, cache, measures.json, summary.md
```

`<slug>` is `<artist>-<short-title>` for one song, `<artist>-style` for several. `work/` holds someone
else's recording and words: keep it out of anything published (add `teardowns/*/work/` to `.gitignore`
in a git repo). The teardown quotes at most one short line of lyrics; the prompts quote none.

Write the teardown in the user's language (Vietnamese when they write Vietnamese). Write style
prompts in English: the music models were trained on English tags. Write lyrics in the song's language
with full diacritics.

## Setup (once per machine)

`SKILL_DIR` is the folder this file is in. `S` = `SKILL_DIR/scripts`. `PY` = the skill's venv python,
always run with `-I`: `SKILL_DIR/.venv/Scripts/python.exe` on Windows, `SKILL_DIR/.venv/bin/python`
on Mac and Linux.

```bash
$PY -I $S/doctor.py          # lists anything missing with the command that fixes it
```

If `.venv` doesn't exist yet, set it up from `SKILL_DIR` (needs [uv](https://docs.astral.sh/uv/)):

```bash
uv venv --python 3.12 .venv
uv pip install -r scripts/requirements.txt --torch-backend cpu
```

Also needed on the PATH: **ffmpeg** (with ffprobe), and **Node** or **Deno** for YouTube downloads.
Models download on first use and are cached (about 3 GB: Whisper medium, Demucs, AST, CLAP). Tell the
user the first run is slow because of that.

## Steps

### 1. Scope

- One link → a teardown and prompts for that song's style.
- "This artist's style" → 3 to 5 songs. One song can't separate the artist from the song; say so if
  that's all there is.
- A generated take to compare with the reference → step 9.
- Ask nothing you can default. Ask only when the answer changes the work: instrumental or with lyrics,
  and what the new song should be about (you need a topic to write lyrics; if they gave none, write the
  skeleton with placeholder lines and offer to fill it).

### 2. Fetch

```bash
$PY -I $S/fetch.py "<url or file>" teardowns/<slug>/work               # one song
$PY -I $S/fetch.py "<url>" teardowns/<slug>/work/<song-id>             # several
```

Links go through yt-dlp; only the audio is kept. If a site refuses without a signed-in session,
fetch.py says so: ask the user before adding `--cookies-from-browser <browser>`, or ask them for the
file. Prefer the official audio or the artist's own upload over a lyric video with an intro sting, a
live take or a sped-up reupload: those change tempo, key and structure.

### 3. Measure

```bash
$PY -I $S/measure.py <workdir>          # --lang vi|en|auto (default vi), --model small, --stems 4|off, --no-lyrics
```

About as long as the song on a recent desktop CPU, most of it Demucs and Whisper; `--model small`
makes Whisper faster and worse. Every step is cached: a re-run takes seconds, `--redo step,step`
forces steps again. It writes `summary.md` (read this), `measures.json` (everything), `lyrics.txt`
(the words, with times and section headers) and `img/arrangement_map.png`.

### 4. Listen

```bash
$PY -I $S/listen.py <workdir>           # --labels "a label; another" adds your own guesses to score
```

AST (AudioSet's classes) and CLAP (plain-English labels) score genre, mood, instruments, voice type
and production, and add a Listening section to `summary.md`. If the first pass suggests a sub-genre
or instrument the lists lack, run it again with `--labels` and see whether it wins.

### 5. Read the numbers, then the map, then the words

Read `summary.md` whole, warnings first. Look at `img/arrangement_map.png`: sections, who plays
where, loudness and where the voice sits, on one bar axis. Then read `lyrics.txt`.

Now settle what the scripts only guessed:

- **Section names.** The script guesses from repetition, loudness and where the voice is. Check each
  against the lyrics: a chorus repeats its words and usually carries the title; a verse changes its
  words over the same music; a pre-chorus is short, always leads into the chorus and repeats; a bridge
  comes once, late. If a guess is wrong, say so in the teardown and use your names from there on.
  `--redo structure --section-link 0.2` (stricter) or `0.4` (looser) changes how readily two sections
  share a letter.
- **Tempo reading.** A ballad at 68 BPM and a half-time beat at 136 are the same grid. The summary
  gives both; choose the one a listener would tap, from the drum pattern and how many syllables fit a bar.
- **Key.** If the warning says the runner-up is the relative key, decide by the chord the chorus and
  the song end on, and by mood. For a prompt, major or minor matters more than the letter.
- **Genre and mood.** The models propose; they are often wrong on mood and vague on genre. Agree a
  call from several signals: tempo, mode, drum pattern, instruments, what the lyrics are about, and
  what both models scored. Tag it (inferred) and give the evidence.

### 6. Read the lyrics as a shape

From `lyrics.txt` and the Lyrics section, describe the writing without copying it: what it's about in
one sentence, who speaks to whom, how concrete or abstract, the title and where it lands, how many
lines per section, syllables per line, the rhyme scheme, which tones lines end on, English mixed in,
ad-libs. Whisper mishears sung words, Vietnamese especially: trust counts and shapes over single
words, and fix obvious mishearings only in your own notes.

### 7. Several songs

```bash
$PY -I $S/compare.py work/<id1> work/<id2> work/<id3> --out work/compare.md
```

STEADY rows are the style. VARIES rows belong to one song: don't write them into the style prompt as
rules. Read every song's map and lyrics before calling something part of the style.

### 8. Write

1. `$PY -I $S/prompt.py <workdir>` writes `prompt_draft.md`: every tag the measurements support with
   its source, and the structure skeleton (sections, bars, lines, syllables, rhyme letters).
2. Read `references/prompt-guide.md` and write `prompts.md` from the draft: pick and word the tags,
   order them, write the lyrics (or the skeleton) with section tags, and the exclude list. Give a
   faithful version, a short one, and a Udio version.
3. `$PY -I $S/prompt.py --check teardowns/<slug>/prompts.md <workdir>` and fix what it flags: text
   over the field limit, the artist or title named, any run of words shared with the source lyrics,
   line shapes that drifted from the template.
4. `teardown.md` from `references/teardown-template.md`, `style.json` from `references/style-spec.md`.
   Copy `arrangement_map.png` into `<slug>/img/`.

Tag every claim: **(measured)** from `measures.json`, **(heard)** from the listening models with the
score, **(read)** from the lyrics, or **(inferred)**. A claim with no tag isn't finished.

### 9. Close the loop (when the user has a generated take)

Run the generated song through the same steps into `work/take-1`, then:

```bash
$PY -I $S/compare.py <reference workdir> work/take-1
```

Say which properties landed (tempo, mode, structure, chorus lift, instruments, voice register) and
which didn't, and change only the words responsible. One change at a time, or nobody learns anything.

### 10. Check and deliver

Before calling it done:
- Every number in the teardown matches `measures.json`; every "heard" carries its score.
- `prompt.py --check` passes on `prompts.md`.
- No artist, band, song title or label named in any prompt. No line of the source's lyrics anywhere
  in the prompts. The melody is described (range, contour, rhythm), never transcribed.
- Open questions are listed, not papered over.

Then in chat: the style in one paragraph, the five things that define it, the faithful style prompt
in a code block, and the paths. Offer (don't do unasked): writing full lyrics on a topic they choose,
or checking a generated take against the reference.

## Rules

- **Measure before you describe.** If a number exists, use it. When a model's label disagrees with a
  number (CLAP says "sad", the song is major at 128 BPM with four-on-the-floor), say so and side with
  the evidence you can explain.
- **Recreate the style, never the song.** Tempo, key mode, chord loops, structure, instrumentation,
  vocal register, rhyme and syllable patterns are fair to learn. The melody, the lyrics, the title,
  the artist's name and voice, samples and signature riffs are not. Never suggest uploading the
  source to a cover, extend or audio-reference feature unless the user says they own the rights.
- **No artist names in prompts**, including "in the style of". Describe the sound.
- **The user's brief wins for the user's song.** If their topic or brand rules clash with the style
  (a happy brand song from a heartbreak ballad), list the clashes and let them choose.
- **No invented proof.** "Why it works" claims cite the data or are marked as inference. You haven't
  heard the song; don't write as if you had.
- **Free means free.** Never sign in anywhere, read browser cookies or use a paid service unless the
  user asks.

## Known limits (from testing, Dec 2026)

Tested on a synthesised song with known answers (`tests/make_known_song.py`: 96 BPM, C major, ten
sections, three drum patterns, a +2 key change, Vietnamese text-to-speech for the voice) and one
real country-pop recording. On the known song every tempo, metre, key, bar line, chord, section
boundary, section name, drum pattern and the key change came back right. Real songs are harder:

- **Section boundaries and names are a first guess.** On the real song they came out right only once
  repeated lyrics were used to link sections. Dense productions, long fills and rubato intros shift
  boundaries by a bar or two. Always check against the lyrics.
- **Tempo octave.** The tracker can lock to double or half time. The snare check corrects the common
  case; a song without a clear backbeat gets no check.
- **Syncopated kicks can pull the tempo to a 4:3 reading.** On the real test song the run with stems
  read 89 BPM and the run with `--stems off` read 117; the sung line lengths fit 89, and nobody has
  checked it by ear. Without stems, treat the tempo as a lead.
- **Free time.** Rubato intros, live takes and tempo changes break the bar grid for that stretch
  (`Tempo drifts` warning): bar counts there mean little.
- **Metre** is 4/4 unless bars clearly group in threes. A 6/8 ballad usually shows as 4/4 with a
  "triplet" subdivision, or as 3/4 at twice the bars.
- **Chords** are triads and simple sevenths, one or two per bar, from the stems without voice and
  drums. Extended jazz chords, slash chords and fast passing chords come out as the nearest triad.
  Relative major/minor is the usual key mistake.
- **Stems.** Demucs' guitar and piano stems are its weakest; synths, strings, pads and traditional
  instruments (đàn tranh, sáo trúc) land in "other". Which instruments are in "other" is a listening
  model's call, not a measurement.
- **Drums.** Patterns come from three frequency bands. Claps, rimshots and snares share a band; toms
  and 808 slides can read as kicks; a hat under a snare may be the snare's own sizzle.
- **Vocal range** is the 5th to 95th percentile of pitch in the vocal stem, which includes backing
  vocals and harmonies. Register ("likely male / female") is a guess from median pitch.
- **Lyrics.** Whisper on sung Vietnamese mishears words, drops or doubles ad-libs, and can invent an
  outro line (measure.py drops the known ones and lists them in the warnings). Syllable counts are
  right when the line is right. Rhyme letters use the written rhyme (vần), so a mishearing breaks them.
- **Listening models.** AudioSet has no V-pop, bolero or đàn tranh class, and CLAP scores a "Vietnamese
  pop ballad" label almost as high on an English country song as on a Vietnamese one: it hears "pop
  ballad", not the language. Its mood labels were wrong on the test song (top call "sad" for a cheerful
  song AST called "happy"). Treat single labels as leads and agreement across signals as findings.
- **Suno and Udio follow prompts loosely.** BPM and key are hints. Structure tags usually work; exact
  bar counts don't. A key change on request is unreliable. Field limits are user-reported (about 1,000
  characters of style and 5,000 of lyrics on recent Suno models, 200 and 3,000 on older ones): check
  the counter on the Create page.
- Reading the map needs a model that can see images; everything in it is also in `summary.md`.
