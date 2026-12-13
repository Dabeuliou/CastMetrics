## [1.4.7] - 2026-12-13

### Fixed
- **Duplicate CastMetrics block in tooltips while on cooldown (Retail 12.1.7)**: Replaced `FontString:GetText()`-only deduplication in `TooltipStats.lua` (which could fail when a secret cooldown countdown line tainted `GameTooltip` text) with a pure-Lua weak-table render tracker (`renderedTooltips`) reset on `ClearLines`, `SetOwner`, `OnHide`, and `OnTooltipCleared`, with self-healing `NumLines()` verification.
- **Situational dispel-backlash damage excluded**: Added passive/backlash dispel phrases to `ignoreLineWords` across `enUS`, `frFR`, `deDE`, and `esES` so conditional dispel explosions (such as *Flame Shock* / *Horion de flamme*, *Unstable Affliction*, *Vampiric Touch*) are no longer added to normal spell totals, while preserving active heal+dispel spells (such as *Revival* / *Regain*).
