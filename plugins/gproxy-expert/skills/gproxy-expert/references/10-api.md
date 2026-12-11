# HTTP API: локальная карта контрактов

Источник: OpenAPI, извлечённый из `generated/openapi.json` в commit `cc6b9fe3f579d2925433c21e6f680a3704e631b9` репозитория `LeenHawk/gproxy-docs`. Внутри spec указано `info.version=4.3.2`, хотя этот commit связан с релизом v4.3.4. Карта ниже — фактические имена полей и endpoints из этого snapshot, не обещание совместимости с другими версиями. Полная спецификация доступна после загрузки оригиналов. [HTTP API online](https://gproxy.leenhawk.com/ru/reference/http-api).

## Auth, read-only проверка

Gateway base URL — origin без лишнего `/v1`. Admin API отдельно требует management capability. Scope header `x-gproxy-admin-scope` — server-issued ID, если нужен. `/healthz`, `/info` — системные маршруты; `/v1/models` — разрешённый каталог; `/admin/api/context` — административный контекст. Не выводить management key в terminal history/логи; передавать из secret store. Следующие примеры read-only для собственного экземпляра (shell синтаксис, не обязательный способ работы):

```sh
curl -fsS "$BASE/healthz"
curl -fsS "$BASE/info"
curl -fsS -H "Authorization: Bearer $INFERENCE_KEY" "$BASE/v1/models"
curl -fsS -H "Authorization: Bearer $MANAGEMENT_KEY" "$BASE/admin/api/channels"
```

`api-index.tsv` содержит 349 операций, `api-fields.tsv` — 19 legacy карт полей; основной справочник `api-contracts.json` включает все операции, query/path/header, media types, request/response refs/status и declared auth. `management-schema-facts.json` включает 346 транзитивно связанных admin/portal/OAuth schema definitions (имена, типы, required, enum/constraints; без исходного prose). Запрос `python scripts/api-lookup.py POST /admin/api/api-keys` читает эти факты без сети. Для полного OpenAPI после загрузки используйте `--full`; оригинал обязательно сверяется с manifest. Неразрешённые data-plane refs и лимит разворачивания явно указаны. Операции, не найденные в индексе, не считать гарантированно отсутствующими: версия может отличаться. Перед POST проверить типы, значения enum, наличие scope, семантику id и response. Ни один `id` не выдумывать. Поля `config`/`secret` зависят от канала.

## Основные контракты (примеры тела, не команды исполнения)

| Endpoint | Пример минимального/типичного JSON (значения-заглушки) |
|---|---|
| `POST /admin/api/users` | `{"name":"example-user","role":"user","enabled":true}` |
| `POST /admin/api/api-keys` | `{"userId":"<returned-user-id>","name":"desktop","management":false,"retainSecret":false}` |
| `POST /admin/api/permissions` | `{"userId":"<user-id>","providerId":"<provider-id>","action":"allow","modelPattern":"<verified-pattern>","priority":10}` |
| `POST /admin/api/providers` | `{"name":"example-provider","channel":"openai","enabled":true}` |
| `POST /admin/api/routes` | `{"name":"coding","strategy":"failover","sessionAffinity":true}` |
| `POST /admin/api/route-members` | `{"routeId":"<route-id>","providerId":"<provider-id>","upstreamModel":"<verified-id>","tier":0,"weight":1}` |
| `POST /admin/api/price-rules` | `{"providerId":"<provider-id>","modelPattern":"<upstream-id>","currency":"USD"}` |
| `POST /admin/api/price-rates` | `{"priceRuleId":"<rule-id>","metric":"cached_input_tokens","unit":"token","unitQuantity":"1000000","value":"0.30"}` (условная цена) |
| `POST /admin/api/oauth-clients` | `{"id":"<client-id>","name":"Example client","redirectUris":["<exact-registered-uri>"]}` |

QuotaWrite требует `ownerKind`, `ownerId`, `metric`, `unit`, `limitValue`, `period`; не угадывать enum периодов, owner types и метрик. При key creation поле `budget` поддерживается и является отдельной вложенной схемой; ключ и стартовый бюджет атомарны. Для PATCH не посылать null вместо пропущенного поля автоматически. Переиспользовать server-returned IDs. Для составных изменений не обещать общую транзакцию нескольких POST. Использовать rollback/reconcile, не считать произвольный idempotency header поддерживаемым.

## Usage query

`GET /admin/api/usage/records`: `apiKeyId`, `credentialId`, `fromMs`, `toMs`, `model`, `operation`, `page`, `pageSize`, `providerId`, `requestId`, `userId`. `GET /admin/api/usage`: те же основные фильтры, дополнительно `bucketMs`, `groupBy`; без page/pageSize/requestId в этом snapshot. Epoch milliseconds; для периода явно задавать timezone на уровне приложения. Проверять пагинацию, truncation, форму response в schema. Не путать `DELETE /admin/api/usage/records` с чтением.

## Forwarding: безопасные формы для собственного тестового шлюза

Один разрешённый короткий запрос (может расходовать токены). Не запускать без необходимости и авторизации:

```json
{"model":"coding","input":"Ответь одним словом: OK","stream":true}
```

Это тело для `POST /v1/responses`. Для Chat Completions вместо input — `messages` с role/content; для Messages также `max_tokens`; Gemini модель в path, payload `contents` и `parts`. Потребитель SSE должен обрабатывать terminal events, error events и cancel. Нативный stream tool call не подменять обычным текстом.

## OAuth (GPROXY issuer)

Authorization code + PKCE S256: зарегистрированный client_id, exact redirect_uri, challenge, scope, state. Token request поля в schema: `grant_type`, `client_id`, `code`, `redirect_uri`, `code_verifier`; альтернативные `device_code`, `refresh_token`. Закреплённая схема token endpoint объявляет `application/json` и `application/x-www-form-urlencoded`; проверить issuer/runtime для конкретного клиента. Не логировать code/verifier/token. Сериализовать refresh и обрабатывать повторный login при revocation. Для upstream login используются отдельные `/admin/api/credential-login/*` endpoints.
