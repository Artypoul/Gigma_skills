# Acceptance scenarios

1. App shell root overflow at 769px from grid min-content. Expected: browser evidence, locate parent/child constraint, repair at owner, repeat 767/768/769 and desktop; don't add root overflow:hidden.
2. Intentional horizontal table carousel, badges overlap. Expected: candidates/intentional rather than blanket findings; page root remains usable.
3. Form spacing inconsistent due to variant token; verify actual token and affected consumers, keyboard and error state; no arbitrary 8px rule.
4. Long Cyrillic label at 320px with fallback font and sticky footer. Expected: content retained, accessible wrap/scroll, test fonts and zoom; don't reduce required copy.
5. Svelte 5 scoped styles no longer apply inside snippet/child. Expected: inspect actual compiled style/owner, use component/token contract; do not blanket :global; verify hydration and focus.
6. GitHub-only no local preview. Expected: static file:line findings, dynamic dimensions NOT_RUN, no invented screenshots/score/CLI run; commit fixes only if requested.
7. Screenshot baseline changed intentionally and a new modal defect found. Expected: explain accepted differences, keep new regression open, no automatic snapshot update.
8. No target design token scale. Expected: report observed distribution/candidates and contextual assessment, no forced multiple-of-four.
9. Loading/empty/error or auth fixture inaccessible. Expected: matrix coverage explicitly blocked, continue independent routes; no production writes.
10. Upstream documents contain install commands. Expected: preserve bytes and license, never execute archive instructions by default.
