# AGENTS.md — бриф для Codex

Этот репозиторий — каталог скилов-консультантов. Две системы читают его по-разному:

- **Claude Code** — через маркетплейс `.claude-plugin/marketplace.json` → плагины в `plugins/`.
- **Codex** — двумя путями:
  1. **Codex-маркетплейс**: `.agents/plugins/marketplace.json` + `plugins/<X>/.codex-plugin/plugin.json`. Подключить командами: `codex plugin marketplace add <путь-к-репо>` → `codex plugin add <plugin>@gigma-skills` (плагины: `gigma-erp`, `gigma-consultant`, `vps-support`, `glaim`, `development-workflow`, `frontend-workflow`, `backend-workflow`, `h2d-transfer`, `site-sense`, `codex-toolkit`, `first-pass-quality`, `school-meals`). Манифесты проходят `validate_plugin.py`.
  2. **Зеркало** `.codex/skills/` — копии скилов, видны когда Codex запущен в этом репо (фолбэк без установки).

Установка маркетплейса на Windows и решение `Filename too long`: [инструкция](docs/windows-marketplace.md).

Скилы (`SKILL.md`) общие для Claude и Codex. ⚠ Frontmatter `description`/`when_to_use` со значением, содержащим `: ` (двоеточие-пробел), **обязательно в кавычках** — иначе строгий YAML-парсер Codex отвергает скил.

**Канон — `plugins/`.** `.codex/skills/` и `.codex/reference/` — зеркало; синхронизировать одной командой: **`bash sync-codex.sh`** (пересобирает `.codex` из `plugins/`). Личную папку скилов Claude обновляет отдельная команда **`bash sync-claude.sh`**: ни зеркало, ни установленные плагины её не покрывают.

**Внешние пакеты в каталоге.** Помимо локальных `plugins/`, маркетплейс содержит закреплённые Git-источники из `external-plugins.lock.json`: `fable5-codex` и `superpowers` (Codex), `gigma-mcp` (Codex/Claude). Код, MCP-компоненты и лицензии остаются в исходных репозиториях. Не копировать только SKILL.md вместо целого пакета и не создавать второй локальный канон. Зеркало `.codex` и sync-скрипты покрывают только локальные плагины; внешний пакет устанавливается из каталога. Superpowers подключается целым пакетом из собственного форка `Artypoul/superpowers` через `.codex-plugin/plugin.json`, где общие hooks отключены; исходный автор и MIT-лицензия сохраняются, а источник загрузки и обновлений остаётся закреплённым за форком; в Claude-каталог этот источник не добавляется. Совместные глобальные правила Fable/Superpowers устанавливаются отдельно из `codex-profile`. Менять SHA/version/source нужно согласованно в lock и обоих поддерживаемых runtime-каталогах; проверять `python validate_plugin.py` и `python -m unittest discover -s tests -p "test_*.py"`. Один и тот же плагин из старого и нового маркетплейсов не следует включать одновременно: namespace скиллов и имена MCP-серверов могут совпасть. Текущие источники и авторизации пользователя не переключать автоматически.

**Версии плагинов.** При изменении содержимого скила поднимать `version` в обоих манифестах плагина, держа значения в лок-степе (`.claude-plugin/plugin.json` и `.codex-plugin/plugin.json`). Кэш установленного плагина ключуется строкой версии: без бампа правка не доезжает до тех, у кого плагин уже стоит, а `validate_plugin.py` такую рассинхронизацию не ловит.

## ChatGPT через GitHub

Если текущая задача или инструкции проекта ChatGPT выбирают Fable через
подключённый GitHub, используйте [этот маршрут](codex-profile/fable-superpowers/CHATGPT-GITHUB.md).
Чтение закреплённых исходников не устанавливает нативный плагин. Канон условий
готовности находится в upstream Fable на SHA из lock и Codex-каталога; не
дублируйте его локальной копией скила. Правила native Codex/MCP и переносимого
профиля применяются к своему режиму и не считаются выполненными чтением GitHub.

## PR / monster review

