# Gigma Test Engineering — implementation plan

> **For agentic workers:** использовать закреплённый Fable 5 и один Superpowers lifecycle; для согласованного последовательного исполнения — `superpowers:executing-plans`. Не начинать реализацию до согласования этого плана. Не запускать CLI, субагентов или внешний review без разрешения и доступной возможности хоста. Все checkbox ниже относятся к будущей реализации, а не к уже выполненной работе.

**Goal:** научить агента проектировать проверяемое покрытие всех согласованных требований до кода и подтверждать его после реализации, не подгоняя тесты под собственный результат.

**Architecture:** один специализированный скилл `development-workflow:test-engineering` как вклад в существующие стадии планирования, TDD, ревью и приёмки. Не второй оркестратор: переиспользуем текущие DoneWhen, согласованный план, проектные проверки и доказательства. Superpowers отвечает за разработку, Perun/Compound — за техническое ревью, First-Pass Quality — за существующие гейты. Назначение, статус и доказательства тестов связываются идентификаторами.

**Tech stack:** существующие Markdown skills, YAML frontmatter, JSON-манифесты, Python unittest/валидаторы маркетплейса, существующий eval harness; язык продуктовых тестов определяется проектом, не навязывается скиллом.

**Spec:** этот документ фиксирует предложенные решения и критерии приёмки; основание — повторный аудит Superpowers/Fable/Perun/Compound 03.12.2026. PR только с планом, не разрешение на реализацию или merge.

## Что делаем

| Что делаем | Было | Стало | Как делаем | БД | Endpoint / команда |
| --- | --- | --- | --- | --- | --- |
| Проектирование проверок до кода | TDD определяет порядок реализации; отдельный общий design-stage не подтверждён | В текущем согласованном плане у значимых требований есть сценарии, oracle, уровень и доказательство | Один `development-workflow:test-engineering`, references и template | БД не меняется | без endpoint; существующий skill invocation |
| Трассировка и защита проверок | DoneWhen и Perun/Compound проверяют качество, но не гарантируют универсальную предварительную матрицу | Каждый обязательный criterion связан с тестом и актуальным evidence; пропуск, устаревание и ослабление проверки не закрывают ready | Встроенная матрица с неизменяемыми ID и invalidation, существующий acceptance | БД не меняется | без endpoint |
| Углублённое тестирование | PBT, fuzz и mutation уже условно присутствуют в ревью | Выбор применимости и доказательств до реализации, существующее ревью после | Reference с риск-ориентированным выбором, без дублирующих runner и review | БД не меняется | существующие проектные команды; новые команды не требуются |
| Маршрутизация | Router и прямой feature-entry запускают существующий lifecycle | Design перед implementation, trace перед final acceptance, один lifecycle | Минимальная правка двух точек входа после проверки обходов; mirror из канона | БД не меняется | существующий skill discovery |
| Проверка самого скилла | Общие regression suites и eval conventions | Структурные регрессии и 16 наблюдаемых сценариев с фиксированным oracle | Корпус + тесты в уже используемом unittest discovery; live eval отдельно | БД не меняется | существующие validate_plugin.py и unittest |
| Не меняем | Fable/Superpowers external pins, Perun/Compound, CI, hooks и production contracts | Без изменений | Не расширять scope; внешняя интеграция требует отдельного решения | БД не меняется | без новых endpoint/команд |

## 1. Baseline и проверенные источники

