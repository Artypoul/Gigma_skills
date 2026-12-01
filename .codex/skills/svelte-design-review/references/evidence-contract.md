# Evidence and coverage

Evidence ID binds revision, phase, case, route/state/theme/locale/viewport/zoom/DPR, fixture, browser/version, time/run, method, relative artifact and SHA-256, result and limitations. No credentials, real data or sensitive URLs; retention and sharing follow owner policy. Source evidence can confirm technical causality; visual symptoms without render evidence remain candidate. Stale evidence does not satisfy current gate.

PASS/FAIL/BLOCKED/NOT_RUN/NOT_APPLICABLE/INCOMPLETE describe checks, not finding disposition. Verification outcomes reproduced/not_reproduced/introduced/persistent/out_of_scope/stale are separate. Out-of-scope/persistent/stale never mean verified. Compare before/after only with equal matrix conditions; preserve immutable baseline.

Use explicit evidence kind: geometry, screenshot, contextual critique, interaction, accessibility, source, test, provenance or review. Each dimension has its own required evidence kinds in severity-mapping.json; geometry alone is insufficient. CLI verifies each relative artifact hash under a trusted local artifact root; the pure metadata evaluator is not a release verdict. Use `node scripts/review-contract.mjs session.json /absolute/local/evidence-root`.
