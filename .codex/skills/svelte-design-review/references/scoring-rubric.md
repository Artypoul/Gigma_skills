# Svelte Design Quality Score — 100 points

Weights (original Gigma rubric, not upstream rating). Define scope and criteria before evaluating. Each dimension has 5 anchors, graded 0–4: 0 broken, 1 severe recurring issues, 2 partial/inconsistent, 3 minor local issues, 4 consistently meets stated requirements. Grade based on worst material supported issue and representative coverage, not aesthetic preference. Points = weight × grade / 4. Use unrounded values to sum, report one decimal. NOT_RUN/UNVERIFIED has no grade; N/A only with documented reason, not to hide missing evidence.

| Dimension | Weight | Evidence required for grade |
|---|---:|---|
| Composition and layout | 20 | full screen, shell/grid/flex/containment, intentional scroll, real content, DOM |
| Spacing and rhythm | 15 | computed padding/margin/gap, measured sibling distances, tokens, context |
| Responsive | 15 | target matrix + intermediate widths, overflow/clipping, orientation as relevant |
| Typography | 10 | computed type styles, fonts, screenshot, wrap/zoom/contrast where relevant |
| Alignment | 10 | comparable bbox/axes/baseline and screenshots |
| Component consistency | 10 | variants, token usage, repeated consumers and states |
| Visual hierarchy | 10 | task flow, primary action, full-screen screenshot and contextual critique |
| Accessibility | 5 | semantic and keyboard/focus, contrast/target sizes; audit with available tools |
| Interactive states | 5 | actual loading/empty/error/disabled/hover/focus and navigation where applicable |

Per-dimension output: grade (0..4 or NOT_RUN/N/A), weighted points, evidence IDs, tested/total combinations, findings and rationale. Total measured points / evaluated weight, evaluated weight / applicable weight (coverage); applicable weight excludes only justified N/A. A normalized score may be displayed as provisional, never claim complete /100 when any applicable dimension unverified. If no evaluated weight, report NOT_RUN. Before/after comparison requires identical scope/weights and matrix; changed scope -> separate score. Do not average away S0/S1. 
Suggested visual-ready target, configurable per project: complete applicable evidence, score >=90/100 normalized, no unresolved S0/S1 unless explicitly accepted by owner, no new confirmed regressions; no score alone certifies accessibility or product readiness. Record gate failures and user-approved exceptions separately. 
