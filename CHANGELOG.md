# Changelog

All notable changes to **CastMetrics** are documented in this file.

## [1.5.0] - 2026-12-18

### Added
- **Configurable tooltip modifier key (`tooltipModifier`)**: Choose whether CastMetrics tooltip stats are always shown (`ALWAYS`, default) or only displayed while holding a modifier key or combination (`SHIFT`, `CTRL`, `ALT`, `SHIFT-CTRL`, `SHIFT-ALT`, `CTRL-ALT`, `SHIFT-CTRL-ALT`), with instant live show/hide on `MODIFIER_STATE_CHANGED` without moving the mouse.
- Added the **Tooltip display key** dropdown under *Show detailed stats in tooltip* in the options panel (localized in `enUS`, `frFR`, `deDE`, and `esES`), slash command support (`/cm tooltip <modifier>`), and `tooltipModifier` output in `/cm debug`.

---

## [1.4.8] - 2026-12-14

### Fixed
- **Buttons stuck at `0` after changing specialization**: Rejected transient `0`-damage/heal parses in `TooltipParser.lua` (`MakeResult` and `ParseLine`), cleared stale `lastKnownMaxPower` entries on spec switch in `ManaCalc.CacheMaxPowers`, tracked `spellID` changes within the same action slot in `ButtonOverlay.UpdateButton`, and added specialization, talent, level-up, and stat recalculation listeners (`PLAYER_SPECIALIZATION_CHANGED`, `ACTIVE_PLAYER_SPECIALIZATION_CHANGED`, `PLAYER_TALENT_UPDATE`, `TRAIT_CONFIG_UPDATED`, `PLAYER_LEVEL_UP`, `UNIT_STATS`, `UNIT_DAMAGE`, `UNIT_ATTACK_POWER`, `SPELL_POWER_CHANGED`, `COMBAT_RATING_UPDATE`) with `pcall` registration and a `0.6s` follow-up refresh in `Core.lua`.
- **Secondary buff paragraphs no longer summed into primary spell damage (e.g. *Crash Lightning* / *Impact foudroyant*)**: Updated `TooltipParser.ParseLines` to split tooltip text blocks on blank-line paragraph boundaries (`\n\n`) and stop after the first damage/healing paragraph, while preserving single-newline (`\n`) direct + DoT merging within the same paragraph.

---

## [1.4.7] - 2026-12-13

### Fixed
- **Duplicate CastMetrics block in tooltips while on cooldown (Retail 12.1.7)**: Replaced `FontString:GetText()`-only deduplication in `TooltipStats.lua` (which could fail when a secret cooldown countdown line tainted `GameTooltip` text) with a pure-Lua weak-table render tracker (`renderedTooltips`) reset on `ClearLines`, `SetOwner`, `OnHide`, and `OnTooltipCleared`, with self-healing `NumLines()` verification.
- **Situational dispel-backlash damage excluded**: Added passive/backlash dispel phrases to `ignoreLineWords` across `enUS`, `frFR`, `deDE`, and `esES` so conditional dispel explosions (such as *Flame Shock* / *Horion de flamme*, *Unstable Affliction*, *Vampiric Touch*) are no longer added to normal spell totals, while preserving active heal+dispel spells (such as *Revival* / *Regain*).

---

## [1.4.6] - 2026-12-05

