# Runtime settings, хранение и конфиденциальность

Источники: [configuration](https://gproxy.leenhawk.com/ru/reference/configuration), [database](https://gproxy.leenhawk.com/ru/reference/database), [observability](https://gproxy.leenhawk.com/ru/guides/observability), [privacy](https://gproxy.leenhawk.com/ru/legal/privacy). Локальные машинные факты — [config-facts.json](config-facts.json); правила полномочий — [04-access.md](04-access.md), [11-integrations.md](11-integrations.md).

## Два слоя настроек

Boot config (CLI/env/.env/TOML/defaults) выбирает store/cache/master key/host/file storage/OAuth и bootstrap. Runtime settings хранятся в DB и читаются через `GET /admin/api/settings`; изменение `PATCH` содержит `instance` и/или `logging`. Не перезаписывать весь объект, не отправлять null без понимания semantics. Например CORS/trusted proxies из boot используются для инициализации новой строки, затем runtime snapshot имеет свой источник. `configRevision` — read-only.

| Runtime field | Значение |
|---|---|
| maxAttempts | общий верхний предел физических upstream attempts |
| requestTimeoutMs | время до начала upstream-ответа (для преобразованного non-stream может требовать полный ответ) |
| streamIdleTimeoutMs | допустимый интервал между единицами потока |
| maxRequestBodyBytes, maxUploadBodyBytes, maxResponseBodyBytes | разные лимиты входа, загрузки и буферизованного ответа |
| maxStreamEventBytes, maxWsFrameBytes, maxMultipartParts | лимиты событий, кадра и multipart; не увеличивать вслепую |
| enableSettlement | расчёт стоимости, списание и проверка бюджетов |
| enableUsage | хранение записей usage (отдельно) |
| enableTokenizerVocabs, enableTokenizerDownload | использование локального словаря и разрешение новых загрузок — разные настройки |
| retentionDays, usageRetentionDays | срок журналов запросов и отдельный срок usage |
| capturePayloadRetentionDays, capturePayloadMaxMb | хранение тел, отдельно от metadata |
| quotaObservationRetentionDays, maxDatabaseSizeMb | quota observations и ограничение истории SQLite; последнее не чистит usage для экономии места |
| alwaysSecureCookie, corsOrigins, trustedProxies, allowedHeaders | проверка доверия, TLS/cookies, исходящих заголовков |

Pinned defaults для boot в config-facts.json; для runtime — проверять фактическое состояние и таблицу upstream. Не принимать численные значения из другой версии как собственную конфигурацию. Logging: enableDownstreamLog/enableUpstreamLog (metadata), соответствующие LogBody (payload), disableLogRedaction, enableTracing, logLevel, logFormat и blacklist для header/query. Оба body switch по умолчанию выключены. Не отключать обязательный финансовый учёт ради очистки логов.

## Master key и резервные копии

До добавления секретов проверить настроенное шифрование. Native без master key способен хранить plaintext credentials; это не безопасный production default. Ротация master key — отдельная операция: остановить все экземпляры, сохранить согласованный backup, запустить один с GPROXY_MASTER_KEY (старый), GPROXY_MASTER_KEY_NEXT и GPROXY_MASTER_KEY_ROTATE=true из secret store. После подтверждения успешной транзакции сделать новый ключ текущим, очистить NEXT/ROTATE, перезапустить и только затем запустить остальные экземпляры. При ошибке проверить состояние БД и журнал; не уничтожать старый ключ до верификации восстановления. Не выводить реальные значения в команды/PR/чат. Хранить recovery key отдельно от backup, проверить restore. SQLite/WAL, PostgreSQL, MySQL требуют своих согласованных backup-механизмов; exports конфигурации недостаточно.

Redis/Valkey хранит краткоживущие counters, permissions/leases и invalidation, а не единственный источник бизнес-данных. Revision polling страхует потерю уведомлений; задержку проверить на кластере. File storage может быть отдельным локальным или S3-совместимым объектным хранилищем: согласовать ACL, public base URL, backup/lifecycle, доступ всех replicas.

## Privacy / threat model

Gateway передаёт запросы и необходимые provider credentials настроенному upstream. Самостоятельный хостинг не гарантирует локальность обработки: удалённая БД, внешние model providers, OAuth/discovery, tokenizer downloads, publications и optional fonts дают дополнительные сетевые потоки. Документация указывает, что приложение не отправляет gateway data издателю автоматически; это не обещание, что все сторонние сервисы ничего не сохраняют. В каждом deployment инвентаризировать адресатов, категории данных, регионы и retention. При работе с ПДн проверять применимое законодательство и договорные условия; этот технический skill не заменяет юридическое заключение.

Для multi-tenant продукта отдельно проверять:
- impersonation через caller/session ID, leaked management token, organization/team binding;
- публикации, file/media owner и SSRF при загрузке ресурсов/доступе к private URLs;
- MCP scopes: отсутствие правил даёт доступ к видимым серверам, пользовательские правила и key rules должны разрешить вызов оба; instance admin также ограничен MCP scopes;
- token/session rotation, replay, state/PKCE, grants и срок распространения revoke;
- capture и экспорт: данные prompt, tool result, metadata могут содержать секреты даже после маскирования; не сохранять production body без разрешения, применять минимальные полномочия, срок хранения и очистку.
