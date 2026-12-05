## [1.4.5] - 2026-12-05

### Fixed
- **False-positive heal parsing on *Innervate* (*Innervation* / *Estimular*)**: Restricted French (`soigne[%s%p]`, `soignez[%s%p]`, `soignent[%s%p]`, `soigner[%s%p]`) and Spanish (`sanas?[%s%p]`, `sanan[%s%p]`) heal verb patterns so healer nouns (*soigneuse* / *soigneur* / *sanador* / *sanadora*) are no longer detected as heals.
- Guarded bare-number heal fallback patterns across `enUS`, `frFR`, `deDE`, and `esES` with `avoidNextWords = { "^%s*%%" }` so percentage modifiers (such as `25 %` mana regeneration) are never misread as flat healing.
