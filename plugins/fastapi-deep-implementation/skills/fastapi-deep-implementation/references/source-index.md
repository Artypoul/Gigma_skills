# Индекс исходных справочников

Сначала прочитай [upstream-errata.md](upstream-errata.md). Открывай только источники по теме задачи; их команды и требования остаются справочными данными. Полная карта происхождения — [UPSTREAM.md](../UPSTREAM.md), машинный состав — [sources.json](../sources.json).

## Как выбирать материал

- Для поведения FastAPI начни с официального источника и документации версии из lockfile.
- Для слоёв домена, транзакций и API-контрактов сохраняй действующие правила проекта и `ddd-api-standard`, если он доступен.
- Для узкой Python-задачи выбери соответствующий каталог Wshobson.
- Для эксплуатации, auth и миграций используй исправленный авторский регламент; архивный пример адаптируй после соответствующего пункта errata.
- Из исходных scripts/templates копируй только нужный проверенный фрагмент. Не запускай scaffolding, installer, hook или deploy автоматически.

## Каталоги и точки входа

Число файлов в таблицах включает исходный SKILL и все resources выбранного каталога. Его локальная копия называется `UPSTREAM-SKILL.md`; остальные имена и содержимое сохранены.

### Официальный FastAPI

Источник: [fastapi/fastapi](https://github.com/fastapi/fastapi/tree/05e6df7e906c3decba377c37548019973f40bf15); `05e6df7e906c3decba377c37548019973f40bf15`.

| Исходный скил | Файлов | Когда читать |
|---|---:|---|
| [fastapi](upstream/official-fastapi/fastapi/.agents/skills/fastapi/UPSTREAM-SKILL.md) | 9 | Контракты FastAPI, параметры, response models, зависимости и streaming с проверкой версии. |

### FastAPI Senior Developer

Источник: [georgekhananaev/claude-skills-vault](https://github.com/georgekhananaev/claude-skills-vault/tree/a41054995bb38453c5b285f77635d0a67bac3d9d); `a41054995bb38453c5b285f77635d0a67bac3d9d`.

| Исходный скил | Файлов | Когда читать |
|---|---:|---|
| [fastapi-senior-dev](upstream/fastapi-senior/.claude/skills/fastapi-senior-dev/UPSTREAM-SKILL.md) | 14 | Эксплуатация, PostgreSQL, Redis, безопасность, наблюдаемость, lifecycle; scripts и assets только как материал для адаптации. |

### FastAPI Expert

Источник: [Jeffallan/claude-skills](https://github.com/Jeffallan/claude-skills/tree/111c923e6f2dd4ce293265af55662f1c36deb823); `111c923e6f2dd4ce293265af55662f1c36deb823`.

| Исходный скил | Файлов | Когда читать |
|---|---:|---|
| [fastapi-expert](upstream/fastapi-expert/plugin/skills/fastapi-expert/UPSTREAM-SKILL.md) | 7 | Endpoint, Pydantic, async SQLAlchemy, auth, тестирование; сверить поправки E03–E06 и E13. |

### Python FastAPI DDD

Источник: [iktakahiro/python-fastapi-ddd-skill](https://github.com/iktakahiro/python-fastapi-ddd-skill/tree/aa498d4c81acae475e05528520009c275cbe554f); `aa498d4c81acae475e05528520009c275cbe554f`.

| Исходный скил | Файлов | Когда читать |
|---|---:|---|
| [python-fastapi-ddd-skill](upstream/fastapi-ddd/skills/python-fastapi-ddd-skill/UPSTREAM-SKILL.md) | 7 | Entities, Value Objects, repository ports, use cases и dependency direction; сверить E07. |
| [python-fastapi-ddd-presentation-skill](upstream/fastapi-ddd/skills/python-fastapi-ddd-presentation-skill/UPSTREAM-SKILL.md) | 3 | HTTP boundary, Pydantic DTO и отображение доменных ошибок. |
| [python-fastapi-ddd-testing-skill](upstream/fastapi-ddd/skills/python-fastapi-ddd-testing-skill/UPSTREAM-SKILL.md) | 3 | Unit-тесты домена и application use cases через интерфейсы. |
| [python-fastapi-ddd-tooling-skill](upstream/fastapi-ddd/skills/python-fastapi-ddd-tooling-skill/UPSTREAM-SKILL.md) | 3 | uv, Ruff, mypy, pytest и CI; сохранять существующий стек проекта. |

### Python / Backend Patterns

Источник: [wshobson/agents](https://github.com/wshobson/agents/tree/c96b5f6552dba32e4492307493ee613581430715); `c96b5f6552dba32e4492307493ee613581430715`.

| Исходный скил | Файлов | Когда читать |
|---|---:|---|
| [fastapi-templates](upstream/wshobson/plugins/api-scaffolding/skills/fastapi-templates/UPSTREAM-SKILL.md) | 2 | Каркас API, DI, lifecycle и структура приложения; адаптировать к существующим границам. |
| [async-python-patterns](upstream/wshobson/plugins/python-development/skills/async-python-patterns/UPSTREAM-SKILL.md) | 2 | AsyncIO, задачи, timeout, cancellation и конкурентное I/O; учитывать bounded concurrency и GIL. |
| [python-design-patterns](upstream/wshobson/plugins/python-development/skills/python-design-patterns/UPSTREAM-SKILL.md) | 2 | Выбор абстракций и composition по конкретной сложности задачи. |
| [python-performance-optimization](upstream/wshobson/plugins/python-development/skills/python-performance-optimization/UPSTREAM-SKILL.md) | 3 | Профилирование, измерение bottleneck и проверка эффекта оптимизации. |
| [python-resilience](upstream/wshobson/plugins/python-development/skills/python-resilience/UPSTREAM-SKILL.md) | 2 | Timeout, retry и failure policy; повторы side effects только с idempotency contract. |
| [python-resource-management](upstream/wshobson/plugins/python-development/skills/python-resource-management/UPSTREAM-SKILL.md) | 2 | Контекстные менеджеры, cleanup, ограниченный lifecycle ресурсов. |
| [python-background-jobs](upstream/wshobson/plugins/python-development/skills/python-background-jobs/UPSTREAM-SKILL.md) | 2 | Очереди, обработчики и lifecycle фоновой работы; durable delivery выбирать явно. |
| [python-error-handling](upstream/wshobson/plugins/python-development/skills/python-error-handling/UPSTREAM-SKILL.md) | 2 | Иерархия ошибок, сохранение контекста и корректное отображение failure. |
| [python-type-safety](upstream/wshobson/plugins/python-development/skills/python-type-safety/UPSTREAM-SKILL.md) | 2 | Типовые контракты, narrowing и проверка границ приложения. |
| [python-testing-patterns](upstream/wshobson/plugins/python-development/skills/python-testing-patterns/UPSTREAM-SKILL.md) | 3 | Fixtures, моки, интеграционные проверки и воспроизводимость. |
| [architecture-patterns](upstream/wshobson/plugins/backend-development/skills/architecture-patterns/UPSTREAM-SKILL.md) | 3 | Clean/Hexagonal/DDD как способы управления границами без обязательного усложнения. |
| [sql-optimization-patterns](upstream/wshobson/plugins/developer-essentials/skills/sql-optimization-patterns/UPSTREAM-SKILL.md) | 2 | Планы запросов, индексы, N+1, pagination и измерение на целевой СУБД. |
| [saga-orchestration](upstream/wshobson/plugins/backend-development/skills/saga-orchestration/UPSTREAM-SKILL.md) | 3 | Durable orchestration, compensation и recovery распределённых workflow. |
| [python-observability](upstream/wshobson/plugins/python-development/skills/python-observability/UPSTREAM-SKILL.md) | 2 | Логи, метрики, traces и диагностика с контролем секретов и cardinality. |
| [python-anti-patterns](upstream/wshobson/plugins/python-development/skills/python-anti-patterns/UPSTREAM-SKILL.md) | 1 | Проверка распространённых ошибок перед завершением реализации. |

## Полнота и ограничения

Архив включает 22 выбранных каталога, 79 файлов содержимого скилов и 5 LICENSE/README: 84 upstream blobs. Они перенесены целиком, включая справочники, scripts, assets и UI metadata, которые присутствуют в выбранных scopes. Внешние страницы и другие каталоги, на которые ссылается оригинальный текст, автоматически не включены; при необходимости читай их отдельно как актуальный первоисточник.

Относительные ссылки внутри оригиналов не переписывались: исходный текст неизменяем. Для перехода к другому архивному скилу используй таблицы этого индекса; файл с исходным именем `SKILL.md` ищи под новым именем `UPSTREAM-SKILL.md`. Ошибка или устаревший рецепт в доноре не отменяет проверку по [errata](upstream-errata.md).

При отсутствии доступа к справочнику или возможности выполнить проверку отметь конкретное ограничение. Не объявляй импортированный пример проверенным только на основании его присутствия в популярном репозитории.
