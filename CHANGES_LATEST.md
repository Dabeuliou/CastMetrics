## [1.4.6] - 2026-12-05

### Fixed
- **Decimal damage/healing support across all 4 locales (`enUS`, `frFR`, `deDE`, `esES`)**: Enabled decimal captures (`%d+[%.,]?%d*`) in `chunkPatterns` and `comboRangePatterns`, plus a trailing-separator guard in `TooltipParser.ParseLine` so decimal patterns never cross sentence boundaries or bleed into the next sentence.
- **Target/ally count and percentage false matches**:
  - Tightened `deDE` damage patterns so AoE target caps (`"über 5/8 Ziele hinaus verringerten Schaden"`) are no longer added to spell totals.
  - Guarded `esES` `sanas?` against ally/target counters (*Flor esmeralda* now parses `1615` via `durante` instead of `3` allies).
  - Guarded `enUS` `additional` / `another` and `deDE` `weitere` against percentage modifiers (e.g. *Eye Beam*'s `"additional 8%"` Haste buff) and expanded heal `avoidNextWords` across `enUS`, `frFR`, `deDE`, and `esES`.

### Tests
- Refreshed the multi-class Wowhead 12.1.7 tooltip corpus (`268` tooltips across `enUS`, `frFR`, `deDE`, `esES`, including negative `expectNone` spells) and added `tests/validate_corpus.py` (`236/236` positive, `32/32` negative, `12/12` regression cases passing).
