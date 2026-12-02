## [1.4.3] - 2026-12-02

### Updated
- **WoW Retail Patch 12.1.7 (`Interface: 120107`)**: Updated the Retail interface version to `120107` alongside WoW Forever (`16001`) after verifying 12.1.7 API changes.

### Added
- **Vehicle & Override Action Bar tooltips**: Added `GameTooltip.SetAction` fallback and `Enum.TooltipDataType.PetAction` support so CastMetrics stats appear on vehicle / `OverrideActionBar` spells (including when `tooltipData.id` is secret).
- Added `OverrideActionBarButton` to `BAR_PREFIXES`, extended cooldown header line scanning to line 6 for tooltips with a blank header line, and included `tooltipData.type` in `/cm debug`.