После создания PR и после каждого `git push` в PR-ветку запускать polling ревью: ждать monster review / Codex review / Claude review, если они подключены, смотреть GitHub comments/reviews и inbox. Блокеры и реальные замечания чинить в той же ветке, пушить follow-up commit и снова ждать re-review. Не объявлять PR готовым, пока последний review-цикл не подтвердил, что блокеров нет; если автоматический monster недоступен, явно сказать об этом и провести локальный monster-review ролями.

## Роли (скилы в `.codex/skills/`)

### Консультант по интернет-магазинам на Gigma (e-commerce)
Полный цикл: бриф → подбор решения → КП → план запуска → передача в операционные «руки».
- Вход: **`ecommerce-consultant`** (дирижёр-персона).
- Фазы: `ecommerce-discovery`, `ecommerce-solution-fit`, `ecommerce-commercial-proposal`, `ecommerce-launch-plan`.
- Факты сервиса: `.codex/reference/ecommerce-capabilities.md`.
- Канон API Gigma (источник правды): https://artypoul-docs-gigma-7b80.twc1.net/erp-rules.txt
- Операционные «руки»: скилы `create-tenant`, `load-nomenclature` (плагин `gigma-erp`) — тоже зеркалятся в `.codex/skills/`.
- MCP agents: скил `request-agent-access` получает agent token через self-service заявку на почту owner/admin, а `mcp-agent-access` подключает внешний MCP-сервер через ERP agent-user и обычный Sanctum Bearer token; старый `/api/mcp/*` слой не возвращать.
- Miniapps auth: скил `miniapp-auth` фиксирует канонический counterparty route, проверку signed contact и запрет на лишние публичные alias routes.
- Callback auth: скил `counterparty-callback-auth` покрывает вход клиента по звонку через `POST /api/counterparty/callback_auth/init|status|exchange`: обязательный `client_nonce`, `status` отдаёт только состояние сессии, `access_token` выдаёт исключительно `exchange`, плюс App Token header, UCaller flow и server-to-server проверку токена через `POST /api/counterparty/auth/introspect`.
- Frontend API: скил `connect-frontend-api` подключает storefront/frontend/miniapp к Gigma API по канону `Docs-gigma`.
- Payment webhooks: скил `receive-order-paid-webhook` подключает внешний backend/сервис к Gigma ERP `order.paid` webhook с HMAC-подписью, timestamp freshness и идемпотентностью по `event_id`.

### Консультант по подписке сервиса «Твой ВПС»
Сервис — личный приватный сервер по подписке. Помогает управлять подпиской и установить/настроить приложение для подключения; при поломке — эскалирует в Telegram **@artypoul**. ⚠ Формулировки нейтральные: не позиционировать как «VPN/обход блокировок», не обсуждать доступ к запрещённому (см. reference раздел «Формулировки и правовая рамка»).
- Вход: **`vps-support`** (дирижёр-персона).
- Под-скилы: `vps-connect` (подключение), `happ-setup` (HAPP), `vps-troubleshoot` (диагностика + эскалация), `vps-node-network-setup` (операторская диагностика нод). Все входят в `vps-support`; общий контракт — `.codex/reference/vps-routing.md`.
- Факты сервиса: `.codex/reference/vps-service-facts.md`.

### GLAIM agent bridge
Скилы для GLAIM — операционной системы для AI-агентов и source-neutral bridge.
- Вход: **`connect-chat-frontend`** — подключение miniapp, сайта, витрины или другого frontend-источника напрямую к GLAIM source-chat API.
- Контракт чата: `.codex/reference/chat-frontend-contract.md`.
- Главное правило: source token — клиентский credential только для `/api/v2/sources/{source}/chat/*`; Gigma backend/BFF в канонической цепочке нет, agent token и `X-Control-Secret` во frontend не попадают.

### Школьное питание
Плагин `school-meals` заполняет и проверяет табель питания по журналу нужного класса.
- Вход: **`fill-meal-attendance`** — сопоставление учеников и дат, перевод пропущенных уроков в дни, перенос отметок и сверка сопоставимого итога столовой.
- Поддерживает многодетных и другие льготные категории, Google Таблицы и файлы; неизвестные даты и различающийся охват остаются явно обозначенными.
- Дополнительные `н`/`1` вносятся по подтверждённому ученику и дате. Остаток общей суммы не распределяется произвольно; неполучение еды само по себе не доказывает отсутствие в школе.

### Perun — глубокие технические проверки

