# Writing the Suno / Udio prompts

`prompt_draft.md` gives you tags with their evidence and a structure skeleton. This file is how to turn
that into `prompts.md`. The rules about how the music models behave are working rules from user reports,
not published specs: neither company documents its limits or tags, and both change with each model
version. When a rule here and the Create page disagree, the page is right.

## The fields

**Suno, Custom mode**

| Field | What goes in | Limit (user-reported, recent models) |
|---|---|---|
| Style of Music | the sound, as comma-separated descriptors in English | about 1,000 characters (200 on older models) |
| Lyrics | the words, with section tags in square brackets | about 5,000 characters (3,000 on older models) |
| Exclude Styles | what must not appear | short list |
| Title | a new title | |
| Instrumental | on for no vocals (then the Lyrics field holds only section tags, or nothing) | |
| Sliders (where shown) | Weirdness, Style Influence | leave Weirdness at default; raise Style Influence when takes drift from the style |

Text past a limit is cut off without warning, so the end of an over-long style prompt never reaches
the model. `prompt.py --check` counts for you.

**Udio**

A prompt box (description or tags) and a Lyrics box (custom, auto-generated or instrumental). In
manual mode Udio uses your tags exactly as written instead of rewriting the prompt: write the Udio
version as a short tag list, most important first. Section tags go in the Lyrics box, same as Suno.

## The style prompt

Order matters: the first 200 characters carry the most weight, and on older models they are all
there is. Write it so that cutting it at 200 still leaves the right song.

1. **Genre**, one or two terms, the most specific true one first.
2. **Mood**, one or two words.
3. **Tempo and feel**: a word plus the number (`mid-tempo, 96 BPM`), then the groove if it's distinctive.
4. **Voice**: gender or register, then character (`soft breathy female vocals`, `warm male tenor`), then
   language (`sung in Vietnamese`).
5. **Lead instruments**, two to four, the ones that carry the song.
6. **Drums and bass** if they define it (`four-on-the-floor kick`, `808 sub bass`, `brushed drums`, `no drums`).
7. **Arrangement and dynamics**: what changes between sections (`sparse piano verses, full-band chorus with strings`).
8. **Harmony**: `minor key` or `major key`; the letter only if the user wants that key.
9. **Production**: `polished modern pop production`, `lo-fi tape warmth`, `wide reverb`, `intimate dry vocal`.

Working rules:

- Six to ten strong descriptors beat thirty. Contradictions (`intimate` and `stadium anthem`) average
  out into mush: pick one.
- Use the terms a producer would. `four-on-the-floor`, `half-time`, `fingerpicked acoustic guitar`,
  `string swells in the chorus` are understood; internal numbers like `-9 LUFS`, `side vs mid -8 dB` are not.
- BPM and key are hints the model often misses by a little. Give the BPM anyway; give the mode always.
- Never an artist, band, song or label name, and no "in the style of". Suno rejects them and so does
  this skill. Describe era, scene and sound instead (`2010s Vietnamese pop ballad`, `K-pop style dance track`).
- A descriptor needs evidence in the draft table. If only one listening model said it at a low score,
  leave it out or mark the version that includes it as a guess.

### From measurement to words

