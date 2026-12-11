# Развёртывание, конфигурация, безопасность, HA

Источники: [download](https://gproxy.leenhawk.com/ru/download), [containers](https://gproxy.leenhawk.com/ru/deployment/containers), [configuration](https://gproxy.leenhawk.com/ru/reference/configuration), [database](https://gproxy.leenhawk.com/ru/reference/database), [migration](https://gproxy.leenhawk.com/ru/deployment/v3-to-v4), [architecture](https://gproxy.leenhawk.com/ru/development/architecture).

## Выбор

CLI с console для self-hosted панели; headless для API-only; application с wizard для локального использования; container для воспроизводимой эксплуатации. Lite — отдельный одноарендный serverless engine без полноценной БД/админ-панели, бюджета/usage/permissions, с одним access key. Подробные ограничения, миграции и варианты поставки: [15-deployment-migration.md](15-deployment-migration.md). Для установки использовать проверенный релиз и SHA256/signature; не выполнять автоматически удалённый install script. Для prod фиксировать tag/digest, а не `latest`.

По умолчанию `127.0.0.1:8787`, SQLite `gproxy.db`, memory cache. CLI `gproxy serve --data-dir ./data`, консоль `/console/`. `gproxy migrate`, `gproxy bootstrap admin`, `gproxy export --out <PATH>`, `gproxy import --in <PATH>`, `gproxy update --check`. Перед запуском проверить фактическую версию и параметры; обновление и импорт не выполнять без разрешения.

Конфигурация: CLI > process env > `.env` > TOML (`--config`) > defaults. Верхний уровень конфигурационной схемы: host, port, data_dir, store, cache, master_key, file_storage, public_base_url, cors_origins, trusted_proxies, console, audit_enabled, session_ttl_secs, oauth. Локальные boot/runtime schema facts: [config-facts.json](config-facts.json); точные env names и семантику сверяй с закреплённой configuration schema. Runtime настройки, ротация ключа и privacy: [16-runtime-security.md](16-runtime-security.md). Не путать TOML snake_case и JSON management camelCase.

## Безопасность (рекомендации + факты)

`GPROXY_MASTER_KEY` до добавления credentials: без него upstream секреты могут быть не зашифрованы. Сохранять master key защищённо отдельно с резервной копией, не в репозитории. Ограничить admin endpoint закрытой сетью/VPN или строгим доступом; TLS на reverse proxy; минимальные доверенные proxies, CORS allowlist, MFA/IdP где реально поддержано внешним контуром. Не доверять клиентскому `X-Forwarded-*` произвольно. Не раскрывать начальные пароли из process logs. Ключ inference не должен иметь management access. Backup должен быть зашифрован и проверен восстановлением.

## HA / хранение

SQLite, PostgreSQL, MySQL поддерживаются native в зависимости от сборки. Для кластера — общая постоянная БД (например PostgreSQL), совместимая схема/версии, общий master key, общий Redis/Valkey через `GPROXY_REDIS_URL` для runtime counters/leases/invalidation; при использовании file-based объектов согласовать shared file storage. Не поднимать несколько independent SQLite/Memory экземпляров как единый биллинг. Нет fail-open на недоступный общий cache для ограничиваемого запроса. Revision polling страхует потерю invalidation: документация указывает максимум порядка 30 секунд для обычного обновления snapshot; тестировать, не превращать это в SLA без измерений.

Для масштабирования: нагрузочный тест с mock upstream (затем реальным разрешённым), стримингом, конверсией, логированием, удалённой БД, отменой, нагрузкой на Redis и одновременным обновлением permissions. README upstream публикует лабораторные цифры для коротких non-stream запросов; не переносить их в SLA продакшна. Следить за TTFT/p99, concurrency, memory, CPU, очередями записи, error/retry amplification.

## Миграция и откат

Версия v3→v4: остановить старый процесс, сделать консистентный backup базы, ключа, конфигов и file storage; запуск новой версии выполняет миграцию. Проверить migration report, количество users/keys/providers, routes, prices, usage, вход обычным ключом. Не запускать v3 и v4 одновременно с одной БД. Откат — старый бинарник + совместимый backup до миграции, не просто downgrade на мигрированной схеме. Для v2 проверить отдельный offline migration workflow из документации. Точный backup/restore зависит от СУБД; не копировать живой SQLite файл произвольно при WAL.