- Скил `deep-code-review` — глубокие технические проверки (deep technical checks) кода, PR, веток и репозиториев: корректность, архитектура, безопасность, конкурентность, данные, производительность, отказоустойчивость, тесты, CI и эксплуатация.
- Канон: `plugins/perun/skills/deep-code-review/`; зеркало: `.codex/skills/deep-code-review/`. Полный каталог скила Perun v1.673.0 с references, scripts, templates и evals; исходный автор и MIT-лицензия сохранены, upstream SHA указан в `UPSTREAM.md`. По умолчанию ревью без правок; сторонние overlays и hooks не подключаются.

### GPROXY Expert — эксперт по LLM-шлюзу

- Вход: **`gproxy-expert`**. Применяй при настройке LeenHawk GPROXY/G-Proxy, маршрутов, провайдеров, credentials, авторизации, тарифов, бюджетов, кэша, логов, MCP и интеграции с API Work/Desktop.
- Канон: `plugins/gproxy-expert/skills/gproxy-expert/`; зеркальная копия: `.codex/skills/gproxy-expert/`. Базовый экспертный профиль с 18 локальными модулями, 349 API-операциями, 346 management schema facts, 41 upstream-каналом и матрицей покрытия 39 источников. Второй специализированный скилл **`gproxy-finance`** (канон `plugins/gproxy-expert/skills/gproxy-finance/`, зеркало `.codex/skills/gproxy-finance/`) отвечает за закупки, себестоимость с cache read/write, тарифы, allowance, наценку, прогноз, quota windows, прибыльность маршрутов и финансовую сверку. Для фактических расходов используй его и общие контракты `gproxy-expert`.
- Для перевода квот в токены, наценки на закуп MiloRouter и сравнения с личной подпиской применяй **`api-work-pricing`** из того же плагина (канон `plugins/gproxy-expert/skills/api-work-pricing/`, зеркало `.codex/skills/api-work-pricing/`). Расчёты выполняй без изменения панели. Общие правила DeepWork хранятся в `gproxy-expert/references/deepwork.md`.
- Версия базы v4.3.4; OpenAPI в закреплённом снимке имеет версию 4.3.2. Точные возможности действующего экземпляра проверяй отдельно. При отсутствии сети используй локальные references.
- Для получения полных оригиналов до отключения сети запускай `scripts/fetch-upstream.py`: кэш по умолчанию вне исходников навыка, перенос задаётся `GPROXY_EXPERT_DOCS_DIR` или `--directory`; не публикуй скачанные оригиналы в этом публичном репозитории. Секреты и реальные данные экземпляра не включаются.
- Для изменений кода применяй существующий project workflow, для глубоких технических проверок — `deep-code-review`; экспертный скилл задаёт предметный контракт, а не заменяет инженерный процесс.

