# style.json

The teardown as data, so a script, a lyric writer or another agent can read the settings instead of
re-deriving them. Units are in the key names. Every section is listed in `confidence` by its path, under
measured, heard (listen.py), read (lyrics) or inferred. Leave out what doesn't apply rather than writing
nulls. Times in seconds, lengths in bars, pitches as note names, levels in dB.

No lyrics of the source, no melody as notes, no artist or title in `prompts`.

```json
{
  "name": "vpop-piano-ballad-with-lift",
  "sources": [{"url": "...", "title": "...", "duration_s": 252.4}],

  "tempo": {"bpm": 72, "feel": "slow", "steady": true, "half_time_reading_bpm": 36, "double_time_reading_bpm": 144},
  "metre": {"beats_per_bar": 4, "subdivision": "straight", "swing_pct": 50},
  "key": {"name": "A minor", "mode": "minor", "confidence_margin": 0.12,
          "changes": [{"at_section": "chorus 3", "semitones": 2}]},

  "structure": {
    "order": "I V P C V P C B C O",
    "bars_total": 76,
    "first_chorus_at_s": 58.2,
    "sections": [
      {"name": "intro", "bars": 4, "level_vs_song_db": -6.1, "playing": ["piano"], "loop_roman": ["i", "VI"]},
      {"name": "verse", "bars": 8, "level_vs_song_db": -3.0, "playing": ["piano", "vocals"],
       "loop_roman": ["i", "VI", "III", "VII"], "lines": 4, "syllables_per_line": [7, 7, 7, 6], "rhyme": "AABB"},
      {"name": "chorus", "bars": 8, "level_vs_song_db": 3.4, "playing": ["drums", "bass", "piano", "other", "vocals"],
       "loop_roman": ["VI", "VII", "i", "i"], "lines": 4, "syllables_per_line": [8, 8, 8, 5], "rhyme": "ABAB"}
    ]
  },

  "harmony": {"changes_per_bar": 1.0, "sevenths_pct": 8, "one_loop_throughout": false},

  "drums": {
    "verse": {"kick": "x.......x.......", "snare": "....x.......x...", "hat": "x.x.x.x.x.x.x.x.", "feel": ["backbeat on 2 and 4"]},
    "chorus": {"kick": "x...x...x...x...", "snare": "....x.......x...", "hat": "xxxxxxxxxxxxxxxx", "feel": ["four-on-the-floor kick"]},
    "enters_at_bar": 13, "stops": [{"bars": 1, "where": "right before chorus 1"}]
  },

  "arrangement": {
    "instruments": [{"name": "acoustic piano", "source": "piano stem + AST Piano 0.41"},
                    {"name": "string section", "source": "CLAP 0.31, chorus only"}],
    "chorus_adds": ["drums", "bass", "strings"],
    "chorus_vs_verse_db": 6.4
  },

  "voice": {"register": "female", "low": "A3", "median": "E4", "high": "D5", "range_semitones": 17,
            "chorus_lift_semitones": 5, "character": ["soft, breathy in the verse", "belted in the chorus"],
            "language": "vi", "english_words_pct": 3, "syllables_per_bar": {"verse": 7, "chorus": 5}},

  "lyrics_shape": {"about": "one sentence in your own words", "lines_total": 32, "syllables_per_line_median": 7,
                   "hook": {"syllables": 5, "times": 6, "in": "chorus, last line"}, "end_tones_chorus": "BBTB"},

  "mix": {"lufs": -9.8, "loudness_range_lu": 6.1, "crest_db": 10.2, "voice_vs_band_db": 1.5, "side_vs_mid_db": -7.9,
          "balance": "warm, mid-forward"},

  "genre": ["Vietnamese pop ballad", "piano ballad"],
  "mood": ["melancholic", "longing"],

  "prompts": {
    "style_full": "...",
    "style_short": "...",
    "exclude": "...",
    "udio_tags": "..."
  },

  "confidence": {
    "measured": ["tempo", "metre", "key", "structure", "harmony", "drums", "voice.low", "voice.high", "mix"],
    "heard": ["arrangement.instruments", "voice.character"],
    "read": ["lyrics_shape"],
    "inferred": ["genre", "mood", "voice.register"]
  }
}
```
