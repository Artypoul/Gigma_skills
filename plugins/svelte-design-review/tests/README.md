# Isolated Svelte review fixtures

SvelteKit static prerender fixtures for Svelte 4 legacy and Svelte 5 runes. Each has an independent pinned npm lock, real svelte-check/build and delayed app-ready signal. Browser fixture pins Playwright independently. No dependencies installed into a target project. The locks retain public registry metadata and integrity from the sources in fixtures/dependency-provenance.json, not upstream application code.

CI: npm ci per fixture, npm run check, npm run build, run Chromium tests from fixtures/browser with RUN_BROWSER_TESTS=1, SDR_SVELTE_MAJOR and CANDIDATE_SHA. Test SSR shell vs hydration, responsive overflow and focus restoration. General browser tests exercise readiness, mutation/egress blocking, immutable artifacts and drift. No skip in required CI. Results are fixture-specific, not certification of every Svelte application.