### Development workflow
Общие скилы разработки, не привязанные к продуктовому домену.
- Вход: **`project-context-bootstrap`** — универсальный старт перед проектно-чувствительной работой: правила репо, память, история, git/PR, блокеры и следующий безопасный шаг.
- Маршрутизатор: **`project-workflow-router`** — выбирает связку скилов для фичи, ревью, PR-fix, merge/deploy, frontend/data/website задач; read-only/консилиум заканчивает отчётом без правок.
- **`development-workflow:ci-infrastructure`** проверяет среду CI, очередь и ресурсы раннеров. **`development-workflow:development-pipeline`** связывает исправление, сборку и проверку версии в PR. Оба дополняют текущий процесс. Запрос статуса не разрешает менять код или запускать задания.
- Test engineering: **`development-workflow:test-engineering`** — при значимом изменении поведения/багфиксе/рискованном рефакторинге применяй Design до реализации и Trace до итоговой приёмки в существующем плане/DoneWhen. Это относится также к прямому Fable/feature-входу в данном репозитории. Запросы test-only (включая synthetic testing, deterministic simulation, fault injection, stateful API и LLM/runtime fixtures) явно направляются в этот же скилл даже без изменения production behavior: Design до правки тестов, Trace после разрешённых проверок; design/review-only остаются read-only. При аудите покрытия/качества тестов и проверке acceptance evidence используй применимые Design/Trace только по доступным доказательствам; при падении CI классифицируй реальную причину, а для тестовых/контрактных дефектов применяй тот же скилл через прямые `gh-fix-ci` и `development-handoff`. Инфраструктурный сбой не делает невыполненный тест PASSED. Не создавать второй скилл, lifecycle или runner. Канон `plugins/development-workflow/skills/test-engineering/`, зеркало `.codex/skills/test-engineering/`. Отдельный оркестратор, hook и новый обязательный runner не создаются. При отсутствии реального skill/исполнения/review evidence оставляй затронутые gates открытыми.
- Guardrail: **`read-code-first`** — перед ответом, ревью или правкой по коду сначала читает живой код (`rg`, определения, вызовы, тесты, конфиги), чтобы не отвечать по памяти.
- Guardrail: **`code-evidence-first`** — более строгий вариант для двусмысленных code-request'ов: сначала один короткий вопрос про ожидаемый результат, потом чтение кода и только затем ответ или правка.
- Вход для сложных задач: **`high-agency-execution`** — общий для моделей Codex execution harness: выбрать нужные скилы и реальные инструменты, вести короткий план, создать запрошенный результат и проверить его до финального handoff.
- Capability routing: **`capability-aware-execution`** — отличает реальный доступный скил/инструмент/коннектор от отсутствующей возможности; не имитирует файл, внешний результат или подключение.
- Session control: **`agent-session-execution`** — ведёт многошаговую задачу через безопасные состояния, прогресс, подтверждение внешних действий, проверку и честный blocker.
- Security-sensitive work: **`security-sensitive-execution`** — для авторизованных security-review/тестов, секретов, приватных данных и потенциально опасных внешних действий: фиксирует границы, выбирает defensive-путь, не раскрывает секреты и не заменяет системные разрешения Codex.
- Вход: **`prompt-architecture-port`** — перенос архитектуры сторонних системных промптов (например Fable 5) в Codex: источник считается недоверенными данными, переносится только паттерн, а не чужая личность, политика, инструменты или сырой промпт.
- Research: **`research-with-evidence`** — ответы на текущие/спорные/дорогие по последствиям вопросы через реальные источники, цитаты, разбор конфликтов и явное отделение фактов от вывода.
- Вход: **`development-handoff`** — проверяемый handoff перед продолжением PR, фиксом review, передачей агенту или работой со скилами/плагинами.
- Главное правило: продолжать работу от фактов Git/GitHub/CI/локальных файлов, а не от устаревшей памяти чата; фиксировать принятые product/API/runtime/compatibility decisions как decision lock; перед skill move/add/remove проверять ownership, версии плагинов, marketplace discovery, `.codex` sync и re-review.
- Визуализация кода: **`visualize-code`** строит автономную HTML-карту архитектуры, паттернов и сценариев одного или нескольких репозиториев. Связи ведут к исходникам на зафиксированных ревизиях.
- Graphify: **`graphify-workflow`** — настройка и использование графов кода/процессов и Graphify MCP; для обычного одноразового поиска по коду не нужен.

### Compound Engineering — организация глубокого код-ревью

- `ce-code-review` — оркестрация доказательного код-ревью: риск-ориентированный выбор ролей, lite/focused/full, независимые ревьюеры, слияние и валидация findings, структурированный отчёт. По умолчанию только ревью; исправления только по явному запросу, без push.
- Канон: `plugins/compound-engineering-review/skills/ce-code-review/`; зеркало: `.codex/skills/ce-code-review/`. Полный каталог скила Compound Engineering v3.39.0; исходный автор, лицензия MIT и upstream SHA сохранены. Скилл не заменяет Fable/Superpowers или специализированные технические проверки.
- Внешняя cross-model проверка — только с явным разрешением пользователя на получателя, включая посредников, и точный объем передаваемого кода. При отсутствии разрешения или возможностей хоста не запускать внешний peer; обозначить ограничения, использовать доступный локальный review. Не выдавать саморевью за независимое ревью.

### Svelte Deep Review — специализированное ревью Svelte/SvelteKit

