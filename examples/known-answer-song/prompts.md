# Prompts: bright mid-tempo Vietnamese synth-pop with a key-change finale

Source measured: the synthesised test song from `tests/make_known_song.py`. These prompts describe a
style; they don't reproduce the song.

## A. Faithful

```style
Vietnamese pop, bright and hopeful, mid-tempo 96 BPM, clear sweet female vocals sung in Vietnamese, electric piano chords, round synth bass, major key, light verses with a simple backbeat and 8th-note hi-hats, big chorus with four-on-the-floor kick, 16th-note hi-hats and a warm synth pad, one bar of drum silence before each chorus, half-time bridge with a single kick and snare, final chorus modulates up a whole step, soft electric piano intro and outro without drums, clean simple production, four-chord loops
```

```exclude
rap, distorted guitar, acoustic guitar, orchestral strings, trap hi-hats
```

```lyrics
[Intro: soft electric piano, no drums]

[Verse 1]
Sài Gòn sáng nay trời xanh lạ
Ly cà phê bên hiên nhà
Tiếng xe qua con phố nhỏ
Lòng nhẹ như cơn gió

[Pre-Chorus]
Một ngày mới đang gọi tên
Mình cùng bước lên

[Chorus: full beat, synth pad]
Này phố ơi cứ rộn ràng
Nắng vàng rơi trên vai áo
Giọt cà phê thơm như lời chào
Ngày vui bắt đầu nào

[Verse 2]
Quán quen nơi góc đường xưa
Chuyện trò rôm rả sớm trưa
Bao nhiêu lo toan gác lại
Chỉ còn niềm vui mãi

[Pre-Chorus]
Một ngày mới đang gọi tên
Mình cùng bước lên

[Chorus: full beat, synth pad]
Này phố ơi cứ rộn ràng
Nắng vàng rơi trên vai áo
Giọt cà phê thơm như lời chào
Ngày vui bắt đầu nào

[Bridge: half-time, stripped back]
Dù mai có đi xa nơi này
Vẫn nhớ hương cà phê sáng nay

[Final Chorus: key change up]
Này phố ơi cứ rộn ràng
Nắng vàng rơi trên vai áo
Giọt cà phê thơm như lời chào
Ngày vui bắt đầu nào

[Outro: soft electric piano, no drums]

[End]
```

Settings: Custom mode, instrumental off, title "Cà Phê Sáng". Generate 4 takes; keep the one where
the chorus is clearly bigger than the verse and the voice is female and clear.

## B. Short (older models, or when A drifts)

```style
Vietnamese pop, bright, hopeful, mid-tempo 96 BPM, sweet female vocals in Vietnamese, electric piano, synth bass, light verses, big four-on-the-floor chorus, key change up at the end, major key
```

## C. Udio (manual mode)

```style
vietnamese pop, synth-pop, bright, hopeful, mid-tempo, female vocalist, electric piano, synth bass, four-on-the-floor chorus, key change, major key, clean production
```

## What each part is for

| Phrase in the prompt | Why it's there | Evidence |
|---|---|---|
| mid-tempo 96 BPM | the tempo | beat grid 95.7 BPM, steady (measured) |
| major key | the mode | C major, score 0.83 (measured) |
| clear sweet female vocals | register and character | median C4 (measured); CLAP "a woman singing with a sweet clear voice" 0.18 in the verse (heard, weak) |
| electric piano chords, synth bass | the instruments | AST Electric piano 0.26, Synthesizer 0.12; bass stem present (heard / measured) |
| light verses ... 8th-note hi-hats | verse drum pattern | kick on 1 and 3, snare on 2 and 4, hats on 8ths (measured) |
| big chorus with four-on-the-floor kick, 16th-note hi-hats | chorus drum pattern and lift | kick on every beat, 16th hats, chorus +4.5 dB over the verse (measured) |
| one bar of drum silence before each chorus | the stop | drums out at bars 16 and 36 (measured) |
| half-time bridge | bridge pattern | one kick, snare on 3 (measured) |
| final chorus modulates up a whole step | the key change | chorus 3 matches chorus 1 moved +2 semitones, 0.98 (measured) |
| four-chord loops | harmony | I-V-vi-IV verse, IV-V-I-vi chorus, one chord per bar (measured) |

## If it comes out wrong

| What you hear | Change |
|---|---|
| Chorus no bigger than the verse | move "light verses ... big chorus" to the front of the style prompt |
| No key change | keep `[Final Chorus: key change up]`, add "modulation" to the style; expect it to miss on some takes |
| Male voice or a duet | put "female vocals" first in the style; add "male vocals, duet" to exclude |
| Words slurred or mispronounced | check every word has its diacritics; shorten lines that run over 7 syllables |
