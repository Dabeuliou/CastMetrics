## [1.4.4-beta.1] - 2026-12-02

### Fixed
- **Multi-line DoT/HoT parsing**: Merge same-kind damage/healing sublines within a multi-line spell description (e.g., *Plaie-du-Fléau* direct hit + periodic DoT separated by line breaks inside one tooltip block) instead of stopping after the first matching subline.
