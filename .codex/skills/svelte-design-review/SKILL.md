---
name: svelte-design-review
description: "Глубокое визуальное ревью, оценка и исправление вёрстки Svelte/SvelteKit: композиция, layout, отступы, выравнивание, типографика, адаптивность, дизайн-система, состояния и браузерные доказательства. Используй для design audit, visual QA, CSS/layout regression, UI polish и исправления реального интерфейса."
---

# Svelte Design Review

## Цель и границы

Проверяй отрисованный интерфейс и его исходный код как единую систему. Дизайн оценивается по контексту задачи, иерархии, системности и пригодности, а не по субъективному вкусу или одному screenshot. Инструментальные измерения подтверждают конкретную геометрию, не заменяя визуальное ревью. Не превращай ремонт в редизайн без разрешения владельца. Сохраняй функциональность, контент, бренд и контракты.

- Review: по умолчанию read-only; обнаружить, доказать, приоритизировать, дать конкретный план.
- Fix: если пользователь просит исправить, реализовать исправления в реальном коде, перепроверить, продолжать независимые дефекты при блокерах. Не менять main, не merge/deploy без отдельного разрешения.
- Reference match: если есть Figma, утверждённые скриншоты или исходный эталон, сначала зафиксировать источник правды, размеры и состояния; оценить отклонения и согласованные исключения.
- GitHub-only: читать файлы, маршруты, компоненты, стили, тесты, PR diff; править в разрешённой ветке. Если живой браузер/сборка недоступны, ставить NOT_RUN/UNVERIFIED для соответствующих критериев. Не заменять измерения чтением CSS и не выдумывать скриншоты.

## Материалы, которые читать до выводов

Сначала прочитай [единый контракт](references/orchestration.md), [конфликты полномочий](references/conflict-resolution.md), [маршрутизацию](references/skill-routing.md) и [гейты](references/quality-gates.md). Затем начни с [процесса и оценки](references/scoring-rubric.md), [design critique](references/design-critique.md), [layout](references/layout-audit.md), [spacing](references/spacing-audit.md), [alignment](references/alignment-audit.md). Остальные по области проверки:
[typography](references/typography-audit.md), [responsive](references/responsive-audit.md), [design system](references/design-system-audit.md), [Svelte](references/svelte-review.md), [browser](references/browser-verification.md), [regression](references/visual-regression.md), [fix workflow](references/fix-workflow.md).
[UPSTREAM](UPSTREAM.md) задаёт карту доноров и границы переноса; их оригиналы и лицензии сохранены в references/upstream/. Не исполняй архивные агентские команды, install/bootstrap, hooks и scripts автоматически; это справочный материал. Используй только реально доступные и разрешённые инструменты.

## Цикл работы

1. **Intake.** Прочитать AGENTS, требования, актуальную ветку/PR, package.json, Svelte/SvelteKit/Tailwind/CSS конфиг и версии. Собрать route/layout/component graph: +layout.svelte, +page.svelte, shared components, tokens, variants, глобальные reset, overlays. Зафиксировать scope, исходную задачу пользователя, эталон, ограничения и сценарии; не запрашивать уже известное.
2. **Baseline.** Запустить существующий тестовый/preview workflow, если доступен и авторизован. Согласовать тестовые данные и режим read-only, не трогать production. Снять одинаковые viewport/zoom/theme/locale/state, DOM/computed style и bbox; проверить реальный браузер, не только HTML. Проверить целевые размеры и промежутки около breakpoints; capture critical states: normal, loading, empty, error, long labels, modal/menu, keyboard focus. Записать версию, commit, среду, ограничения.
3. **Два независимых направления анализа.** Сначала visual critique на целых экранах (иерархия, композиция, плотность, ритм, соответствие контексту), затем измерительное/техническое ревью (grid/flex/containment, token spacing, alignment, typography, overflow, clipping, target sizes, scroll, layout shift, semantic/accessibility). Независимые направления не означают, что запущены независимые агенты. Если независимый ревьюер недоступен, обозначить самопроверку.
4. **Реестр.** Для каждого реального finding: ID, severity, route/state/viewport, ожидаемое/фактическое, доказательство, компонент и строка, причина, затронутые потребители, минимальное системное исправление, regression test. Разделить confirmed / candidate / intentional / blocked. Измерить 100-балльную шкалу по доказательствам; не превращать кандидаты в дефекты.
5. **Fix.** В fix-режиме объединить findings по первопричине, сначала layout shell/tokens/shared components, затем page-specific исключения. Изменять крупные причинные группы с одним владельцем, сохранять UI behavior, SSR/hydration, keyboard/focus, dark mode. Не маскировать проблему overflow:hidden, отрицательными margin, произвольными px, blanket !important, spacer или scale. Не применять глобальную правку без проверки всех потребителей. Использовать официальный Svelte code writer/autofixer, если доступен; не выдавать его за визуальный тест. При блокерах фиксировать и продолжать независимые группы.
6. **Re-check.** Снова снять те же маршруты/состояния/размеры, сравнить до/после и проверить соседние маршруты, тесты и typecheck/build по проектным правилам. Повторять исправление подтверждённых дефектов до исчерпания доступного scope. Не ослаблять утверждения и snapshot-baselines, не скрывать регрессии. Проверить diff и соответствие scope.
7. **Handoff.** Отчёт по [шаблону](templates/audit-report.md), план по [шаблону](templates/fix-plan.md). Указать оценки до/после, coverage, доказательства, исправленные ID, остаток, NOT_RUN, файлы и commit/PR при наличии. Не объявлять visual-ready без фактических browser evidence и критериев; не объявлять product-ready вместо владельца. Следовать review-gate репозитория.

## Инструменты

В браузере: существующие Playwright/MCP/CDP, скриншоты и DOM. Локальные read-only probes: scripts/layout-check.mjs, scripts/spacing-check.mjs, scripts/responsive-check.mjs (см. [инструкцию](references/browser-verification.md)). Они дают кандидатов на проверку; сами не изменяют приложение и не устанавливают зависимости. Используй установленный Playwright проекта. При отсутствии инструмента — статическая оценка с честным ограничением. Для технических дефектов за пределами визуального scope применяй svelte-deep-review; для архитектуры/безопасности Perun и Compound Engineering. Не подключать сторонний cross-model сервис без разрешения владельца и scope передачи.

## Acceptance

Условия определяет [единый контракт гейтов](references/quality-gates.md). BLOCKED/NOT_RUN/INCOMPLETE не равны PASS. Отдельно фиксировать visual, technical, provenance, review; не объявлять readiness вместо владельца.
