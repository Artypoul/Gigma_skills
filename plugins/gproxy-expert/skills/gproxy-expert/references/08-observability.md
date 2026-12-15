# Usage, логи и диагностика

Источники: [observability](https://gproxy.leenhawk.com/ru/guides/observability), [permissions](https://gproxy.leenhawk.com/ru/guides/permissions). Точные query поля: 10-api.md.

## Что смотреть

| Источник | Вопрос |
|---|---|
| Usage records | Сколько реально зафиксировано на одну физическую upstream попытку |
| Downstream logs | Какой клиентский запрос и результат шлюза |
| Upstream logs | Какие provider/credential/attempt использованы |
| Capture | Что реально отправлено/получено, если захват разрешён |
| Audit | Кто, когда и с каким результатом менял конфигурацию |

Один клиентский запрос может породить несколько upstream usage records. В v4.3.4 requestId в UsageRecordDto идентифицирует физический upstream call, а `exchanges` содержит detail той же записи: не суммировать верхний cost и cost exchange. Для финансовой сверки, exact DTO, пагинации и forecast используй соседний `gproxy-finance/references/05-reconciliation.md`. WS frames не равны количеству model calls. В отчёте отделять downstream logical calls от upstream attempts и денежных записей. Сверять `requestId`, provider/credential, model, время, полноту usage, `estimated`, `unpriced`. `scanned`/`truncated` в агрегатах: если truncation, уменьшить окно/разбить фильтры и сверить без пересечений. Не дублировать records при ETL (устойчивый ID, watermark/overlap, dedupe).

API read: `/admin/api/usage`, `/admin/api/usage/records`, `/admin/api/logs/downstream`, `/admin/api/logs/upstream`, `/admin/api/audit`; пользовательские `/portal/api/usage`, `/portal/api/requests`, `/portal/api/quota` ограничены субъектом. В GPROXY 4.3.5 статус квот может [открыть недостающий период](deepwork.md#с-чего-начать). Для проверки без записи используй снимок или подтверждённое чтение без этого эффекта. Доступ через management scope или пользовательский ключ в зависимости от API. У Application может быть только IPC для управления.

## Диагностическая матрица

| Симптом | Проверить сначала |
|---|---|
| 401 | действующий gateway key/user, expiry, заголовок; затем upstream 401 отдельно |
| 403 | permission, OAuth scope/baseline, scope управления, role |
| 404 | версия, route name, mount, операция, модель в списке |
| 429 | gateway request limit, spend budget, credential local limit или upstream quota |
| 503 `no_usable_target` | видимость/состояние credentials, provider enabled, route/model, capabilities |
| 5xx/stream break | upstream vs gateway, transport, idle timeout, reverse proxy, terminal events |
| 0 cost | billing disabled, no matching price, реально бесплатная ставка, usage missing |
| Нет cache read | target dialect, prefix, credential switch, TTL, model support, rewrite, usage completeness |

## Конфиденциальность и экономия

Usage recording, cost settlement, downstream/upstream metadata и body capture независимы. Включение тела — временно и только на безопасных синтетических запросах с разрешением; не отключать redaction. Даже при redaction ПДн/бизнес-текст может сохраниться. Ограничивай retention и доступ, не выгружай содержимое в сторонний LLM. Храни агрегаты отдельно от тел. Не считай отключение журналов отключением metering. Для производительности сравни метаданные включены/выключены при равном workload, сохраняя обязательный финансовый учёт.

## Отчёт

Период/таймзона, количество запросов и попыток, ошибки, нормализованные input/read/write/output, стоимость, unpriced/estimated/unknown, p50/p95/p99 TTFT и completion, провайдеры/credentials без секретов. Если статистика усечена или отсутствуют цены — статус «частичный», не финансовая истина.