| Measurement | Words |
|---|---|
| Tempo under 66 / 66-84 / 84-108 / 108-128 / 128-150 / over 150 BPM | very slow / slow / mid-tempo / upbeat / fast / very fast, plus the number |
| Kick on every beat | four-on-the-floor, dance beat |
| Snare on 3 only | half-time groove |
| Triplet subdivision or 3-bar grouping | 6/8 ballad feel, shuffle, waltz time |
| 16th hats, hat rolls, sub-heavy bass | trap beat, trap hi-hats, 808 bass |
| No drum stem in a section | no drums / drums enter at the chorus |
| Chorus 3 dB or more over the verse | soft verses, big explosive chorus |
| Chorus within 1 dB of the verse | steady, even dynamics |
| Chorus adds stems | chorus adds strings / full band enters at the chorus |
| Drums drop out for a bar before the chorus | a beat of silence before the chorus drops |
| Key change up at the last chorus | final chorus modulates up (also tag it in the lyrics; it often doesn't happen) |
| Chorus melody 3+ semitones over the verse | chorus lifts into a higher register |
| Median pitch under 165 Hz / over 215 Hz | male / female vocals (check the listening scores; in between, say which you inferred) |
| Range over 14 semitones, high percentile near the top | wide vocal range, belted high notes |
| Vocal stem wide | layered harmonies, doubled vocals, big vocal reverb |
| Voice above the band / more than 5 dB under | vocal-forward mix / vocals blended into the mix |
| Sevenths over 25% of the time | jazzy chords, R&B chords, neo-soul harmony |
| One loop for the whole song | a single repeating four-chord loop |
| Loudness above -9 LUFS, crest under 9 dB | loud, punchy, compressed |
| Loudness under -14 LUFS, range over 8 LU | dynamic, natural, uncompressed |
| Side vs mid above -9 dB | wide stereo |
| Intro of one instrument | opens with solo piano / fingerpicked guitar intro |

### V-pop vocabulary

The models know Western genre names best. For Vietnamese styles, pair a Vietnamese-scene term with the
Western description of what it sounds like, and say the language.

| Style | Write |
|---|---|
| Nhạc trẻ ballad | Vietnamese pop ballad, emotional piano ballad, strings, sung in Vietnamese |
| V-pop dance | V-pop, upbeat dance-pop, synths, punchy drums, sung in Vietnamese |
| R&B / chill | Vietnamese R&B, smooth, electric piano, laid-back groove |
| Lo-fi Việt | Vietnamese lo-fi, mellow lo-fi hip hop beat, soft vocals, vinyl crackle |
| Indie / acoustic | Vietnamese indie pop, acoustic guitar, intimate, cafe acoustic |
| Rap Việt | Vietnamese rap, melodic rap, trap beat (or boom bap), sung in Vietnamese |
| Bolero | Vietnamese bolero, slow sentimental ballad, nylon guitar, saxophone, heavy vibrato |
| Vinahouse | Vinahouse, fast Vietnamese club dance music, pounding kick, 135-145 BPM |
| Dân gian đương đại | Vietnamese folk-pop fusion, traditional instruments with modern beat |

Traditional instruments, with a description the model can fall back on: `đàn tranh (Vietnamese
zither)`, `sáo trúc (bamboo flute)`, `đàn bầu (Vietnamese monochord)`, `đàn nhị (two-string fiddle)`,
`đàn nguyệt (moon lute)`, `trống (Vietnamese drums)`. Name one or two; a list of five produces none.

Accent, when it matters to the user: `Northern Vietnamese accent` or `Southern Vietnamese accent`.
It's a nudge, not a switch.

## The lyrics block

Section tags on their own lines, in square brackets, in English. One blank line between sections.

```
[Intro]
[Verse 1]
[Pre-Chorus]
[Chorus]
[Verse 2]
[Bridge]
[Instrumental]   (or [Guitar Solo], [Piano Interlude], [Drop])
[Outro]
[End]
```

- Keep the section order and the line counts from the skeleton. Section order and line count are what
  the model follows best; exact bar counts it doesn't.
- A short cue inside a tag steers the arrangement: `[Intro: solo piano]`, `[Chorus: full band, layered
  harmonies]`, `[Bridge: stripped back, half-time]`, `[Final Chorus: key change up]`. One cue per tag,
  only where the map shows a real change.
- Backing vocals and ad-libs go in parentheses on the line they answer: `(oh oh)`, `(em ơi)`.
- Repeat the chorus text in full each time it comes; "[Chorus] x2" is not understood reliably.
- `[End]` after the outro cuts down on songs that wander on.
- For an instrumental, give the tags alone with cues, no lines.

### Writing Vietnamese lyrics to the shape

The skeleton gives, per line: syllables, a rhyme letter and the tone class the line ends on.

- **Syllables per line drive the melody's rhythm.** Match the count within one. A written Vietnamese
  word is one syllable, so count words. A line with twice the syllables gets rapped or rushed.
- **Rhyme where the source rhymes**, on the last syllable: same letter, same vần (`tình` / `mình`),
  or a near rhyme (`lòng` / `mong`). Capital letters in the scheme are exact rhymes, lower-case near.
- **End tones.** B (bằng: không dấu, huyền) ends sit well on long held notes; T (trắc: sắc, hỏi, ngã,
  nặng) ends cut shorter. This is songwriting convention, not a rule the model enforces: follow the
  source's pattern for chorus line endings and relax it elsewhere.
- **Full diacritics, always.** Without them the model guesses the word. No abbreviations, no teencode;
  write numbers as words (`hai mươi`, not `20`).
- **English words** only if the source mixes them (the summary gives the share), and in about that share.
- Put the title in the chorus where the source's hook line sits (the summary says which line repeats
  and how many syllables it has).
- New words only. Not a translation, not a paraphrase line by line, not the same images in the same
  order. Same shape, different song.

`prompt.py --check` prints each section's line count, syllables, rhyme letters and end tones for what
you wrote, and fails on any run of four words shared with the source.

## prompts.md

````markdown
# Prompts: <style name, no artist>

Source measured: <title, link>. These prompts describe a style; they don't reproduce the song.

## A. Faithful

```style
<up to ~900 characters, strongest 200 first>
```

```exclude
<what the song doesn't have: e.g. rap, distorted guitar, EDM drop>
```

```lyrics
[Intro: ...]

[Verse 1]
...
```

Settings: Custom mode, <instrumental off>, title "<new title>". Generate 4 takes; keep the one that
<the two properties that matter most>.

## B. Short (older models, or when A drifts)

```style
<under 200 characters>
```

## C. Udio (manual mode)

```style
<8-12 tags, comma-separated>
```

## What each part is for

| Phrase in the prompt | Why it's there | Evidence |
|---|---|---|

## If it comes out wrong

| What you hear | Change |
|---|---|
````

The "If it comes out wrong" table is the three or four most likely misses for this style (too fast,
wrong voice, no lift in the chorus, wrong language accent) with the one change to try for each.

## What not to do

- Don't name the artist, the song, the label, or a person whose voice it is.
- Don't paste the source's lyrics, a translation of them, or its melody as notes.
- Don't tell the user to upload the source to Cover, Extend, Remix or an audio-reference feature. Those
  reuse the recording itself; they are for audio the user owns.
- Don't promise the prompt will reproduce a property. Say which properties the models usually follow
  (genre, mood, voice type, section order) and which they often miss (exact BPM, key, key changes).