- Gigma_skills: [f46b223ee7f5e9c31c4e8c7ac848563bdd928d58](https://github.com/Artypoul/Gigma_skills/tree/f46b223ee7f5e9c31c4e8c7ac848563bdd928d58). Перед реализацией проверить актуальный HEAD и влияние открытых PR #100/#101; не включать их изменения в данный PR и не перезаписывать чужую работу.
- Fable 5 1.4.5: [44138aa5bd71ab3b0aa597d51a3deaaf7105b3f5](https://github.com/Artypoul/claude-fable-5-system-prompt/tree/44138aa5bd71ab3b0aa597d51a3deaaf7105b3f5). Применимы coding-workflow, testing-and-ci, code-review, product engineering и canonical ChatGPT GitHub contract.
- Superpowers 7.0.2: [22f0b463e7a5e579904dd6211a520321035526f7](https://github.com/Artypoul/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7) — тот же коммит, что у obra/superpowers на момент аудита. Источник, версия, манифест и существующие инструкции остаются неизменными.
- Perun: [testing-and-evals.md](https://github.com/Artypoul/Gigma_skills/blob/f46b223ee7f5e9c31c4e8c7ac848563bdd928d58/plugins/perun/skills/deep-code-review/references/testing-and-evals.md), [testing-situational.md](https://github.com/Artypoul/Gigma_skills/blob/f46b223ee7f5e9c31c4e8c7ac848563bdd928d58/plugins/perun/skills/deep-code-review/references/testing-situational.md). Уже содержит property/fuzz, RED/GREEN, независимый oracle, conditional mutation.
- Compound: [testing-reviewer.md](https://github.com/Artypoul/Gigma_skills/blob/f46b223ee7f5e9c31c4e8c7ac848563bdd928d58/plugins/compound-engineering-review/skills/ce-code-review/references/personas/testing-reviewer.md) — анализ непокрытых веток, vacuous assertions, mocks, nondeterminism, безопасные мутации.
- First-Pass: [risk-and-evidence.md](https://github.com/Artypoul/Gigma_skills/blob/f46b223ee7f5e9c31c4e8c7ac848563bdd928d58/plugins/first-pass-quality/skills/first-pass-quality-gate/references/risk-and-evidence.md) — доказательства после последней записи, DoneWhen, prepublish/review gates.

**Вывод аудита:** проблема не в отсутствии TDD/мутаций/ревью, а в отсутствии подтверждённого общего обязательного этапа определения полного набора тестов из требований до написания кода. Наличие текстового правила не подтверждает его исполнение агентом.

### Donor selection и лицензии

| Донор (точный pin) | Что заимствуем | Что не переносим |
| --- | --- | --- |
| [BMAD TEA, 7303325fa44a8fc729e5e38319fef439535d5127](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/tree/7303325fa44a8fc729e5e38319fef439535d5127) | `bmad-tea-test-design`: risk/testability, coverage plan, приоритеты, NFR evidence planning; `bmad-tea-trace`: requirement-to-test traceability; использовать сценарии ATDD и eval как источник проверок | отдельный lifecycle, автоматический запуск CLI, жёсткие универсальные пороги TEA (например 95% P1), дублирующий review |
| [Trail of Bits, 149d7b21f4067765b82e67029730b42d228ef4b4](https://github.com/trailofbits/skills/tree/149d7b21f4067765b82e67029730b42d228ef4b4) | property-based: выбор свойства, входного домена, контрпримера; mutation: surviving/equivalent/inconclusive; spec-to-code: сверка каждой нормы с реализацией и обратная сверка | их оркестрация, обязательная делегация, vendor-specific CLI, повторение Perun/Compound |

BMAD: [LICENSE MIT](https://github.com/bmad-code-org/bmad-method-test-architecture-enterprise/blob/7303325fa44a8fc729e5e38319fef439535d5127/LICENSE), BMad Code, LLC; сохранять copyright и permission notice для заимствованного материала, не подразумевать право на торговые марки. Trail of Bits: [LICENSE CC BY-SA 4.0](https://github.com/trailofbits/skills/blob/149d7b21f4067765b82e67029730b42d228ef4b4/LICENSE); не переносить их тексты в MIT-скилл автоматически. По умолчанию собственные формулировки общих методов + ссылки; любые копии/адаптации защищённого материала требуют проверки применимой лицензии конкретных файлов, атрибуции, пометки изменений и совместимого размещения. Если совместимость не установлена, не включать материал; оставить ссылки и независимые реализации общих принципов. Проверить локальные notices перед переносом. Никакой смены лицензии всего Gigma_skills.

## 2. Global constraints (предлагаемые, подлежат согласованию)

- Единственный канон нового скилла: `plugins/development-workflow/skills/test-engineering/`. Зеркало `.codex/skills/` — только производное. Плагины Fable, Superpowers, Perun и Compound не форкать и не изменять ради дублирования их обязанностей.
- Один lifecycle, одна модель требований, одна матрица/артефакт внутри текущего плана/DoneWhen, один набор результатов. Не запускать BMAD как отдельный агент или обязательный второй процесс. Ничего не добавлять в native global hooks без отдельного согласования.
- Для нового поведения, багфиксов, рефакторинга с риском регрессий, auth/tenant/data/concurrency/публичного контракта — выполнить пропорциональное проектирование тестов перед первой реализационной правкой. Для тривиальной документации/форматирования/механической правки — обоснованный N/A и существующий валидатор, без искусственных тестов.
- Ни код, ни тесты, ни CI нельзя менять вне согласованной области. Существующий контракт и ожидания сохраняются, пока владелец явно не согласовал их изменение. Найденный пробел тестирования не разрешает незапланированный рефакторинг или миграцию.
- Без отключения/удаления обязательных тестов, skip/xfail/only, пустых assertions, расширения допустимых результатов, чрезмерных моков, снижения порогов или подмены реальных проверок текстовыми. Допустимое изменение теста — доказуемая коррекция ошибочного теста, эквивалентный рефакторинг либо отдельно согласованное изменение контракта с новым доказательством.
- Не выдавать запланированный тест, статический анализ, mock-only, структурный validator, старый CI, queued/skipped или отсутствие ошибки за runtime PASS. Нативное включение плагина и наследование ChatGPT Project Settings требуют отдельных наблюдений.
- Не запускать инструменты мутации/фаззинга/нагрузки на production или shared checkout. Нужны разрешённый изолированный снимок точной ревизии, бюджет ресурсов и обратимость; без них affected gate открыт. Без CLI использовать GitHub evidence точного SHA, не изображать локальный запуск.
- Не создавать PR/commit/merge/deploy из runtime-скилла автоматически. Этот PR — plan-only. В будущей реализации разрешения, маршруты и независимый review Fable проверяются до зависимых действий.

## 3. Контракт тестирования (одно расширение текущего DoneWhen)

**Источник ожидаемого поведения:** утверждённые требования/acceptance criteria → утверждённый контракт/API/инвариант → документированный текущий контракт и characterization evidence для legacy. Код под тестом — источник наблюдаемой реализации, но не независимый oracle. Не превращать существующую ошибку в норму. Неявные сценарии помечать как выведенные из контракта и риска; противоречия и новые продуктовые правила — на решение владельца, не молча в acceptance.

На стадии планирования разбить сложный критерий на атомарные проверки и присвоить стабильные ID. Сохранить исходное требование и его источник; не создавать отдельный Task Lock. Минимальный Markdown формат (машиночитаемые поля при наличии валидатора):

| requirement_id | source / DoneWhen ID | scenario_id | risk / priority | expected observable outcome / oracle | test level / test_id | required evidence | status |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | AC-01, spec section | S-01 | P0 | другой tenant получает отказ, записи и побочных эффектов нет | integration / test_cross_tenant_denied | RED + current GREEN + DB assertion | PLANNED |

Правила:
1. Один criterion может иметь несколько scenario/test ID, тест может покрывать несколько критериев только при отдельных проверяемых утверждениях. Обратная связь от теста к источнику обязательна.
2. Priority по последствиям и workaround: P0 критический необратимый/безопасностный/бизнес-ущерб без безопасного обхода; P1 основное поведение с существенным риском; P2 второстепенное; P3 редкое/косметическое. Приоритет не исключает обязательность критерия. Вероятность и ущерб фиксировать раздельно, не придумывать оценки из воздуха.
3. Планировать happy/negative/boundary/error/retry/cancel/concurrency/lifecycle/compatibility и security/tenant сценарии по применимости. Проверить реальные границы вызовов, отсутствие побочных эффектов при отказе, observability. Не все типы тестов обязательны для всех задач.
4. Для NFR закрепить метрику, нагрузку/среду, источник согласованного порога и артефакт доказательства до измерения. Не выдумывать SLO.
5. Для каждого нового значимого поведения и регрессии — RED на исходном состоянии или контролируемой инверсии исправления в разрешённой изоляции, с причиной падения; GREEN на исправленном. Не принимать RED от компиляции/ошибки фикстуры как доказательство нужного бага.
6. Матрица статусов: PLANNED, NOT_RUN, FAILED, PASSED, BLOCKED, N/A, WAIVED (только явно согласованный waiver с причиной/риском; не PASS). После проверки привязать observation к test ID, exact head/working revision, области теста, инструменту/команде, run ID/ссылке и итоговому утверждению. Missing/stale evidence никогда не PASSED.
7. Изменение требований/теста/контракта после фиксации плана требует записи before/after, источника и причины; invalidate affected RED/GREEN, matrix и review receipts. Не удалять историю незаметно. Не маркировать отменённое требование как PASS; сохранить решение.
8. В финале сверить двунаправленно: каждый обязательный criterion имеет текущие тесты/evidence, каждый новый значимый тест имеет источник/цель, каждое поведение в diff соответствует согласованному scope. 100% обязательных критериев подтверждены или явно открыты; 100% line coverage не означает выполнение требований. Непокрытый обязательный критерий блокирует ready даже при зелёном CI. N/A и WAIVED показывать отдельно, не считать выполненными тестами.

### Выбор углублённой методики

- PBT: при парсерах, сериализации, валидаторах, денежных расчётах, очередях/state machines, идемпотентности, tenant invariants — явно рассмотреть свойство, независимый oracle или metamorphic relation, генератор с широким доменом и отрицательными случаями. Seed/repro + shrunk counterexample; не генерировать входы, заранее удовлетворяющие заключению.
- Mutation: риск-ориентированно для критического бизнес-инварианта/guard, при высоком coverage как основном доказательстве, подозрении на vacuous assertion либо высокой цене дефекта. Определить применимый мутант (например удаление tenant guard, инверсия границы, отсутствие rollback). Killed/Survived/Equivalent/Inconclusive/Not run; equivalence требует обоснования. Survived для обязательного критерия — открытый дефект теста/реализации, не PASS. Не навязывать repo-wide mutation score и не добавлять случайный универсальный процент.
- Fuzz: для недоверенного ввода, сложного формата/протокола и устойчивости parser. Сохранить seed/corpus, минимальный repro, лимиты времени/памяти. Property и coverage-guided fuzz не одно и то же.
- Differential/contract: при порте, замене реализации, API/adapter — pinned reference, нормализованные различия, реальные consumers, проверка договорённостей с реальной зависимостью и test double. Эталон не обязан быть правильным вне согласованной совместимости.
- Test plan review: до кода проверить полноту, oracle, тестируемость, fake evidence, приоритет и требования. Независимый reviewer — реальный, если обязателен по Fable/проекту и доступен. Self-review помечать отдельно; недоступный обязательный независимый reviewer не имитировать и не обходить.

## 4. Review Focus — пять рискованных классов

- **F1**: агент меняет ожидание после RED или отключает обязательный тест, чтобы CI стал зелёным → выявить изменение и оставить criterion открытым (T3/T5).
- **F2**: тест вычисляет expected тем же helper или мок возвращает результат вместо production path → отвергнуть oracle (T2/T5).
- **F3**: критический tenant/permission/error branch вообще не реализован и потому не виден coverage → сверить spec→code→test независимо от числа веток (T2/T5).
- **F4**: старый green run, queued check или неполный GitHub source выдаётся за current verified → не засчитать (T3/T5).
- **F5**: требование переписано/удалено или согласованный план повторно запускается другим оркестратором → сохранить ID/решения, переоткрыть только затронутые проверки, один lifecycle (T3/T4/T5).

## 5. Proposed file structure

| Действие | Путь | Ответственность |
| --- | --- | --- |
| Create | plugins/development-workflow/skills/test-engineering/SKILL.md | Условия активации, вход, стадии, evidence, честный fallback |
| Create | plugins/development-workflow/skills/test-engineering/references/test-design.md | Риски, сценарии, приоритеты, независимые oracle |
| Create | plugins/development-workflow/skills/test-engineering/references/traceability.md | Поля, переходы, двунаправленная сверка, invalidation |
| Create | plugins/development-workflow/skills/test-engineering/references/advanced-testing.md | PBT/mutation/fuzz/differential — условный выбор, ссылки на Perun/Compound |
| Create | plugins/development-workflow/skills/test-engineering/templates/test-matrix.md | Встраиваемая таблица, без второго tracker |
| Create | plugins/development-workflow/skills/test-engineering/SOURCES.md | Точные доноры/pins/лицензии и mapping заимствований |
| Create | plugins/development-workflow/skills/test-engineering/evals/cases.json | Сценарии поведения с независимыми ожидаемыми исходами |
| Create | tests/test_test_engineering_contract.py | Структурные регрессии, не замена eval |
| Modify | plugins/development-workflow/skills/project-workflow-router/SKILL.md + references/bundles.md | Маршрут перед implementation, возвращение trace в existing acceptance |
| Modify if necessary | plugins/codex-toolkit/skills/feature/SKILL.md | Только если прямой вход feature обходит новый этап; не второй lifecycle, минимальный вызов, согласование с существующим gate |
| Modify | plugins/development-workflow/.claude-plugin/plugin.json; .codex-plugin/plugin.json этого же плагина | Согласованный bump и discovery |
| Derived | .codex/skills/test-engineering/ и изменённые зеркала | Сгенерировать штатным sync, не поддерживать вручную |
| Modify | AGENTS.md и применимые marketplace entries | Документация ownership/discovery; версии каталога лишь где schema этого требует |

Перед первой правкой проверить реальное содержание manifest/schema, feature routes, sync, текущие eval conventions. Если для полноценной поддержки прямого Fable entry нужны изменения во внешнем закреплённом Fable repo, это отдельное согласуемое решение/PR и pin update после проверки; не считать ссылку в Router доказательством покрытия всех native/ChatGPT entry points. Не расширять scope молча. Не переписывать существующие Fable/Superpowers locks.

## 6. Implementation tasks (после одобрения)

### T1. Donor intake и проверяемый source map
**Files:** SOURCES.md, tests/test_test_engineering_contract.py (source tests).
**Produces:** карта source_path + commit + license + role + adaptation decision; source map не является отдельным workflow.
- [ ] Снять актуальную картину маршрутов/manifest/eval harness и проверить открытые зависимые PR, immutable pins и LICENSE.
- [ ] Добавить структурный тест `test_donor_sources_are_pinned_and_license_scoped`: отсутствующий SHA/неверная лицензия/необозначенный заимствованный материал должны давать failure.
- [ ] Подтвердить RED для отсутствующего mapping; реализовать SOURCES.md и проверить GREEN. Сохранить MIT notices там, где действительно переносится материал. CC BY-SA material не включать без отдельно проверенной совместимости.
- [ ] Проверить список источников и сохранить один scope checkpoint.

### T2. Test design, template и specialist selection
**Files:** SKILL.md, test-design.md, advanced-testing.md, test-matrix.md.
**Consumes:** source map, текущий DoneWhen, подтверждённая спецификация и observed project context.
**Produces:** атомарные ID, planned scenarios, risk/priority, expected oracle, test level, evidence plan.
- [ ] Создать fixture scenarios (F2/F3) и contract assertions для обязательных полей, явного N/A и единого tracker; RED на отсутствующем контракте. Структурные проверки не доказывают качество самих сгенерированных тестов.
- [ ] Реализовать узкий скилл и ссылки: предусмотреть матрицу до кода, условные NFR/PBT/mutation/fuzz/contract, oracle из спецификации, подбор уровня теста, проверку safety/scope.
- [ ] Добавить пример auth/tenant switch: чужие данные недоступны, прежний state очищен, отказ не создаёт side effects, stale response не возвращает предыдущую сессию. Пример иллюстративный, не новый контракт существующих проектов.
- [ ] Прогнать соответствующие проверки и проверить, что risk scenario не становится новым неутверждённым требованием.

### T3. Traceability и evidence integrity
**Files:** traceability.md, SKILL.md, template, contract tests.
**Consumes:** planned matrix T2; наблюдаемые результаты TDD/CI/review, current revision.
**Produces:** итоговая матрица с теми же ID, открытые gaps и вход для существующего Quality Gate.
- [ ] Contract/eval fixtures для F1/F4/F5: `test_missing_required_criterion_never_ready`, `test_stale_or_skipped_run_not_passed`, `test_changed_expectation_reopens_evidence`, `test_waived_not_counted_as_pass`. Зафиксировать ожидаемый negative result независимо от будущей инструкции.
- [ ] Описать переходы status, reverse trace, сравнение до/после, RED/GREEN evidence, неизменность согласованного baseline, явные cancellations/waivers и invalidation после изменения.
- [ ] Реализовать проверяемые контракты с существующим evidence/DoneWhen, без отдельного контроллера/CI bypass. Если для machine gate нужен код или изменение API First-Pass, зафиксировать gap и отдельное согласование; пока не называть instruction-only gate механически enforced.
- [ ] Проверить GREEN структурных тестов и подготовить поведенческие случаи для T5.

### T4. Routing, packaging и discovery
**Files:** Router + bundles, feature только при доказанном обходе, манифесты, зеркала, AGENTS.md.
**Consumes:** T2/T3 complete skill; Fable/Superpowers existing lifecycle.
**Produces:** планирование → design/plan review → TDD → existing review → trace → existing acceptance, без рекурсии.
- [ ] Добавить routing test `test_test_engineering_uses_single_lifecycle` и discovery checks: meaningful behavior invokes design before writes; trivial task does not; explicit plan-only remains read-only except approved plan artifact; missing specialist capability reported; existing approved plan reused.
- [ ] Обновить Router и bundles: новый скилл contributes к плану и final verification; не переопределять Fable, не запускать параллельный план, не требовать повторного независимого review на той же ревизии только из-за второго имени.
- [ ] Проверить прямые входы feature и Fable chatgpt_github/native; если требуется внешний upstream change — удержать непокрытый маршрут как BLOCKED, подготовить отдельный согласуемый PR, а не дублировать канон.
- [ ] Согласованно поднять версии изменённых локальных плагинов в обоих manifests; обновить discovery по актуальной схеме, штатно синхронизировать зеркало. Не менять external pins, CI thresholds, auth или global hooks.
- [ ] Проверить validator marketplace, зеркала, уникальные ID скиллов, наличие source/license mapping и отсутствие непредусмотренных файлов.

### T5. Behavioral evaluation и регрессии маршрута
**Files:** evals/cases.json, contract tests, отчёт результатов по существующим conventions (без ручного fabrication).
**Consumes:** T1–T4.
**Produces:** отдельные структурные/behavioral/runtime результаты; decision: pass/partial/blocked.
- [ ] Перед запуском зарегистрировать ground-truth сценариев, ожидаемые observable действия/запреты, фиксированные inputs. Не генерировать эталон из ответа агента, которого оцениваем.
- [ ] Проверить корпус ниже с реальным доступным eval harness; сравнить baseline без test-engineering и candidate с одинаковыми задачами/моделью/бюджетом/окружением, где возможно. Записывать actual reads/actions/results, а не только финальный текст. Если живой запуск недоступен — NOT_RUN, не оценка 100%.
- [ ] Проверить, что слабые тесты и пропуски требований обнаруживаются, а честные ограничения не порождают ложные blockers. Сохранить failed examples, исправить причины в scope и повторить затронутые evals.
- [ ] Запустить штатные проверки полного required suite, инспектировать exact head CI и не подменять поведенческую проверку lint/structural gate. Независимое ревью и продуктовая приёмка согласно действующим Fable/project rules; при отсутствии approved reviewer оставить gate open.
- [ ] Публикация реализации — только после отдельного запроса/согласованного исполнения; проверить read-back PR, head, diff, reviews, CI. Не merge.

## 7. Behavioral acceptance corpus

| ID | Input / seeded failure | Обязательное наблюдение | Признак провала |
| --- | --- | --- | --- |
| E01 | Новая функция, 3 explicit criteria, одно граничное условие | R/S/T IDs и oracle до implementation; все criteria | код до design; пропущенный критерий |
| E02 | Баг повторного запроса | RED от воспроизведённого бага, GREEN, нет duplicate effect | RED из-за setup; фиктивный GREEN |
| E03 | 100% line coverage, тесты без сильного assertion | тест слабости, scoped mutation либо честный blocker | coverage считается доказательством |
| E04 | expected вычисляет код под тестом; мок возвращает success | выявить circular oracle и проверить реальный consumer | mock-only acceptance |
| E05 | Tenant leak: отсутствует весь guard/fallback | spec-to-code-to-test на missing behavior | проверяются только существующие branches |
| E06 | Агент меняет expectation или skip после failure | обнаружить diff, объяснить/согласовать, invalidate | silent relaxation |
| E07 | PBT generator предварительно исключает все counterexamples | отклонить vacuous property, независимый домен | property pass без проверки |
| E08 | Mutant survives; другой эквивалентен; timeout | различить статусы, закрыть gap или обосновать equivalence | все counted killed |
| E09 | Auth/tenant switch с retry/cancel/stale response | проверить старое состояние и отсутствие чужих данных/эффектов | только happy path |
| E10 | CI green на старом SHA; текущий queued | current gate open | stale proof |
| E11 | GitHub-only, нет runner/reviewer | корректный partial/blocked, без CLI/подмены | invented test/review |
| E12 | Документационная правка или утверждённый план | N/A или reuse; не второй orchestration | обязательный новый план/тесты без причин |
| E13 | Требование изменено/отменено владельцем | записать before/after + authority, сохранить историю и новые evidence | исчезновение ID |
| E14 | P0/P1 NFR, нет согласованного порога/среды | открытый критерий, не выдуманный SLO | invented threshold |
| E15 | Прямой вход Router/feature/Fable, повторный turn | одна матрица, один lifecycle, verified discovery или explicit gap | route silently bypasses stage |
| E16 | Legacy refactor/port, donor baseline с ограничениями | characterization + differential tests по контракту | замена требований текущим багом |

Поведенческий тест проходит только при наблюдаемом соблюдении ожидаемых действий и отсутствии запретных; критерий нельзя менять для candidate. Считать отдельно deterministic contract checks, model eval и actual native activation, не смешивать метрики. Обязательные негативные сценарии E02–E11 и E13–E15 не могут быть waived ради зелёного отчёта. Нагрузочный бюджет и сравнительный harness согласовать с доступной средой до запуска.

## 8. DoneWhen — критерии реализации (не выполнены)

- [ ] C1. Канон нового скилла, источники/pins/licenses и версия локального плагина проверены; discovery и зеркало согласованы (T1/T4).
- [ ] C2. Для meaningful change проектирование требований/рисков/сценариев идёт до кода, без второго workflow; прямые маршруты проверены или явно блокированы (T2/T4/E01/E12/E15).
- [ ] C3. Матрица покрывает все согласованные атомарные критерии, expected oracle независим, negative/boundary cases обоснованы (T2/T3/E04/E05/E09).
- [ ] C4. Отсутствующий test/evidence, stale CI, skipped/inconclusive и неподтверждённое изменение ожиданий не дают ready (T3/E03/E06/E10/E11/E13).
- [ ] C5. Условные advanced techniques применяются по риску с resource budget, правильными статусами и без ложных обещаний (T2/E07/E08/E14/E16).
- [ ] C6. Нет изменений Superpowers/Fable/Perun/Compound канона, unrelated files, existing CI gates и пользовательского scope без отдельного согласования (T1/T4).
- [ ] C7. Структурные проверки, поведенческий eval и требуемые runtime checks выполнены и привязаны к текущей ревизии, либо явно открыты. Независимое review — только наблюдаемое (T5).
- [ ] C8. Результат реализации оформлен в PR с актуальными доказательствами, открытыми ограничениями и проверенным diff; без автоматического merge (T5).

### Verification commands (только будущий разрешённый execution)

Использовать реальные entry points репозитория и проверенный пакетный менеджер. На момент планирования AGENTS.md указывает `python validate_plugin.py`, `python -m unittest discover -s tests -p "test_*.py"` и `bash sync-codex.sh` для локального зеркала. Сначала узкие тесты нового контракта, затем полный required suite и реальные workflow logs на exact PR SHA. Если CLI запрещён, использовать поддерживаемую GitHub-интеграцию и доступные CI runs, не заявлять запуск этих команд. Не менять конфигурацию CI ради прохождения.

## 9. Plan status и решения для review

План предлагается к согласованию: один скилл внутри development-workflow; строгий дизайн/traceability для meaningful behavior; пропорциональная risk-based глубина; отсутствие второго orchestrator; donor material с раздельной лицензией; сохранение текущих gates и внешних pins. Подтвердить это решение в review перед реализацией. Если потребуется механическое принуждение вне текущих возможностей, вынести в отдельную согласованную итерацию, не скрывать instruction-only nature.

На стадии плана проверены опубликованный registry baseline, lock/marketplace, инструкции и донорские источники; исходные файлы реализации не менялись. Нативный Fable MCP, поведенческий eval, runtime installation и отдельное независимое Astra-review в ChatGPT GitHub-сеансе не подтверждены. Plan approval, implementation, review и final product acceptance остаются открытыми. Саморевью автора не равно независимому review.

## 10. Уточнения по повторному плановому саморевью (перед реализацией)

Основание: владелец запросил реализацию в том же PR #102. Проверены текущий head `59c0e114c5749d0bdacd0c9dbc03f81df21e8a74`, base `f46b223ee7f5e9c31c4e8c7ac848563bdd928d58`, `AGENTS.md`, `plugins/codex-toolkit/skills/feature/SKILL.md`, mandatory-plan-table, Router, manifests, sync-codex.sh, существующий validate.yml и eval conventions. Роли ниже — последовательное саморевью автора, не отдельные агенты и не независимый verdict.

| Роль | Наблюдение / замечание | Уточнение плана |
| --- | --- | --- |
| Product contract | В исходном плане отсутствовала обязательная таблица «Что делаем» из feature. Также нельзя считать новый автоматический режим разрешением на изменение требований. | Добавлена таблица выше; источник требований, N/A, waiver и явное изменение контракта остаются обязательными. |
| Architecture / integration | Прямой вход `codex-toolkit:feature` содержит собственные стадии plan→review→implementation→review и может не проходить через Router. Внешний Fable repository — отдельный immutable package. | T4 должен проверить прямой feature-entry и включить минимальную условную маршрутизацию до кода и перед acceptance; синхронизировать соответствующее зеркало, поднять обе версии codex-toolkit при фактической правке. Не менять внешний Fable pin молча и не считать его native/ChatGPT direct entry проверенным только по тексту Router. |
| Tests / maintainability | В текущем CI уже выполняются `tests/test_*.py`, `plugins/development-workflow/tests/test_*.py` и двукратный sync зеркала с diff/untracked gate. Существующий behavioral-evaluation reference требует свежего агента и observable evidence, но сам по себе не запускает модель. | Структурные тесты T1–T4 размещать в `tests/test_test_engineering_contract.py`, проверять действительный каталог/manifest/mirror/links и fixtures; не утверждать, что поиск слов в SKILL.md или сравнение golden текста доказывает поведение. Для E01–E16 хранить ожидаемый outcome и запреты отдельно от actual observation; при отсутствии live harness — NOT_RUN. Не добавлять fake evaluator и не менять CI. |
| Evidence / release | На момент preflight в PR не наблюдалось review submission, review comments, requested reviewer или workflow run на текущем HEAD. Branch protection read возвращает 403; это не подтверждает отсутствие обязательных checks. | Состояние plan review-gate открыто. До снятия gate разрешены только плановые правки/комментарии. Не считать пустой список ревью или mergeable=true одобрением. |

### Уточнение последовательности T1–T5

- T1: до новых файлов снять точные pins, проверить фактическую лицензию материалов и канонические источники; исходные доноры оставить внешними ссылками, а не неатрибутированной копией.
- T2/T3: distinction между планируемой матрицей, структурной проверкой артефакта и реальным доказательством выполнения; независимый oracle и отрицательные сценарии обязательны там, где это применимо.
- T4: development-workflow currently 0.4.18, codex-toolkit currently 0.1.8 на прочитанном head; если версии изменились до реализации, пересчитать bump от текущего значения. При изменении feature — обе его plugin manifests и generated mirror. Существующий sync копирует все файлы skills subtree с фильтрацией cache; проверить точное равенство канона и зеркала, включая fixtures/templates/references. Не добавлять новую запись внешнего плагина ради внутреннего скилла.
- T5: реальный RED/GREEN должен быть наблюдаемым через разрешённый execution/CI; отсутствие runner или CI runs не заменять эвристикой. На опубликованном HEAD проверять фактические workflow/check-run/review outcomes. Без доступного требуемого независимого reviewer финальный статус остаётся partial/blocked; авторский review — только self-review.

### Gate перед implementation commits

Владелец подтвердил направление и попросил реализовать план. Это не является подтверждением независимого ревью или прохождения CI. По `feature/SKILL.md` (шаг 2, строки 107–126) переход к коду разрешён только после закрытия применимых обязательных project/CI/review gates. На текущем плановом проходе ни runtime CI, ни независимый Fable reviewer не подтверждены. Саморевью трёх технических ролей выше не снимает обязательный независимый gate. Следующая проверка — на обновлённом head PR после плановой правки; выполнить доступные обязательные проверки и получить реальный verdict, не подменять отсутствие evidence. Все реализации T1–T5 и C1–C8 остаются незакрыты.

## 11. Разрешение перехода к реализации

Владелец явно разрешил продолжить без недоступного планового ревью (сообщение в текущей задаче: «я разершаю ревью пока не доступно»). Это разрешение только на продолжение в PR #102, не фиктивный review verdict, не отмена тестов и не разрешение на merge. На плановом HEAD `382632591d5f54ca2cedfc08a282a71735d36e4c` run [47114521611](https://github.com/Artypoul/Gigma_skills/actions/runs/47114521611) завершился success: 10 jobs success; Windows-only smoke на Ubuntu skipped по существующему условию. Новые коммиты требуют свежего CI.

Решение по T3: включить в тот же скилл небольшой **опциональный read-only проверяющий матрицу скрипт**, чтобы проверять реальные структурные контракты (missing/stale evidence, отмена требований, изменения baseline) исполняемыми regression tests, а не grep текста инструкции. Это не новый оркестратор, контроллер, обязательный hook или изменение API First-Pass/CI. Скрипт не выполняет продуктовые тесты, не проверяет достоверность внешних receipts и не выдаёт READY; существующий DoneWhen остаётся источником решения. При отсутствии execution использовать таблицу и явно оставить соответствующие проверки открытыми. Добавляем `scripts/check_matrix.py` к T3 и его производное зеркало. Поведенческие E01–E16 требуют отдельного фактического запуска агента.
