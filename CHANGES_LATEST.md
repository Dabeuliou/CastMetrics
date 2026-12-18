## [1.5.0] - 2026-12-18

### Added
- **Configurable tooltip modifier key (`tooltipModifier`)**: Choose whether CastMetrics tooltip stats are always shown (`ALWAYS`, default) or only displayed while holding a modifier key or combination (`SHIFT`, `CTRL`, `ALT`, `SHIFT-CTRL`, `SHIFT-ALT`, `CTRL-ALT`, `SHIFT-CTRL-ALT`), with instant live show/hide on `MODIFIER_STATE_CHANGED` without moving the mouse.
- Added the **Tooltip display key** dropdown under *Show detailed stats in tooltip* in the options panel (localized in `enUS`, `frFR`, `deDE`, and `esES`), slash command support (`/cm tooltip <modifier>`), and `tooltipModifier` output in `/cm debug`.
