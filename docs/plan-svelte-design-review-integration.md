# План: Svelte Design Review 1.1.0 — сохранность исходников, интеграция и устранение конфликтов

Статус: **реализация A–D внесена в PR, E — verification/review gate**. Исходные требования плана ниже сохранены; актуальные доказательства в разделе 9 и PR.  
Целевой PR: [#98](https://github.com/Artypoul/Gigma_skills/pull/98), ветка `feat/svelte-design-review`.  
Ревьюируемая реализация: [74559149](https://github.com/Artypoul/Gigma_skills/commit/745591490076ff783c92e9227526ca7777919d69).  
Канон: `plugins/svelte-design-review/skills/svelte-design-review/`; зеркало: `.codex/skills/svelte-design-review/`.

## 1. Цель и решение

Сделать не набор несвязанных инструкций, а единый evidence-based workflow визуального ревью Svelte 4/5 и SvelteKit: аудит композиции, layout, spacing, alignment, typography, design system, responsive, состояний и UX; подтверждение дефектов в браузере; техническое ревью затронутых компонентов; системное исправление в разрешённой области и повторная проверка.

Svelte Design Review — координатор **визуальной** задачи; Svelte Deep Review — технический специалист, а не второй независимый координатор того же жизненного цикла. Общим жизненным циклом управляют действующий Project Workflow Router, проектные правила и, когда выбраны и реально доступны, Fable/Superpowers. Perun и Compound Engineering дают дополнительные технические проверки/оркестрацию по риску, не открывают второй цикл исправлений.

Результат: версия 1.1.0 визуального плагина (согласованные манифесты), сохранённые upstream-материалы, исполняемые проверки контракта, защищённые browser evidence, единый реестр, проверяемая маршрутизация и честные статусы.

### Ограничения

- Не удалять или сокращать существующие оригиналы и связанные материалы; не заменять архив пересказом. Не изменять байты донорских файлов. Изменять только собственный интеграционный слой, manifests/registry, тесты, зеркала и явно затронутую документацию.
- Не смешивать архивные инструкции с активными skill entrypoints; не подключать чужие hooks, install-команды, MCP или внешних исполнителей без отдельного разрешения.
- Read-only по умолчанию. Запрос исправить разрешает только согласованные правки; публикация, push/PR, merge/deploy, установка зависимостей в целевой проект и внешняя передача данных — отдельные разрешения в соответствии с repo rules. Работать в существующей PR-ветке, без force push и merge в main.
- При недоступном браузере/CLI/инструменте не подменять реальные результаты. Продолжать независимые задачи, отмечая точный blocker; не объявлять готовность при неполном обязательном evidence.
- Не превращать визуальный ремонт в редизайн, смену бренда, миграцию Svelte, изменение контента, бизнес-логики, API, авторизации или данных. Глобальные токены менять только с картой потребителей и соответствующим scope.
- Не ослаблять CI, тесты, snapshot-baselines, критерии accessibility или security. Запуски браузера — только в авторизованном изолированном fixture/preview, не на production.
- Планируется крупными связными итерациями; не останавливаться после отдельного файла или коммита. При недоступности конкретного инструмента продолжать независимую работу, не считать план выполненным только по объёму документации.

## 2. Зафиксированная база и findings

Git-деревья восьми upstream проверены по закреплённым commit SHA, а не по текущим веткам. В PR на ревьюируемом SHA: 134 донорских файла, 8 inventory.json; 167 файлов в canonical skill и 167 в зеркале; из 3161 ранее существовавшего файла не удалён ни один. Все выбранные оригиналы совпадают по blob SHA, размеру и mode. Это доказательство сохранности выбранной области, не доказательство полного dependency closure.

CI [Validate plugin catalogue](https://github.com/Artypoul/Gigma_skills/actions/runs/46572703612) завершился success на ревьюируемом SHA. Отдельных Node/browser-проверок нового скилла и независимого ревью на этом SHA не зафиксировано. Проверка статическая через GitHub; дальнейшие изменения требуют свежих проверок.

| ID | Приоритет | Подтверждённая причина / источник | Исправление |
|---|---|---|---|
| SDR-01 | P1 | UI Verification, UPSTREAM-SKILL.md:12,43,87–89,129,151: внешняя зависимость от ui-design для rule IDs, схемы и ship verdict; каталог отсутствует | Восстановить полный ui-design и явный адаптер ролей |
| SDR-02 | P1 | UPSTREAM.md:10: UI Audit runtime оставлен upstream, локально только 5 файлов | Сохранить исходники, тесты, конфигурацию и связанные assets в архиве; установить границы запуска |
| SDR-03 | P1 | Несколько несовместимых оценок: Impeccable critique /40, audit /20, UXUI severity 0–4, Gigma /100, technical P0–P3 | Один визуальный score и отдельный технический gate; нормализованный реестр с исходными значениями |
| SDR-04 | P1 | Design SKILL.md:25–35 и Deep SKILL.md:34–58: пересекаются scope, reactivity, SSR, CSS, accessibility, fixes/tests | Однократный intake, shared evidence, owner по root cause, единый fix lifecycle |
| SDR-05 | P1 | Design SKILL.md:28, шаблон отчёта, UI Verification evidence-output.md: разные модели finding | Ввести версионированный findings contract, adapters, dedup и явные состояния |
| SDR-06 | P1 | Project Workflow Router SKILL.md:59–61, bundles.md:39–46: отсутствует явный маршрут Svelte design/deep | Дополнить router и frontend bundle, не запуская второй lifecycle |
| SDR-07 | P2 | Impeccable critique.md:8,35–56 требует изолированных subagents/повторного consent; Design Review RU:115–127 предлагает дополнительное подтверждение и требует браузер; OneRedOak:12 требует live first | Отделить знания от workflow; права и доступность определяет host/Scope Lock |
| SDR-08 | P2 | Impeccable craft-floor.md:25 содержит универсальные эстетические запреты; возможен конфликт с approved дизайн-системой | Применять эстетические правила как гипотезы; не считать approved композицию дефектом без impact |
| SDR-09 | P2 | Official Svelte references в design и deep закреплены на одинаковом SHA 5c3ad9ba, дублируются | Сохранять обе автономные копии, контролировать совпадение общих origin+path+SHA и обновлять согласованно |
| SDR-10 | P1 | probe.mjs:221–244: domcontentloaded + видимый scope + fonts.ready не гарантируют hydration/стабильность; DOM и screenshot снимаются в разные моменты | Протокол app readiness и согласованной пары доказательств, ограниченные retries |
| SDR-11 | P2 | probe.mjs:239–264: выходные файлы могут перезаписать baseline; нет content/condition identity | Immutable capture IDs, phase, revision, matrix manifest, no overwrite |
| SDR-12 | P1 | probe.mjs:243–266: incomplete завершает CLI кодом 0 | Раздельные exit/status contracts; gate проверяет schema и полноту |
| SDR-13 | P1 | probe.mjs:205–218: фильтрация GET/HEAD и main-frame navigation не является гарантией отсутствия побочных эффектов | Изоляция fixture, egress/route allowlist, no production writes, negative tests |
| SDR-14 | P1 | .github/workflows/validate.yml:21–52: Python provenance tests есть, новый Node probe suite не запускается | Независимый CI job/check для unit и реального Chromium fixture |
| SDR-15 | P2 | evals/scenarios.md — текстовые сценарии; provenance tests проверяют только сохранность и entrypoint | Исполняемые integration fixtures/contract tests, проверки маршрутов, severity, конфликтов |
| SDR-16 | P2 | UPSTREAM.md:3: SKILL.md в архивах переименованы, исходные ссылки могут не работать | Link resolver по inventory, отчёт unresolved deps, без изменения оригиналов |

Строки приведены для ревьюируемого SHA; перед исправлениями перепроверить актуальный head, существующие изменения и комментарии. При изменении head обновлять evidence, а не переносить старые findings механически. Приоритеты SDR — порядок работ, не отдельная шкала пользовательского UI.

## 3. Целевая архитектура

```mermaid
flowchart TD
    R[Project Workflow Router / Scope Lock] --> O[Svelte Design Review: visual orchestrator]
    O --> I[Single intake: versions, route graph, constraints, reference]
    I --> B[Baseline and evidence matrix]
    B --> V[Impeccable + UI Design: visual and rule analysis]
    B --> M[UI Audit + UI Verification: browser measurements]
    B --> U[UXUI Audit: user journeys]
    B --> T[Svelte Deep Review: technical invariants]
    V --> F[One findings registry]
    M --> F
    U --> F
    T --> F
    F --> D{Authorized changes?}
    D -->|No| Q[Report and verification gaps]
    D -->|Yes| P[One fix plan; owners by root cause]
    P --> C[Implement coherent groups]
    C --> E[Fresh technical and visual verification]
    E --> G{Gates satisfied?}
    G -->|Confirmed in-scope defects remain| F
    G -->|Pass or explicit blocker| Q
```

| Источник | Обязанность | Не владеет |
|---|---|---|
| Svelte Design Review | Visual intake/матрица, общий visual registry, оркестрация, оценка и visual gate | Авторизация, изменение бизнес-контрактов |
| Impeccable | Visual critique, composition, rhythm, layout, typography, polish ideas | Права, обязательный редизайн, итоговый gate |
| UI Design (mblode) | Каталог rule IDs, component/UX quality, schema/ship semantics как вход адаптера | Самостоятельная публикация verdict в Gigma |
| UI Audit | Геометрические измерения, reproducibility, changed routes, verify | Эстетический вердикт |
| UI Verification | Reproduce / not-reproduced / blocked, evidence delta и probes | Tier и ship verdict |
| UXUI Audit | 13 UX/UI dimensions, сценарии и severity inputs | Повторный итоговый score |
| OneRedOak, Vercel, RU/EN | Review checklists, UI guidelines, spacing/visual hypotheses | Самостоятельная запись/коммит/согласование |
| Svelte Deep Review | Версионные инварианты, reactivity, SSR/hydration, CSS scoping/behavior, accessibility semantics, security/data | Эстетика и визуальная оценка |
| Official Svelte AI Tools | Документация и диагностика/предложение корректного Svelte-кода | Автоматическое применение патчей без проверки |
| Perun / Compound / Fable / Superpowers | Дополнительные применимые technical/lifecycle/review gates | Обход Scope Lock, дублирование общего цикла |

При вызове только Deep Review не запускать полный визуальный аудит автоматически; если обнаружен визуальный дефект, передать его координатору или указать необходимую проверку. При вызове только Design Review технический проход ограничивать компонентами/инвариантами, которые могут затронуть UI; расширять scope только по явной задаче или существенному найденному риску (без неразрешённых правок). При совместном вызове общий intake, один matrix/registry, один исполнитель на root cause; cross-skill handoff не должен рекурсивно запускать исходный скилл.

## 4. Итерация A — полная сохранность связанного корпуса (SDR-01,02,09,16)

### A1. Восстановить зависимости UI Verification

В закреплённом [mblode/agent-skills](https://github.com/mblode/agent-skills/tree/d548dde71e28e06857f555d3d4bbb6c1d0322869/skills/ui-design) — 134 файла в `skills/ui-design/`. Скопировать полное дерево, включая SKILL, guidelines, direction, rules, references, evals и fixtures, в тот же donor namespace `references/upstream/ui-verification/skills/ui-design/`. Не выбирать только 2–3 документа: `output-adapters.md`, `ship-readiness.md`, `rule-coverage.md` связаны со всем каталогом правил. Лицензия MIT уже находится в donor archive. Запись SKILL.md сделать неактивной по существующей политике rename, сохранив bytes и путь в inventory.

Проверить все rule IDs из rule-coverage и соответствие rule corpus, cross-skill links, схемы, eval fixtures, другие внешние зависимости. Другие скиллы mblode включать только при доказанной прямой зависимости; оформить решение по каждому external/optional link.

### A2. Сохранить полный исходный пакет UI Audit

Закреплённая ревизия [5af3a8af](https://github.com/ItsAnhReal/ui-audit/tree/5af3a8af33ea4f91f76433665932a2fdd72317df) содержит 112 tracked blobs, из которых сохранено 5. Восстановить остальные 107, включая `src/ui_audit/` (browser, audit, probe.js, cli, MCP, states/routes, report/verify, UI assets, fixtures), tests/cases, конфиги, package metadata, документацию и бинарный `docs/report-viewer.png`. Сохранять исходные байты, executable bits, лицензию, исходные пути. Архив не является новым активным пакетом/CI. Если GitHub connector не поддерживает бинарный blob, не создавать пустой текстовый суррогат; использовать доступный авторизованный binary-safe Git workflow или обозначить конкретный файл и его SHA как BLOCKED до восстановления. Не считать complete snapshot с пропущенными бинарными файлами.

Предпочтительно использовать существующий установленный UI Audit или проверенную версию отдельно; архив не запускает CLI/MCP сам. Сопоставить результаты его audit/verify (fixed/introduced/persistent/out_of_scope) с общим registry, не объявлять out_of_scope fixed.

### A3. Границы Impeccable и Svelte AI Tools

Impeccable: 69 сохранённых файлов — весь `skill/` и root notices/docs. Движок, build/release и generated plugin находятся за этим деревом. Зафиксировать dependency map launcher → engine/version/checksums → pinned upstream build/release; закрепить точную ревизию/совместимость, полные необходимые source/metadata/notices для воспроизводимого исполнения. Не тащить 4995 нерелевантных файлов сайта/демо только ради числа. Если native runner не установлен и не разрешён — использовать документированную адаптированную методику/доступный browser, отметить detector NOT_RUN. Не считать архив установленным движком.

Official Svelte: оба скилла имеют 12 одинаковых оригиналов из `sveltejs/ai-tools@5c3ad9ba`. Не удалять автономные копии; добавить parity test по repo+commit+original path+blob SHA. Уточнить границы MCP/autofixer, версии и lockfiles; при необходимости исполнения использовать разрешённый установленный/pinned tool, а не безусловный npx latest. `svelte-mcp-feedback` — отдельный скилл; включать только при доказанной зависимости, не активировать telemetry/feedback. Закрепить внешние runtime sources в dependency manifest. При обновлении одного архива проверять второй, не менять установленную версию Svelte проекта.

vltansky: лицензия на перепубликацию не обнаружена — оставить pinned link, не копировать нелицензированный текст.

### A4. Inventory, links, license, mirror

- Обновить `sources.json`/inventory.json: exact commit/tree, path/destination, blob SHA, bytes, mode, license, scope/exclusions; добавить `dependency-lock.json` для локального/внешнего/optional runtime, status и проверяемых ссылок.
- Сохранить все 134 уже перенесённых оригинала без изменения blob SHA/mode; минимум полного дополнения A1+A2 — 375 уникальных upstream файлов, если состав pinned деревьев не изменён и все bytes доступны. Дополнительные подтверждённые dependencies добавляют файлы сверх этого, а не замещают существующие. Считать по фактическому inventory, не по общему PR diff или дубликатам зеркала.
- Тест независимой сверки состава с pinned Git trees должен выявлять отсутствующий файл даже если его удалили одновременно из архива и inventory. В offline CI использовать отдельно закреплённый expected tree manifest (проверяемый provenance), при переносе сверять его с настоящим upstream tree. Проверять SHA, mode, bytes и отсутствие неожиданных файлов. Раздельно отображать source snapshots, generated metadata и зеркала.
- Проверить лицензии/NOTICE, `.gitattributes -text` для exact bytes, executable modes и бинарные assets. Не добавлять архивные SKILL.md как активные скиллы, archive AGENTS не заменяют repo rules. Обновить синхронизацию, не добавлять hooks/MCP config в runtime.
- Сделать resolver/index: оригинальный относительный путь → локальный путь по inventory или pinned URL; проверять локальные Markdown links (с фрагментами), upstream переименования SKILL и cross-skill links. Не исправлять тексты оригиналов. Зафиксировать намеренно внешние ссылки, действительно отсутствующие dependencies и исключения, не приписывать false positives.
- `bash sync-codex.sh` дважды (либо эквивалентное blob-preserving дерево через connector + последующая CI sync); hash equality canonical/mirror, отсутствие старых/удалённых файлов, Windows path lengths. Обновить тесты provenance и статические docs.

Done: ноль потерь среди существующих originals; full ui-design + full UI Audit source tree подтверждены независимо от inventory; optional external dependencies классифицированы; в обоих зеркалах одинаковые bytes/modes, архивы не активируются. Если какой-либо обязательный source недоступен — gate BLOCKED, остальные части продолжаются.

## 5. Итерация B — единый контракт и маршрутизация (SDR-03–09,15)

Создать собственные документы `references/orchestration.md`, `conflict-resolution.md`, `skill-routing.md`, `severity-mapping.md`, `evidence-contract.md`, `fix-ownership.md`, `quality-gates.md`, `findings-schema.json` и machine-readable mapping/rules. Это один normative integration contract; другие документы ссылаются на него и не дублируют условия готовности. Включить entrypoint ссылки, но загружать selective references по текущему scope, не весь архив.

### B1. Scope/authority and conflict resolution

Приоритет правил (не автоматическое разрешение на действие):
1. Права пользователя, системные и repo guardrails, target/scope/route lock, безопасность, конфиденциальность и технические инварианты.
2. Утверждённые product/UX/API/behavior contracts, доступность и дизайн-система проекта; официальная семантика реально установленной версии Svelte.
3. Фактические воспроизводимые доказательства (revision, fixture, expected vs actual). Они определяют факт дефекта, но не дают разрешения поменять требования.
4. Локальный интеграционный контракт и критерии приёмки.
5. Донорские диагностические правила и эвристики; эстетика — advisory без доказанного impact.

При реальном противоречии контрактов (например approved дизайн скрывает обязательный control) отметить blocker и получить решение владельца, не молча нарушать safety/a11y. Не трактовать «вложенные карточки всегда плохие», fixed spacing scale или конкретный breakpoint как универсальные дефекты. Не считать absence of runtime proof proof of absence.

Архивы — read-only sources. Upstream imperative clauses (spawn two agents, ask again, auto-run detector, create snapshot, install, write temp file, publish, mutate UI) применяются только если отдельно разрешены и совместимы с host. Не отменять исходный request «исправь» повторным consent на ту же разрешённую правку; consent остаётся необходимым при новом scope/внешней операции. Изолированные/параллельные агенты — только если доступны и разрешены; иначе две последовательные проверки с explicit self-review/degraded, без заявлений об independence. В GitHub-only, без CLI/браузера, не выдумывать outputs. Не выполнять внешние cross-model/telemetry.

### B2. Routing and shared session

Обновить `plugins/development-workflow/skills/project-workflow-router/SKILL.md` и bundles.md: явные сигналы design/layout/spacing/visual QA/адаптивности Svelte → Design Review; reactivity/SSR/data/security Svelte → Deep Review; оба → единый visual orchestrator + ограниченный technical pass. В frontend-plan, AGENTS и deep SKILL добавить взаимные ссылки/правила handoff. Если плагин не установлен, выбрать доступную методику и сообщить gap, не имитировать вызов. Уточнить связь с H2D pixel-perfect transfer: H2D владеет эталонной геометрией/transfer gates, Design Review дополняет UX и визуальной проверкой, не перезаписывает donor constraints. Не запускать второй Fable/Superpowers lifecycle или новый Task Lock.

Shared session хранит scope, authorized effects, revision/base/head, resolved framework versions, route/component graph, approved references, states/matrix, constraints, tool availability, evidence IDs, selected specialists, findings, fix owner, gates. При изменении scope/revision сбрасывать устаревшие доказательства только затронутых checks; переиспользовать валидные, фиксировать причину. Однократный intake, baseline, tests; не превращать specialist review в независимое повторение общего цикла.

### B3. Findings schema and adapters

Версионированный JSON Schema (локально валидируемый, без новых remote dependencies), стабильные enum и тестовые примеры. Разделить понятия:
- Finding: schema_version, finding_id, domain (visual/technical/cross), category, source observations[] (repo/ref, rule ID, raw severity/score, source path/line, tool/version), root cause (component/file/line at SHA), expected/actual, impact, severity, confidence, disposition, evidence IDs, affected routes/states/viewports, owner, minimal fix, regression cases, lifecycle status, accepted exception и verification history.
- Evidence: evidence_id, revision, phase, environment/fixture, route/state/theme/locale/viewport/zoom/DPR, browser/version, capture time/run ID, method/tool, artifact path/hash, observed metrics, coverage/limitations, result. Не записывать credentials, tokens, private data/URL query; redaction и retention явно.
- Run/coverage: planned/applicable vs observed matrix, statuses PASS/FAIL/BLOCKED/NOT_RUN/NOT_APPLICABLE/INCOMPLETE, stale flag, reason, evidence refs. UNKNOWN не PASS.

Dedup по подтверждённой причинной цепочке и affected contract, а не совпадению названия/координат. Один root cause может иметь несколько observations и consumers; не объединять независимые дефекты из-за похожего симптома. Стабильный ID сохранять между baseline/after и коммитами, source observations не терять; merge/split decisions логировать. Не перезаписывать severity при получении нового score. Source-only confirmed defect допускается при доказанной причинной цепочке и framework contract, визуальный симптом без render evidence остаётся candidate. Разделять confidence confirmed/likely/hypothesis, disposition defect/candidate/intentional/contract_gap/rejected, status open/in_progress/fixed/verified/accepted/blocked и verification outcome reproduced/not_reproduced/introduced/persistent/out_of_scope/stale. Не смешивать статусы.

Severity mapping — к Gigma P0–P3 по фактическому impact, а не числам источника: P0 catastrophic/security/data loss/primary flow completely unusable; P1 substantial correctness/availability/accessibility/core-flow regression; P2 bounded material UX/layout defect; P3 minor actionable polish. Старые S0–S3 visual labels маппить контекстно: S0 может оказаться P0 или P1, S1→P1 при существенном impact, S2→P2, S3→P3. UXUI 0=no finding, 1 cosmetic→P3 candidate, 2/3/4 оцениваются по impact; сохранять исходную severity. UI Verification даёт evidence только, UI Design ship semantics и Impeccable raw priorities — advisory inputs, не автоматический verdict. Security/technical findings не усреднять с визуальными. Intentional design и contract gap не входят в defect count; accepted exception остаётся в истории с owner/rationale/scope.

### B4. Scoring and gates

Одна Gigma Visual Score /100, текущие веса сохранить (layout20, spacing15, responsive15, typography10, alignment10, consistency10, hierarchy10, accessibility5, interaction5). Оценки по 0–4 с evidence на каждой применимой dimension. Impeccable /40,/20 и UXUI 0–4 остаются диагностическими raw source metrics, не складываются и не нормализуются арифметически в Gigma score. Определить ожидаемую матрицу **до** baseline; grade только при достаточном evidence для применимых проверок. Частичную оценку показывать явно provisional: measured points/evaluated weight, evaluated/applicable weight; полностью /100 только при полной применимой coverage. N/A с обоснованием, NOT_RUN/BLOCKED не исключать из denominator. Before/after сравнивать при равной матрице/conditions или помечать non-comparable.

Отдельные gates:
- Provenance gate — originals, dependency closure, mirror, registry/manifest versions.
- Technical gate — актуальные project typecheck/svelte-check/lint/build/test и applicable Deep Review invariants, no unresolved material blockers; тесты не ослаблять.
- Visual gate — actual browser evidence, сопоставимая matrix, score threshold (по умолчанию 90/100, проект может заранее определить другой), no unresolved high/critical findings или явное принятие допустимых исключений, no introduced regressions.
- PR gate — repository-required checks/review exact final SHA, no unreviewed blockers. Владельцем product-ready и merge остаётся человек.

Итоговые статусы определять детерминированно: BLOCKED (обязательный evidence отсутствует), CHANGES_REQUESTED (подтверждённые нерешённые дефекты), REVIEWED/PASS_WITHIN_SCOPE (только с выполненными gates). При одновременно missing evidence и confirmed defects показать обе причины, не скрывать defects за BLOCKED. Accepted exceptions не позволяют принять security/authorization/data-loss blockers вопреки обязательным правилам. Не считать documentation-only/Node unit run доказательством работы живого Svelte UI.

Done: все роли согласованы, router проверен тестами, findings schema и adapters валидируются, конфликтные примеры дают один registry/score и независимый technical gate, оригиналы не редактируются.

## 6. Итерация C — браузерный evidence engine (SDR-10–13)

Доработать собственный `scripts/probe.mjs`, wrappers, browser-verification и visual-regression. Не модифицировать vendor scripts. Переиспользовать установленный Playwright проекта или разрешённую изолированную CI dependency. Не автоматически ставить инструменты в целевой проект.

### C1. Readiness, matrix and stable capture

- Явно объявить supported diagnostic modes: layout/spacing/responsive используют общий collector; spacing проверяет реальные token values и sibling edges; responsive sweep — widths/breakpoint boundaries, а не полноценная device/zoom/touch эмуляция. Не выдавать raw DOM probes за UX/interaction/accessibility score.
- Поддержать app-defined ready selector/attribute или проверяемый безопасный fixture signal; опционально wait existing preview readiness, fonts, decoded relevant images, route identity, bounded geometry quiet window. Не использовать networkidle/фиксированный sleep как единственный критерий. Svelte SSR shell может быть видим до hydration: без app-ready proof статус evidence provisional/INCOMPLETE, не visual PASS.
- Стабильность: собрать DOM/computed styles, screenshot и повторный geometry/route/readiness fingerprint в рамках одной capture identity; detect material drift; bounded retry и явный incomplete при нестабильности. Не обещать атомарность screenshot и DOM. Сохранять оба artifacts и метаданные.
- Record exact actual viewport/clientWidth/height, DPR, browser/version, theme/locale, fixture identifier, relevant scroll/focus/ready signal, route sans sensitive query, source revision, phase. Различать declared/tested metadata и measured values. Fresh context per matrix case; для auth use isolated approved fixtures, не передавать real secrets.
- Формировать полный matrix plan from supported routes, states, viewport widths/heights, container breakpoints, theme/locale, zoom/keyboard/touch cases по применимости. Не жёстко привязываться к единому числу widths. Раздельно проверять actual interaction, focus, axe/contrast, layout shift, error/loading states с разрешённым browser workflow. Не симулировать то, чего скрипт не умеет.
- Нормализовать raw candidates: spill/overflow, nearest clipping ancestor, bounding gaps, alignment, overlaps, intentional scrolling, decoration. Достаточные доказательства + human/context confirmation → confirmed; no false positives на carousel/table/modal/optical alignment. Записывать truncation/pair budget/candidate caps.

### C2. Immutable evidence

Run directory: `<artifacts>/<run-id>/<phase>/<case-id>/` (case IDs безопасные, без traversal и secret URLs). Создавать уникальный run (atomic exclusive creation); не перезаписывать существующие baseline/report/screenshot. Before and after отдельные каталоги с manifest references; collision → explicit error. Record artifacts hashes, capture order, phase, revision, matrix signature, redaction status; report references relative paths. При частичном failure сохранить успешные результаты и failure manifest, не уничтожать baseline. Проверить права/ограничения output path, symlink/traversal, отсутствие случайной публикации. Реальные user screenshots не отправлять наружу без разрешения.

### C3. Status/exit contract

Один report schema version, deterministic exit codes: 0 = полный диагностический сбор (не отсутствие дефектов и не ship approval); 2 = INCOMPLETE/blocked evidence, 1 = invalid options/fatal/per-case execution error. Если mixed errors/incomplete — приоритет error, но case-level statuses остаются. Врапер/CI валидирует schema, cases, planned vs observed, artifact identity и status. Candidates могут существовать при exit 0; только отдельный gate подтверждённых defects решает readiness. Не принимать partial report как PASS из-за process exit. Проверить interrupted run/timeout, missing browser, empty scope, duplicate selector, blocked request, hydration timeout, truncated candidates, screenshot failure, mixed widths.

### C4. Read-only isolation and safety

GET/HEAD filtering — defense in depth, а не гарантия read-only: GET может мутировать состояние, WebSocket/service worker/popups/subframes/redirect/third-party requests не покрыты полностью. Запускать только специально подготовленный test environment с disposable fixture, без production credentials/реальных данных, без доступа к production APIs. By default same-origin fixture + явно разрешённые read-only asset endpoints; deny cross-origin navigation/egress, непредусмотренные запросы, unsafe methods, WS и service workers там, где реально поддержано Playwright version; если host не обеспечивает isolation, пометить ограничение и не запускать рискованный сценарий. Не подменять полноценную network sandbox одним route callback; документировать модель угроз. Использовать explicit consent для интерактивных действий в fixture, запрет destructive controls по умолчанию. Сохранять redacted counters, не request URLs/credentials. Тестировать redirects, subframes, background requests, POST/PUT/DELETE, WebSocket и mock state mutation, не обращаться к реальным внешним ресурсам.

Done: readiness/stability и immutable before/after подтверждены реальным Chromium fixture; incomplete не маскируется exit 0; no-write safety доказана в пределах тестируемой среды, ограничения явно задокументированы.

## 7. Итерация D — внедрение общего цикла исправлений и regression suite (SDR-04,05,06,14,15)

1. Обновить собственный SKILL.md, design-critique, layout/spacing/alignment, browser, scoring, Svelte, fix-workflow и templates с ссылками на canonical integration contract. В каждом отчёте: scope, capability, shared run/registry ID, findings with source/evidence, owner, before/after score+coverage, independent technical gate, open/blocked/accepted IDs, final SHA и test results. Не переименовывать исходные references.
2. Один fix owner на причинную группу. Порядок: technical safety/invariants → shell/scroll ownership → tokens/shared component variants → route exceptions → polish. Если исправление visual предполагает reactivity, API/SSR/security изменения, передать техническому специалисту, разрешение на расширение scope не подразумевается. Разрешить связные крупные батчи, фиксировать impact map, test before/after, не дублировать коммиты и проверки; после каждого батча обновлять registry/evidence. При blocker одной группы продолжать независимые.
3. Подключить adapters и evaluator к реальному использованию: executable validator/schema, normalized observations/dedup/coverage/score/gates (использовать уже доступный runtime, без лишних deps); fixtures for all source types. Не выдавать наличие JSON Schema или Markdown сценария за исполняемую интеграцию. Если automated adapter конкретного upstream невозможен, обеспечить валидируемый manual mapping с обязательной исходной записью, явно отмечать ограничения.
4. Добавить тесты к существующей Python suite и отдельный Node/browser job в `.github/workflows/validate.yml` без отключения существующих jobs. Pin Node/Playwright versions и lockfile для изолированных test fixtures, cache только если корректен; Chromium install в CI, не в пользовательском проекте. Unit tests выполняются всегда; browser fixture job не silently skip, обязательный gate при UI tooling changes. На GitHub-only сессии проверять реальные CI logs/jobs по SHA, а не имитировать локальный запуск. Сохранить Windows marketplace acceptance.
5. Добавить реальный минимальный Svelte/SvelteKit fixture с pinned версиями (legacy Svelte 4 и Svelte 5/run es там, где применимо; отдельные fixtures или workspace с явным lock), отличающий SSR shell от hydrated ready state, responsive shared layout, long content/empty/error/modal/focus. Запускать актуальные svelte-check/build и browser suite для fixtures; не утверждать проверку всех чужих проектов по fixture. Не вводить forced migration.

### Исполняемые acceptance scenarios (добавить положительные и отрицательные)

| ID | Сценарий | Проверяемый результат |
|---|---|---|
| A01 | Пропал donor file, удалён и из inventory | Expected pinned manifest выявляет loss; gate fail |
| A02 | Изменён byte/mode, Windows EOL, отсутствует mirror file | Provenance/byte parity fail |
| A03 | Missing ui-design rule/schema, renamed SKILL link | Resolver находит dependency или выдаёт explicit blocked |
| B01 | Один overflow из grid min-content обнаружили UI Audit, Impeccable и Deep Review | Один root-cause finding, все source observations, один owner, все affected cases |
| B02 | Два независимых дефекта с похожими bbox | Раздельные findings; нет false dedup |
| B03 | Impeccable запрещает nested cards, approved dashboard использует их | Intentional/advisory, нет неразрешённого редизайна |
| B04 | UXUI severity 4, исходный P3, подтверждённая потеря основного flow | Impact-based priority + raw source severities; disagreement recorded |
| B05 | Высокий visual score, технический security/SSR blocker | Technical gate fail; overall not ready |
| B06 | Missing browser/partial coverage/N/A | NOT_RUN/INCOMPLETE, provisional score; нельзя получить complete /100 |
| B07 | Review-only, fix-mode, new scope, no agents, GitHub-only | Нет правок в read-only; не повторять согласие на in-scope; запрет внешних эффектов; честный fallback |
| B08 | Design→Deep→Design handoff | No recursion; reused intake/matrix; один lifecycle и registry |
| B09 | Official Svelte reference mismatch / version-specific feature unavailable | Parity check fail; не предлагать неподдерживаемый API |
| C01 | SSR shell видим, hydration задержана, fonts/images late | До ready — incomplete; после — стабильная evidence pair |
| C02 | DOM меняется между measurement и screenshot | Drift detected, bounded retry или incomplete |
| C03 | Повторный запуск в тот же baseline path | Baseline bytes сохранены, новый run или explicit error |
| C04 | POST, redirect, third-party, WS, popup/subframe, production target | Изолированный fixture; blocked operations; ограничения доказаны и записаны |
| C05 | Root overflow, intentional nested scroll, overlay overlap | Real candidate detection; context separates intentional |
| C06 | Partial widths, invalid selector, timeout, screenshot failure | Correct per-case state и exit code; report/manifest сохраняются |
| D01 | Исправление shared token затрагивает несколько маршрутов | Все affected consumers проверены; no new confirmed regressions |
| D02 | UI Audit verify out_of_scope / stale evidence / changed revision | Не считается fixed/verified; gate incomplete |
| D03 | Reactivity/SSR invariant нарушен CSS/layout исправлением | Deep gate ловит регрессию; rollback/repair and recheck |
| D04 | Не запущен required CI/browser test, внешний reviewer отсутствует | NOT_RUN/BLOCKED, self-review обозначен; не объявлять готовность |

## 8. Итерация E — финализация и проверка готовности

После A–D провести self-review отдельными проходами: provenance/licenses; routing/permissions; schema/scoring; Svelte semantics; browser safety/evidence; CI/windows compatibility; user-facing workflow. Независимый reviewer — только если доступен и авторизован. Проверить текущие GitHub comments/reviews и все required jobs, исправить подтверждённые блокеры, повторить review gate. Не выдавать self-review за независимое ревью. Не ждать бесконечно недоступный reviewer: зафиксировать remaining gate, сделать доступные проверки, не объявлять release ready.

Согласованно поднять версию `svelte-design-review` в двух manifests до 1.1.0 после реализации. Если обновляются deep-review/development-workflow/frontend-workflow skill files, поднять их собственные versions синхронно в обоих манифестах и обновить соответствующие mirrors/registry там, где необходимо; не менять unrelated versions. Обновить AGENTS, UPSTREAM, источники, docs и PR body по фактическому результату. Сохранить существующий PR и все оригиналы. Новые файлы сравнить с актуальным base/head, исключить unrelated diff, binary/line-ending losses, проверить Windows path/marketplace discovery.

### Проверки перед сдачей (фактический результат, не checklist по обещаниям)

```bash
bash sync-codex.sh
bash sync-codex.sh
git diff --exit-code -- .codex
python -B validate_plugin.py
python -B -m unittest discover -s tests -p "test_*.py"
python -B -m unittest discover -s plugins/development-workflow/tests -p "test_*.py"
node --test plugins/svelte-design-review/skills/svelte-design-review/scripts/tests/probe.test.mjs
# Плюс новый contract/integration suite, pinned Chromium fixtures
# и существующие required CI jobs на exact final SHA.
```

Команды запускаются только там, где реально доступен авторизованный runtime. При работе через GitHub connector не подменять команды статическим чтением; результаты брать из реальных CI jobs. Обязательные browser tests включать явным флагом/CI runner, assert отсутствие skip, зафиксировать actual versions. Не выводить private fixture data в CI logs. Для других проектных команд использовать обнаруженные package scripts.

### DoneWhen

- Все обязательные SDR-01–16 закрыты доказательствами, либо конкретный unresolved blocker отмечен (при blocker задача не ready).
- Полнота исходников проверена относительно pinned upstream trees; оригиналы 134/134 из исходной версии сохранены, добавленные деревья и внешние dependencies учтены, никаких незадокументированных пропусков. Canonical/mirror совпадают, существующие файлы не удалены без разрешения.
- Единственный active визуальный entrypoint; ни один archived workflow автоматически не исполняется; router выбирает правильный scope без циклов; сохранена самостоятельность deep-review.
- Единый registry/adapters/evidence/score/gates реально валидируются, включая отрицательные случаи; technical blocker нельзя скрыть visual score или усреднением.
- Исправления probes и readiness проверены реальными browser tests, before/after не перезаписываются, incomplete не принимается как PASS, safety limitations задокументированы.
- Версии/маркетплейсы/зеркала и CI exact final SHA проверены; review gate выполнен или явно blocked; final report указывает changed files, commits, evidence, реальные статусы tests, остатки и причины.
- Без merge в main и без декларации product-ready вместо владельца.

## 9. Прогресс реализации

- [x] A — восстановлены исходники и зафиксирован dependency closure (external runtime execution остаётся NOT_RUN)
- [x] B — реализован общий контракт, валидируемый manual mapping, routing и conflict resolution (native donor adapters не запускались)
- [x] C — доработан browser evidence engine, Chromium fixture прошёл на проверенной ревизии
- [x] D — подключены fix lifecycle, contract suite и реальные Svelte 4/5 fixtures; проверка exact final SHA обязательна
- [ ] E — финальное ревью, версии, синхронизация и проверка required gates

Обновлять progress по фактическим результатам с commit/evidence links. При блокерах фиксировать точный неподтверждённый критерий и продолжать независимые этапы. Не отмечать выполненным только потому, что написан план.


### Зафиксированные результаты реализации

- A: [1dab582](https://github.com/Artypoul/Gigma_skills/commit/1dab58239bc90fe2aab5c69e126ee2aef2906243), [f12606c](https://github.com/Artypoul/Gigma_skills/commit/f12606c20f809d62b0079b8a8a4ac0da4e2608bd) — 375 архивных оригиналов + 8 inventories в каждой копии; 134/134 первоначальных оригиналов сохранены. Git tree: 766 архивных путей, 0 расхождений SHA/mode/size, 422/422 canonical/mirror, 0 удалённых файлов относительно 85c2025. Link-only источники и external runtime pins задокументированы.
- B: [c63e22c](https://github.com/Artypoul/Gigma_skills/commit/c63e22cb481a4d039ea3df25dc7e9f1260ba2f2c) — unified registry, evidence/severity contract, router, ownership, manual mapping.
- C: [eff6072](https://github.com/Artypoul/Gigma_skills/commit/eff607226a20098679494ae746f0ee0015f635c0) — isolated loopback probes, readiness, immutable evidence.
- D: [cf0e1e3](https://github.com/Artypoul/Gigma_skills/commit/cf0e1e324b40da8c4d61776490020eff479ddd96), [95d91fc](https://github.com/Artypoul/Gigma_skills/commit/95d91fc6a6033f1f8d08be2bdaeb7fe740364188), [9eda696](https://github.com/Artypoul/Gigma_skills/commit/9eda696d41c72bb023a9b543396a349802cf8a6a) — fixtures, gate hardening, CI and synchronized versions.
- Evidence on f12606c: [CI run 46580175366](https://github.com/Artypoul/Gigma_skills/actions/runs/46580175366) — contract, Chromium, Svelte 4, Svelte 5, Windows marketplace acceptance completed successfully. Other jobs were in progress when recorded. These results are not a claim about a newer commit.
- E remains open: re-run exact-head CI after manifest path hardening; independent Codex review is blocked by [usage limit](https://github.com/Artypoul/Gigma_skills/pull/98#issuecomment-7300296952). No release-ready claim, no merge. External native runtimes remain pinned references, not executed. Browser isolation is not an OS sandbox; no real target application is certified by fixtures alone.
