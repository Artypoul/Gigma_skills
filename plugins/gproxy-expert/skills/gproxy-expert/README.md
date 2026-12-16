# GPROXY Expert · автономный skill

Версия навыка 1.6.0 · база GPROXY v4.3.4 · OpenAPI и generated channels 4.3.2 внутри закреплённого docs snapshot.

## Установка и активация

Для Codex и Claude Marketplace используйте плагин `gproxy-expert` из Gigma Skills. В него и в профиль Standard входят три навыка. `gproxy-expert` помогает [спроектировать бизнес-модель](references/business-model.md) и настроить шлюз, `gproxy-finance` сверяет фактические списания и расходы, `api-work-pricing` рассчитывает токены и наценку. Выберите один способ установки. При ручном переносе держите все три папки рядом. Локальные справочники доступны без подключения к шлюзу и без секретов.

## Ревью бизнес-логики

Попросите проверить панель целиком или отдельный тариф. Агент ищет [согласованные правила проекта](references/business-model.md#сверка-с-решениями-владельца), [пересчитывает квоты DeepWork](references/deepwork.md#проверка-каждого-тарифа) и отдельно проверяет применение настроек. Когда решение владельца недоступно, в отчёте остаётся явный пробел. Числа из примеров не задают тарифы.

## Что доступно без сети

18 навигационных модулей (17 предметных + матрица покрытия); 349 API-операций (241 путь), 346 взаимосвязанных factual schema definitions для admin/portal/OAuth, 41 upstream-канал, boot config/defaults и runtime settings. `references/coverage.tsv` связывает все 39 источников pinned manifest с локальными файлами. Глубина неодинакова: полные nested inference schemas, подробная семантика каждой настройки, Rust source, UI/video и оригинальные MDX доступны не целиком. Справочник не содержит реальных учётных данных и не обещает подтверждение поведения живого экземпляра.

Офлайн API lookup:

```text
python scripts/api-lookup.py POST /admin/api/api-keys
python scripts/api-lookup.py GET /admin/api/usage/records
python scripts/api-lookup.py GET /v1/responses
```

Команда выдаёт query/header/path parameters, схемы тел и content types, статусы/response refs, declared security и доступные вложенные management definitions. `unresolved_references` и `reference_limit_reached` — явные ограничения. Declared security не заменяет проверку роли и management capability; не использовать факты как валидатор неизвестного write payload.

## Полные оригиналы перед отключением интернета

В Python 3.9+:

```text
python scripts/fetch-upstream.py
python scripts/fetch-upstream.py --check
python scripts/api-lookup.py POST /v1/responses --full
```

Скрипт загружает 39 pinned файлов, сверяет длину и Git blob SHA-1, ничего не исполняет. Кэш по умолчанию вне исходников навыка: `~/.cache/gigma-skills/gproxy-expert/<docs-commit>` (в Windows также относительно домашней папки). Для переноса офлайн задайте `GPROXY_EXPERT_DOCS_DIR` или одинаковый `--directory <LOCAL_PATH>` обеим командам; старую папку `references/upstream/` можно указать явно. Не выбирайте отслеживаемый каталог skill: локальные оригиналы не должны попасть в зеркало/маркетплейс. Полные оригиналы не распространяются автоматически без подтверждённых прав; сохраняйте локальную копию в разрешённом контуре. `--full` проверяет OpenAPI по manifest перед разбором и не обращается в сеть.

## Проверка

```text
python -B scripts/check-skill.py
```

Проверка структуры, ссылок, соответствия factual contracts и индекса, coverage и pin. `evals/cases.md` — критерии сценариев, не отчёт о запуске LLM или реального GPROXY. CI проверяет скрипты и зеркало. См. [происхождение](references/SOURCES.md) и [покрытие](references/18-coverage.md).