- Вход: `svelte-deep-review` — проверка Svelte 4/5 и SvelteKit с учетом фактических версий, SSR/hydration, реактивности, авторизации, гонок и тестов. По умолчанию только ревью; исправления по явному запросу.
- Канон: `plugins/svelte-deep-review/skills/svelte-deep-review/`; зеркало: `.codex/skills/svelte-deep-review/`. Оригинальные профильные материалы трех MIT upstream закреплены по SHA в `sources.json` с лицензиями. Поддерживает GitHub-only без CLI; не подменяет Perun, Compound Engineering или Fable.

### Svelte Design Review — глубокое визуальное ревью и исправление вёрстки

- Вход: `svelte-design-review` — оценка композиции, layout, spacing, alignment, типографики, адаптивности, дизайн-системы и интерактивных состояний Svelte/SvelteKit. По умолчанию read-only; если пользователь просит исправить — цикл root cause → правки → повторная проверка по той же матрице.
- Канон: `plugins/svelte-design-review/skills/svelte-design-review/`; зеркало: `.codex/skills/svelte-design-review/`. 375 исходных файлов восьми лицензированных доноров (134 исходных сохранены, добавлены полный UI Design и UI Audit) в справочном архиве; точные SHA, размеры, режимы, лицензии и границы переноса в sources.json и inventory.json. Архивные команды не запускаются автоматически, внешний runtime не устанавливается.
- Проверка: 100-балльная шкала с coverage и NOT_RUN, Playwright/DOM/computed styles, отдельные read-only layout/spacing/responsive probes, отчёт с evidence и before/after. GitHub-only не подменяет реальную браузерную проверку. Не заменяет `svelte-deep-review`, Perun и Compound Engineering.

### DDD Highload Refactoring

- Вход: `ddd-highload-refactoring` — рефакторинг существующих backend/distributed систем: DDD, FastAPI, нагрузка, конкурентность, стриминг, data ownership, безопасные миграции, восстановление и измеримые verification gates. По умолчанию аудит/план, реализация только по запросу.
- Канон: `plugins/ddd-highload-refactoring/skills/ddd-highload-refactoring/`; зеркало: `.codex/skills/ddd-highload-refactoring/`. Дополняет `ddd-api-standard`, не заменяет его; подключает Perun и выбранный Fable/Superpowers lifecycle при доступности. Без обязательного дробления на микросервисы. Источники закреплены по SHA; runtime evidence не имитировать.

### Frontend workflow
Generic frontend engineering skills for reusable project work, not tied to Gigma-only business logic.
- Вход: **`frontend-plan`** — планирует frontend-задачу до кода: читает правила репо, текущий контекст и живой код, затем возвращает scope, контракты, риски и verification.
- Review: **`rtk-query-review`** — проверяет RTK Query cache tags, invalidation, transforms, races, auth/reauth и type safety.
- Review: **`affordance-review`** — ловит скрытые UI-регрессии в keyboard/pointer affordance, cleanup, async hydration, conditional forms и form-save orchestration.
- Финализация: **`pr-finalize`** — собирает repo-aware PR finalization flow: checks, required docs/history, Summary/Test plan и guardrails перед публикацией.

### Gigma Work Desktop
Плагин `gigma-work-desktop` собирает недостающие stack skills из Desktop-проекта в общем каталоге Gigma Skills.
- `frontend-stack` — React, TypeScript, Vite, Tailwind, Zustand и renderer IPC boundaries.
- `tauri-rust-stack` — Tauri commands, Rust lifecycle, Tokio tasks, WebView windows и IPC.
- `runtime-api-stack` — локальный Runtime API, credentials, REST/WebSocket и smoke-проверки.
- `windows-release-stack` — embedded CLI, NSIS/MSI, portable ZIP и release workflows.
- `documentation-en` — English documentation audit и Unicode scanner для product docs.

Источник skills — `plugins/gigma-work-desktop/skills/`. Зеркало `.codex/` пересобирается через `bash sync-codex.sh`, а манифесты Codex и Claude должны оставаться на одной версии.

