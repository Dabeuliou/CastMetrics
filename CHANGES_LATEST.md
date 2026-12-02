## [1.4.4] - 2026-12-02

### Fixed
- **Retail 12.1.7 combat cooldown error (Bartender4 / LibActionButton-1.0)**: Removed `OnHide` and `OnCooldownDone` script handlers from action button `Cooldown` frames (which caused `SetCooldownFromDurationObject(): Cannot be called with secrets due to existing script handlers` and froze icons on stance/bar switches in combat). Replaced cooldown-end refresh with a lightweight managed `0.25s` ticker (`ns.SyncCooldownTicker`, active only when `hideOnCooldown` and `showDamage` are enabled) alongside existing `hooksecurefunc` and cooldown event listeners.
- **Crit-weighted periodic DPS/HPS on Retail**: Calculate `Periodic DPS/HPS` from crit-weighted periodic damage/healing on Retail (matching `DPS/HPS` and `Weighted avg`), while keeping uncrit periodic rates on WoW Forever and non-crittable spells (`canCrit = false`).
- **Multi-line DoT/HoT parsing**: Merge same-kind damage/healing sublines within a multi-line spell description (e.g., *Plaie-du-Fléau* direct hit + periodic DoT separated by line breaks inside one tooltip block) instead of stopping after the first matching subline.
