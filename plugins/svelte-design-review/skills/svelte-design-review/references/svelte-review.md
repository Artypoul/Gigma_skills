# Svelte-specific technical review

Read package.json, lockfile, svelte.config, vite config, Tailwind/PostCSS and app/global CSS. Различать Svelte 4 legacy и Svelte 5 runes; не мигрировать стек ради layout. SvelteKit: +layout.svelte nesting, +page.svelte, layout groups, resets, SSR/CSR boundary. Review code writer and core best practices from pinned official source; use current version docs/autofixer where available.

- Scoped CSS: селектор в родительском компоненте не гарантирует выбор потомка внутри child. Проверь emitted classes, specificity, :global scope, :where/layers, order, inheritance, custom properties, component API. Не расширяй :global blanket, не отключай warnings.
- Layout shell: nested wrappers, flex children min-width/min-height, slot/snippet composition, scroll ownership, sticky and portal; проверять после hydration, not just SSR.
- Reactivity: classes/styles are derived from correct reactive state, no stale breakpoint/layout variable; avoid imperative DOM mutations that desync rendering; use CSS media/container queries for presentation. Ensure cleanup of observers/listeners if introduced.
- Conditional UI: {#if}, {#each} keys, await/pending/error, derived state; preserve identity/focus and scroll; avoid duplicate accessible controls between mobile/desktop.
- SSR/hydration: no window/document on server, safe client-only measurements, no uncontrolled flash or layout shift, stable markup across hydration; browser-specific code guarded by appropriate lifecycle.
- Tailwind: generated class availability, token mapping, actual version, dynamic class construction, arbitrary values justified; not all utility classes are loaded. Preserve local conventions.
- Interactions: native semantics, event handling per version, keyboard focus and labels, modal focus management; no new accessibility warnings or regressions.
- Verification: actual project's svelte-check/typecheck/lint/tests/build, official autofixer on changed .svelte components if available, screenshot and DOM on post-fix commit. Do not claim all passed if commands not run. Delegate deep architecture/SSR/security to svelte-deep-review, do not duplicate it.
