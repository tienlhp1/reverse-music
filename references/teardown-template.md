# teardown.md template

Write it in the user's language. Keep prompt text and musical terms a producer would search for in
English. Tag every claim: (measured), (heard, with score), (read), (inferred). Quote at most one short
line of the source's lyrics in the whole document.

```markdown
# <Artist - Title>: how it's made

Source: <link> · <length> · measured <date>

## 1. In one paragraph

What kind of song this is and the five choices that make it sound like itself. No adjectives without a
number or a score behind them.

## 2. The facts

| | | |
|---|---|---|
| Tempo | 96 BPM, steady | (measured) |
| Metre and feel | 4/4, straight 8ths | (measured) |
| Key | C major; last chorus +2 semitones | (measured) |
| Length | 2:42, 63 bars | (measured) |
| Voice | female, G3-Eb4, median C4 | (measured) / (heard 0.72) |
| Loudness | -9.8 LUFS, range 6 LU | (measured) |
| Genre | ... | (inferred from ...) |
| Mood | ... | (inferred from ...) |

## 3. Structure

![Arrangement map](img/arrangement_map.png)

| Section | Bars | Starts | Level | Who plays | Chords | What it does |
|---|---|---|---|---|---|---|

Say where your section names differ from the script's guess and why. Then the shape in a line:
`I4 V8 P4 C8 V8 P4 C8 B8 C8 O4`, time to the first chorus, share of the song that is chorus.

## 4. Harmony

The loop of each section in Roman numerals and in the song's key, how often chords change, sevenths
or not, any borrowed chord, the key change if there is one and what it does. If the chord fit is low,
say the labels are approximate.

## 5. Rhythm and drums

The pattern of each section type (paste the 16th-grid lines from summary.md), the feel in words,
swing or triplets, what changes between verse and chorus, fills and stops.

## 6. Arrangement and instruments

Which stems are present and when each enters. What the listening models call the instruments in
"other", with scores, and how sure that is. What the chorus adds and what the bridge takes away.

## 7. Voice and melody

Register and range, where the voice sits in each section (how far the chorus lifts), how dense the
line is (syllables per bar), doubles and harmonies if the stem is wide, voice character from the
listening models with scores. The melody is described, never written out as notes.

## 8. Lyrics as a shape

What it's about in one sentence (your words). Lines per section, syllables per line, rhyme scheme,
end tones, the hook line's length and how many times it returns, English share. How sure Whisper was.

## 9. Mix

Loudness and dynamics, spectral balance in words (bass-heavy, bright, mid-forward), stereo width,
where the voice sits against the band. What can't be said (mono or low-bitrate source).

## 10. The formula

The style as rules someone could follow for a different song, each with its tag:
- Tempo and feel: ...
- Structure: ...
- Harmony: ...
- Arrangement arc: ...
- Voice: ...
- Lyric shape: ...
- Production: ...

## 11. Prompts

The faithful style prompt in a code block, and a link to prompts.md for the rest.

## 12. Open questions

What the measurements couldn't settle and what would settle it (the user's ear, a better source file,
a second song by the artist).
```