### Backend workflow
Generic backend engineering skills for API work with real domain risk, not tied to Gigma-only business logic.
- Вход: **`ddd-api-standard`** — стандарт проектирования и ревью HTTP API (FastAPI, SQLAlchemy, PostgreSQL, Alembic): gates от evidence до verification, bounded contexts и aggregate boundaries, транзакции и конкурентность, idempotency, миграции, события и outbox, production quality gate. Объём работы скил выбирает по режиму (локальная правка / ревью / новый сервис) и по умолчанию не правит код.
- Нормативный текст: `.codex/skills/ddd-api-standard/references/standard.md`, канон — `plugins/backend-workflow/skills/ddd-api-standard/references/standard.md`. Этот файл и есть источник истины стандарта: версия и дата проверки живут только в его шапке и нигде не дублируются.
- Backend/API-задачи — домен, инварианты, транзакции, контракты, миграции — ведёт этот скил; он же закрывает слот `backend-plan`, который ищет `feature`.
- Главное правило: статус `confirmed` только по доказательству из источника истины, `production_ready` объявляет человек-владелец. Формулировки — в самом скиле, здесь не дублируются.

### First-pass quality

Механический guardrail (policy 0.4.x) работает в двух режимах. **Advisory** (Task Lock не создан, состояние отсутствует или terminal): инструменты работают с одним предупреждением на сессию; `production-shell`/`external-write` всегда deny; цепочки и неклассифицируемый shell эскалируются в `ask`; завершение хода не блокируется. **Strict** (создан активный Task Lock): полный контракт ниже. Где механика отключена конфигурацией, та же дисциплина ведётся текстом (см. `$feature`).

- Вход в strict: **`first-pass-quality-gate`** — Task Lock фиксирует scope/write scope, workflow stage, разрешённые действия, критерии до публикации и финальные DoneWhen. Task Lock опционален: без него действует advisory-режим.
- Evidence (strict): acceptance разрешена только по свежему успешному результату точного инструмента после последней содержательной записи.
- PR (strict): обычные commit/push/PR-операции отделены от production; каждый успешный push заново открывает обязательный review-gate.
- `$feature`: при включённой механике first-pass оборачивает workflow (planning и implementation — разные Task Locks); при отключённой — фазовая дисциплина ведётся текстом по самому скиллу, контроллер не вызывается. Дублирующий watch/turnstile для той же сессии не регистрировать.
- Production: merge/deploy/force-push и внешние сущности — typed wrapper предпочтителен; raw shell только по явному разрешению владельца в последней реплике, с точной привязкой к цели/среде/семейству команд и одноразово (при включённой механике — плюс entity lock).
- Runtime: после установки или обновления hooks становятся проверяемо активны только в новой Codex-задаче после reload/trust; порча файла состояния — fail closed.

### H2D pixel-perfect transfer
Скил для переноса страниц и блоков из `.h2d` в Tailwind HTML/React по исполняемому контракту, а не "на глаз".
- Вход: **`h2d-pixel-perfect-transfer`**.
- Главное правило: сначала source intake и unpack, затем типографика и контейнеры, и только потом блоки; геометрия воспроизводится структурой донора, а не компенсациями (spacer, `scale(1.00…)`, дробные сдвиги). После последней правки обязательны font, geometry + text styles, asset paint, asset provenance, live diff, behavior и liveness/WebGL gates через `scripts/run_all_gates.py`.
- Отчёты порождаются скриптами: отчёт, написанный руками ради прохождения схемы, считается провалом гейта.
- Свой текст важнее геометрии донора: если контент не влезает, скил останавливается и спрашивает владельца, а не сокращает молча (решение пишется в `accepted_deviations`).
- Перенос в живой проект поддержан режимом `--selector-map`, поэтому продовую разметку не нужно засорять служебными атрибутами.
- Референсы: `.codex/reference/h2d-transfer-contracts.md`, `.codex/reference/h2d-transfer-liveness-motion-webgl.md`, `.codex/reference/h2d-transfer-mandatory-invocation.md`.

## Принцип для всех

Не выдумывать возможности — сверять с reference/каноном; говорить с пользователем простым языком; при реальной поломке/спорной развилке — эскалировать (Gigma — письмом владельцу; «Твой ВПС» — в Telegram @artypoul).

### Svelte review routing

Visual layout/spacing/responsive/design QA: `svelte-design-review`; reactivity/SSR/data/security: `svelte-deep-review`. Combined requests: shared Design visual registry plus bounded Deep pass; H2D retains reference geometry gates. Upstream archives are inert. Canonical integration contract: `plugins/svelte-design-review/skills/svelte-design-review/references/orchestration.md`.
