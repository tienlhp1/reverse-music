# reverse-music

**English** | [Tiếng Việt](README.vi.md)

A skill for Claude Code: give it a song (a link or a file) and it takes the song apart to see how it
was made, then writes **Suno / Udio** prompts that produce new songs in the same style. Built for
**V-pop** first: it counts syllables and tracks rhyme and level/oblique tones (bằng/trắc) in
Vietnamese lyrics.

```
reverse-music https://www.youtube.com/watch?v=<id>
```

Scripts measure what numbers can settle, two open audio models name what numbers cannot, and Claude
reads the results and writes the prompts. **Free: everything runs on your own machine, with no
account and no API key.**

Modelled on the approach of [reverse-video](https://github.com/kelano86/reverse-video) (MIT).

## See an example

[**A test song with a known answer**](examples/known-answer-song/teardown.md): a synthesized song
whose tempo, key, chords, structure, drum pattern and key change are known in advance. The skill
measures all of them correctly, and here is the
[set of Suno / Udio prompts](examples/known-answer-song/prompts.md) written from those measurements.
(The example output is in Vietnamese.)

![Arrangement map: sections, chord loops, which instruments play where, loudness, and where the voice sits](examples/known-answer-song/img/arrangement_map.png)

## What you get

```
teardowns/<artist-song-title>/
  teardown.md   the analysis: every claim is labelled measured / heard / read / inferred
  prompts.md    prompts to paste straight into Suno / Udio: Style field, Lyrics field with [Verse] [Chorus] tags, Exclude field
  style.json    the same content as data
  img/          the arrangement map
  work/         audio, stems, transcribed lyrics, raw measurements (kept apart: these are someone else's recording and words)
```

| What is measured | How |
|---|---|
| Tempo, beats, bar lines, metre, whether the tempo drifts | librosa, cross-checked against the snare |
| Key, second candidate key, key changes | chroma on the pitched stems |
| Chord per bar, Roman numerals, the chord loop of each section | chord template matching + Viterbi |
| Song structure in bars, which sections repeat, a guess at section names | self-similarity matrix + repeated lyrics |
| Kick / snare / hat patterns on a sixteenth-note grid, swing, triplets | three frequency bands of the drum stem |
| Which instruments play in which section, when they enter, where the drums drop out | Demucs (vocals, drums, bass, guitar, piano, other) |
| Vocal range, where the voice sits in each section, how far the chorus climbs | pYIN on the vocal stem |
| Lyrics: line count, syllables per line, rhyme scheme, line-ending tones, how often the hook repeats, share of English | Whisper (faster-whisper) + Vietnamese syllable analysis |
| Loudness, dynamic range, frequency balance, stereo width, voice against the band | ffmpeg EBU R128 + spectrum |
| Genre, mood, instrument names, voice type, production style | AST (527 AudioSet classes) + CLAP (free-form English labels) |

Give it 3 to 5 songs by one artist and it separates the **style** (what stays the same) from **each
song** (what changes). Give it the Suno track you just generated and it compares that with the
original to show which attributes landed.

## Install

Requires [Claude Code](https://claude.com/claude-code). About 10 minutes; the first run downloads
roughly 3 GB of models.

**1. Install the programs it uses** (skip any you already have).

Mac (requires [Homebrew](https://brew.sh)):
```bash
brew install git uv ffmpeg node
```

Windows (PowerShell, one line at a time):
```powershell
winget install Git.Git
winget install astral-sh.uv
winget install Gyan.FFmpeg
winget install OpenJS.NodeJS.LTS
```

Close the terminal and open it again.

**2. Put the skill in Claude Code's skills folder.** Copy this `reverse-music` folder to
`~/.claude/skills/reverse-music` (Windows: `%USERPROFILE%\.claude\skills\reverse-music`), then open
a terminal in that folder.

**3. Install the Python packages** (uv downloads the right Python version itself):
```bash
uv venv --python 3.12 .venv
```
```bash
uv pip install -r scripts/requirements.txt --torch-backend cpu
```

**4. Check.** Mac / Linux:
```bash
.venv/bin/python -I scripts/doctor.py
```
Windows:
```powershell
.venv\Scripts\python.exe -I scripts\doctor.py
```
It lists anything still missing along with the command to fix it. Add `--fetch-models` to download
the models right away.

## Usage

Open Claude Code in the folder where you want the results saved, then say:

- `reverse-music <link>`: one song.
- `reverse-music <link> <link> <link>`: an artist's style across several songs.
- "Write a Suno prompt in the style of this song: <link>, the theme is ...".
- "Does this Suno track sound like the original yet: <mp3 file>".

A 3 to 4 minute song takes about 5 minutes on a recent desktop (tested on 4 CPU cores: a 2:42 song
took 2.5 minutes to measure and another 1.5 minutes to listen to), longer on the first run because of
the model downloads. Local files always work: `reverse-music ~/Downloads/song.mp3`.

## Limitations

- Section boundaries and names are a first guess; Claude checks them against the lyrics. Dense
  arrangements, free-time intros and live recordings can easily be off by a bar or two.
- Tempo can come out doubled or halved on songs without a clear snare.
- Chords go only as far as triads and simple sevenths; jazz harmony comes out as the nearest chord.
- Đàn tranh, bamboo flute, synths and string sections all land in the "other" stem; naming them is
  the listening models' job, and they are sometimes wrong.
- Whisper still gets words wrong in sung Vietnamese. Line and syllable counts are more reliable than
  individual words.
- The listening models are poor at guessing mood (the cheerful test song was scored "sad"). The skill
  leans more on key, tempo and lyrics.
- Suno / Udio follow a prompt only loosely: BPM and key are hints, and requested key changes often
  slip. The character limits are numbers reported by users, not officially published ones.
- So far tested only on one synthesized song with a known answer and one English country-pop song.
  **Not yet tested on a real V-pop recording.**

## Responsible use

Learn the style, then make your own song: tempo, chord loops, structure, arrangement and rhyme
patterns can be learned; melody, lyrics, song titles, artists' names and voices, and samples cannot.
Prompts do not name artists, the lyrics are written entirely new (`prompt.py --check` reports any run
of 4 consecutive words that matches the original lyrics), and do not upload the original recording to
Cover / Extend features unless you hold the rights to it.

## License and sources

This repo is under the MIT license. It downloads and runs the open tools and models below; none of
them is bundled:

| Tool / model | License |
|---|---|
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Unlicense |
| [FFmpeg](https://ffmpeg.org) | LGPL / GPL |
| [librosa](https://librosa.org) | ISC |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) and the Whisper medium weights | MIT |
| [Demucs](https://github.com/adefossez/demucs) (code) | MIT |
| Demucs htdemucs_6s weights | unclear, according to the author (trained partly on research-only data); used here only for measurement, on your machine |
| [AST, MIT/ast-finetuned-audioset-10-10-0.4593](https://huggingface.co/MIT/ast-finetuned-audioset-10-10-0.4593) | BSD 3-Clause |
| [CLAP, laion/larger_clap_general](https://huggingface.co/laion/larger_clap_general) | Apache 2.0 |
| PyTorch, Transformers, NumPy, SciPy, Matplotlib, SoundFile | BSD / Apache 2.0 / PSF |
