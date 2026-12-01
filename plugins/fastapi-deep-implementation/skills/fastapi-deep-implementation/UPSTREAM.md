# Происхождение справочного архива

Этот пакет содержит авторский регламент разработки и полные выбранные каталоги пяти upstream-репозиториев. Состав закреплён по commit SHA; исходные байты извлечены через `git show <commit>:<path>` без преобразования переводов строк.

## Границы переноса

Сохранены **22 исходных каталога скилов**, **79 файлов их содержимого** и **5 дополнительных файлов лицензий/декларации**: всего **84 upstream blobs**, 542,413 bytes. Четыре дополнительных файла — MIT LICENSE; пятый — README донора DDD с Apache-2.0 declaration. Стандартный текст Apache-2.0 поставляется отдельно и в число upstream blobs не входит.

| Источник | Закреплённый commit | Файлов скилов | Всего blobs | Лицензия |
|---|---|---:|---:|---|
| [Официальный FastAPI](https://github.com/fastapi/fastapi/tree/05e6df7e906c3decba377c37548019973f40bf15) | `05e6df7e906c3decba377c37548019973f40bf15` | 9 | 10 | [MIT](references/upstream/official-fastapi/LICENSE) |
| [FastAPI Senior Developer](https://github.com/georgekhananaev/claude-skills-vault/tree/a41054995bb38453c5b285f77635d0a67bac3d9d) | `a41054995bb38453c5b285f77635d0a67bac3d9d` | 14 | 15 | [MIT](references/upstream/fastapi-senior/LICENSE) |
| [FastAPI Expert](https://github.com/Jeffallan/claude-skills/tree/111c923e6f2dd4ce293265af55662f1c36deb823) | `111c923e6f2dd4ce293265af55662f1c36deb823` | 7 | 8 | [MIT](references/upstream/fastapi-expert/LICENSE) |
| [Python FastAPI DDD](https://github.com/iktakahiro/python-fastapi-ddd-skill/tree/aa498d4c81acae475e05528520009c275cbe554f) | `aa498d4c81acae475e05528520009c275cbe554f` | 16 | 17 | [Apache-2.0](references/upstream/fastapi-ddd/README.md) |
| [Python / Backend Patterns](https://github.com/wshobson/agents/tree/c96b5f6552dba32e4492307493ee613581430715) | `c96b5f6552dba32e4492307493ee613581430715` | 33 | 34 | [MIT](references/upstream/wshobson/LICENSE) |

Объём каждого источника — объединение ровно тех каталогов и дополнительных файлов, которые перечислены в `sources.json.scope`. Остальная часть донорского репозитория не входит в пакет. Для каждого scope зафиксированы тип Git-объекта, object SHA и число leaf blobs.

## Изменения упаковки

- Каждый полный выбранный scope размещён под коротким каталогом `references/upstream/<source-id>/<alias>/`. Внутренняя структура scope сохранена; полные исходные пути и точное соответствие назначениям записаны в `sources.json`.
- Внутри каждого scope только имя каждого из 22 `SKILL.md` заменено на `UPSTREAM-SKILL.md`. Содержимое не редактировалось; исходный путь и новое расположение записаны отдельно в manifest.
- Других файлов с автоматически загружаемыми именами `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` и hook/config entrypoints внутри выбранных scopes не обнаружено.
- Четыре `agents/openai.yaml` из DDD сохранены как архивные metadata. Они не являются metadata действующего объединённого скила.
- Внешние префиксы исходных каталогов (`plugin/skills`, `.claude/skills`, `fastapi/.agents/skills` и аналогичные) заменены aliases; они остаются в исходных `path`/`scope` manifest. Архив не регистрируется как отдельные плагины или скилы.
- У исходных файлов сохранены bytes и Git mode. Команды, scripts, Dockerfile и compose-примеры автоматически не выполняются.

## Короткие пути для установки на Windows

`archive_layout: scope-roots-v1` хранит локальное основание каждого scope в `scope_inventory[].destination`. Для дерева destination файла получается добавлением относительного пути внутри scope с единственным переименованием `SKILL.md` → `UPSTREAM-SKILL.md`; LICENSE/README располагаются непосредственно в каталоге источника.

Назначения upstream ограничены 150 символами относительно корня репозитория; фактический максимум — 147. Это позволяет checkout в используемом Windows marketplace test с корнем длиной 96 символов: самый длинный полный путь составляет 244 символа с разделителем. Полнота содержимого, исходные object SHA и контрольные суммы не меняются при сокращении упаковочных префиксов.

## Правило использования

Начни с [основного регламента](SKILL.md), затем прочитай [поправки к исходникам](references/upstream-errata.md). Для нужной темы выбери минимальный набор через [индекс источников](references/source-index.md). Пример из архива проверяется по установленной версии, контракту продукта и реальному коду; официальный master также требует проверки совместимости.

Противоречия и ошибки доноров исправляются авторским регламентом и errata. Не исправляй сам snapshot, чтобы provenance оставался проверяемым. При обновлении донора импортируй выбранные каталоги на новый commit, пересчитай manifest и повторно проверь применимость правил.

## Лицензии и атрибуция

Авторские регламент, главы, шаблоны и проверяющий код Gigma распространяются по [MIT](LICENSE). Архивные исходники остаются под указанными ниже лицензиями их авторов; общий manifest `MIT AND Apache-2.0` не заменяет эти notices и не перелицензирует доноров.

- George Khananaev: оригинальный MIT LICENSE содержит `Copyright (c) 2026 George Khananaev`.
- FastAPI: оригинальный MIT LICENSE содержит `Copyright (c) 2018 Sebastián Ramírez`.
- Jeffallan: оригинальный MIT LICENSE содержит `Copyright (c) 2025`; имя в тексте LICENSE отсутствует, автор указан в сохранённом SKILL metadata.
- Seth Hobson: оригинальный MIT LICENSE содержит `Copyright (c) 2024 Seth Hobson`.
- Takahiro Ikeuchi: Apache-2.0 объявлена в сохранённых README и четырёх SKILL frontmatters. В закреплённом полном дереве нет отдельного LICENSE или NOTICE. Авторство сохранено в исходных metadata; отсутствие NOTICE зафиксировано, новое заявление от имени автора не создаётся.

[Стандартный текст Apache-2.0](licenses/APACHE-2.0.txt) получен без изменений с [официального сайта Apache Software Foundation](https://www.apache.org/licenses/LICENSE-2.0.txt). Это дополнительный текст лицензии, а не файл из репозитория Takahiro Ikeuchi.

- Дата получения: `2026-12-01`.
- Размер: `11358` bytes.
- SHA-256: `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30`.

## Формат проверки

[sources.json](sources.json) содержит `schema_version: 1`, даты, source/commit/license, точные scopes, их локальные `scope_inventory[].destination`, file count и данные каждого файла: исходный `path`, локальный `destination`, Git `blob_sha`, `sha256`, `size`, `mode`. Назначение задаётся относительно корня этого скила.

`tree_file_count` относится к выбранному union scopes вместе с LICENSE/README. `skill_file_count` исключает этот дополнительный файл. `tree_root_sha` указывает на корневой tree исходного commit; весь этот tree не копируется.

`tree_listing_sha256` вычислен по отсортированным по исходному path UTF-8 строкам `mode + " blob " + blob_sha + TAB + path + LF`. Это байты вывода `git ls-tree -r --full-tree <commit> -- <scopes...>` для данного набора. Проверка content hashes и состава не подтверждает корректность программных примеров: для неё служат профильные проверки и errata.