### Fixed
- **Decimal damage/healing support across all 4 locales (`enUS`, `frFR`, `deDE`, `esES`)**: Enabled decimal captures (`%d+[%.,]?%d*`) in `chunkPatterns` and `comboRangePatterns`, plus a trailing-separator guard in `TooltipParser.ParseLine` so decimal patterns never cross sentence boundaries or bleed into the next sentence.
- **Target/ally count and percentage false matches**:
  - Tightened `deDE` damage patterns so AoE target caps (`"über 5/8 Ziele hinaus verringerten Schaden"`) are no longer added to spell totals.
  - Guarded `esES` `sanas?` against ally/target counters (*Flor esmeralda* now parses `1615` via `durante` instead of `3` allies).
  - Guarded `enUS` `additional` / `another` and `deDE` `weitere` against percentage modifiers (e.g. *Eye Beam*'s `"additional 8%"` Haste buff) and expanded heal `avoidNextWords` across `enUS`, `frFR`, `deDE`, and `esES`.

### Tests
- Refreshed the multi-class Wowhead 12.1.7 tooltip corpus (`268` tooltips across `enUS`, `frFR`, `deDE`, `esES`, including negative `expectNone` spells) and added `tests/validate_corpus.py` (`236/236` positive, `32/32` negative, `12/12` regression cases passing).

---

## [1.4.5] - 2026-12-05

### Fixed
- **False-positive heal parsing on *Innervate* (*Innervation* / *Estimular*)**: Restricted French (`soigne[%s%p]`, `soignez[%s%p]`, `soignent[%s%p]`, `soigner[%s%p]`) and Spanish (`sanas?[%s%p]`, `sanan[%s%p]`) heal verb patterns so healer nouns (*soigneuse* / *soigneur* / *sanador* / *sanadora*) are no longer detected as heals.
- Guarded bare-number heal fallback patterns across `enUS`, `frFR`, `deDE`, and `esES` with `avoidNextWords = { "^%s*%%" }` so percentage modifiers (such as `25 %` mana regeneration) are never misread as flat healing.

---

## [1.4.4] - 2026-12-02

### Fixed
- **Retail 12.1.7 combat cooldown error (Bartender4 / LibActionButton-1.0)**: Removed `OnHide` and `OnCooldownDone` script handlers from action button `Cooldown` frames (which caused `SetCooldownFromDurationObject(): Cannot be called with secrets due to existing script handlers` and froze icons on stance/bar switches in combat). Replaced cooldown-end refresh with a lightweight managed `0.25s` ticker (`ns.SyncCooldownTicker`, active only when `hideOnCooldown` and `showDamage` are enabled) alongside existing `hooksecurefunc` and cooldown event listeners.
- **Crit-weighted periodic DPS/HPS on Retail**: Calculate `Periodic DPS/HPS` from crit-weighted periodic damage/healing on Retail (matching `DPS/HPS` and `Weighted avg`), while keeping uncrit periodic rates on WoW Forever and non-crittable spells (`canCrit = false`).
- **Multi-line DoT/HoT parsing**: Merge same-kind damage/healing sublines within a multi-line spell description (e.g., *Plaie-du-Fléau* direct hit + periodic DoT separated by line breaks inside one tooltip block) instead of stopping after the first matching subline.

---

## [1.4.3] - 2026-12-02

### Updated
- **WoW Retail Patch 12.1.7 (`Interface: 120107`)**: Updated the Retail interface version to `120107` alongside WoW Forever (`16001`) after verifying 12.1.7 API changes.

### Added
- **Vehicle & Override Action Bar tooltips**: Added `GameTooltip.SetAction` fallback and `Enum.TooltipDataType.PetAction` support so CastMetrics stats appear on vehicle / `OverrideActionBar` spells (even when `tooltipData.id` is secret).
- Added `OverrideActionBarButton` to `BAR_PREFIXES`, extended cooldown header scanning to line 6, and added `tooltipData.type` to `/cm debug`.

---

## [1.4.2] - 2026-11-30

*Special thanks to **Beloute** for reporting weapon-damage scaling on WoW Forever (*Backstab* / *Attaque sournoise*) and beta-testing this release!*

### Added
- **Weapon-damage spell scaling**: Calculate actual damage for percentage weapon-damage abilities (such as *Backstab* / *Attaque sournoise*) across `enUS`, `frFR`, `deDE`, and `esES` using `UnitDamage("player")` and `UnitRangedDamage("player")` (main-hand, off-hand, ranged, and flat `+bonus` modifiers), with combat caching.
- Display the active addon version (`vX.Y.Z`) directly in `/cm debug` output.

### Fixed
- Fallback to joined tooltip lines when a damage description wraps across a line break without combo-point tiers.

---

## [1.4.1] - 2026-11-22

### Added
- **Center Remaining Casts mode**: Added **"Remaining casts (center only)"** to the center statistic options in `/cm config` and `/cm mode`, including resource-costing utility/buff spells, while automatically disabling and greying out the bottom-right casts checkbox.
- **Remaining Casts Display Threshold**: Added a **"Display threshold (max casts)"** slider (`0–100`, `0 = All`) in `/cm config` to hide the casts counter above your threshold (safe in combat with Retail *secret values* via `C_CurveUtil`).

---

## [1.4.0] - 2026-11-22

*Special thanks to **Vax** for suggesting cooldown hiding, spotting the key-spam framerate drop, and beta-testing this release!*

### Added
- Automatically hide the center damage/healing stat while a spell is on a real cooldown (excluding the GCD and spells with remaining charges), keeping cooldown countdown numbers clearly readable.
- New **"Hide center stat while on cooldown"** option in `/cm config` (enabled by default), localized across `enUS`, `frFR`, `deDE`, and `esES`.
- Support Retail 12.1.5 secret cooldown values via `DurationObject` (`SetAlphaFromBoolean` / `isOnGCD`) with fallback support for WoW Forever (`16001`).

### Fixed & Optimized
- Eliminated framerate drops when spamming spell keys:
  - Removed unnecessary full tooltip re-parses on `ACTIONBAR_UPDATE_STATE`.
  - Skip hidden action buttons until shown (`OnShow`) and avoid re-parsing tooltips on `UpdateAction` / `OnButtonUpdate` when the spell has not changed.
  - Coalesced GCD cooldown hook updates and throttled `UNIT_AURA` refreshes in combat.

---

## [1.3.1] - 2026-11-22

### Added
- Support max-health percentage heals (such as *Frenzied Regeneration*) using cached `UnitHealthMax` (safe against *secret values* in combat).
- Parse periodic tick intervals (such as *Efflorescence*) across `enUS`, `frFR`, `deDE`, and `esES` and track total tick count.

### Changed
- Replace unrealistic all-ticks max crit with per-tick crit on pure DoTs/HoTs.
- Display the active crit chance alongside the weighted average line.
- Factor spell cooldowns into sustained DPS/HPS calculations (`CD` tag) and distinguish periodic rate from per-GCD value on non-cooldown DoTs/HoTs.

### Fixed
- Respect non-crittable spells (`canCrit = false`) so spells like *Frenzied Regeneration* no longer display crit estimates.

---

## [1.3.0] - 2026-11-22

### Added
- Multi-language UI and locale-aware tooltip parsing for `enUS`/`enGB`, `frFR`, `deDE`, and `esES`/`esMX` (with automatic `enUS` fallback).
- Localized addon descriptions (`Notes-*`) in `CastMetrics.toc`.

---

## [1.2.1] - 2026-11-21

### Added
- Dynamic combo-point scaling (1–N points) on action buttons, tooltips, and live preview.

### Fixed
- Improved WoW tooltip markup cleanup (`|cn`, `|4`, `|T`, `|A`, non-breaking spaces) and additional DoT/HoT segments.

---

## [1.2.0] - 2026-11-21

### Added
- Support for **Bartender4** and **LibActionButton-1.0** action bars (**ElvUI**, **Dominos**).

---

## [1.1.0] - 2026-11-21

### Changed
- Renamed addon to **CastMetrics** and added **WoW Retail** (`120105`) support alongside **WoW Forever** (`16001`).

---

## [1.0.1] - 2026-11-18

### Fixed
- Prevented false-positive tooltip parsing on shapeshifts, buffs, and food items.

---

## [1.0.0] - 2026-11-17

### Added
- Initial release with customizable action button overlays, remaining cast counter, detailed tooltip breakdown (Crit, Weighted Average, DPM/HPM, DPS/HPS), and native options panel with live preview (`/cm config`).
