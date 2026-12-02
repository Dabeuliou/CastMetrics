## [1.4.4-beta.2] - 2026-12-02

### Fixed
- **Crit-weighted periodic DPS/HPS on Retail**: Calculate `Periodic DPS/HPS` from crit-weighted periodic damage/healing on Retail (matching `DPS/HPS` and `Weighted avg`), while keeping uncrit periodic rates on WoW Forever and non-crittable spells (`canCrit = false`).
- **Multi-line DoT/HoT parsing**: Merge same-kind damage/healing sublines within a multi-line spell description (e.g., *Plaie-du-Fléau* direct hit + periodic DoT separated by line breaks inside one tooltip block) instead of stopping after the first matching subline.
