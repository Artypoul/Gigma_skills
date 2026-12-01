# Visual regression

Baseline before change: same commit/route/state/data fixture, same browser version/platform/fonts, DPR, zoom, viewport/scroll, theme and locale, same screenshot scope. Document approved reference; if no baseline, capture actual before and do not claim delta until after. Use existing Playwright screenshot assertions or project visual tool, never update baselines merely to turn red into green. Mask only known dynamic noise with explicit rationale; do not mask defective UI. Use stable data, not real secrets.

After change: rerun exact original matrix plus affected shared consumers, check visual and DOM metrics; investigate changed pixels with source and semantic evidence. A diff threshold is tool-specific noise tolerance, not permission for layout defects. Preserve required text, accessible behavior, navigation and states. Compare actual vs expected and before vs after; screenshots can show deliberate improvements as well as regressions. Use route/state/width naming and attach local artifacts only after redaction.

Gate: all intended changes explained by finding IDs, confirmed critical/high closed or accepted with rationale, no unexpected regressions in tested scope, tests pass or actual failures/NOT_RUN documented. If baseline absent or runtime unavailable, mark comparison blocked; don't claim pixel perfect or full coverage.

Use the immutable run/phase/case layout and baseline manifest reference defined in [browser verification](browser-verification.md). A run with missing/changed matrix or incomplete evidence is not comparable; no overwrite of baseline. See [evidence contract](evidence-contract.md).
