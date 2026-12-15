# Runbooks: алгоритмы, критерии принятия и откат

Это инженерные рекомендации, основанные на документации из SOURCES. Выполнять только разрешённые действия.

Для настройки приложения или подписки сначала пройди [проектирование бизнес-модели](business-model.md). Для DeepWork проверь [источник прав в Runtime](deepwork.md) до добавления поставщика в пользовательский доступ. Раздел A описывает техническое подключение.

## A. Подключить нового поставщика

Read: версия, channel capabilities, действующие route aliases, policy поставщика. Plan: provider + credential + discovery + test route + цены. Apply на тестовом контуре. Verify: модели, non-stream, stream, tools, usage/read/write, отрицательная permission, fallback и цена. Rollback: отключить новый route member/provider, вернуть прошлую цену; credential удалить только при явном разрешении.

## B. Обычный пользователь получает 403/503/429

Read: пользователь/ключ enabled, scope, model alias, permission priority, credential ownership, route, quota/budget/rate logs. Test с тем же non-admin key. 403 не лечить выдачей admin. 503 не лечить глобальным раскрытием всех credentials. 429 локализовать по error и upstream attempt. Fix ровно соответствующий слой; повторить положительный и отрицательный тест. Rollback: вернуть прежний rule/binding.

## C. Исправить отсутствие cache read

Записать baseline на двух одинаковых безопасных запросах, достаточный стабильный prefix, один credential и модель, стабильный session ID, допустимое окно. Проверить target dialect, marker placement, rewrite и upstream usage. Менять по одному фактору. Зафиксировать cold/warm token groups, TTFT и стоимость, не только `cacheHit`. Если нет raw usage, пометить «не доказано». Rollback: вернуть правило/affinity. Не создавать непрерывный keepalive без расчёта.

## D. Неправильные цены и бюджеты

Выгрузить нормализованный usage и price rules с диапазоном времени, проверить unpriced/estimated, priority, provider-specific, cache TTL, service tier, наценку против маржи. Пересчитать контрольные записи с Decimal. Проверить, что изменение действует на нужные будущие вызовы; не обещать ретроактивное пересчитывание истории. Backup ставок, версионирование, применение на тестовом маршруте и сверка. При rollback вернуть старые правила; уже записанные расходы корректировать отдельным аудируемым процессом.

## E. Массовое создание ключей/подписки

Сначала согласовать external identity, роли, тарифные permissions, период, budget, owner binding, rotate/revoke и идемпотентность. Проверить контракт API. Использовать уникальный mapping, retries после read-after-write, не выводить секрет в audit. Прогнать повторный callback, параллельный bootstrap, отказ одного шага, недоступность IdP, продление, expiry, downgrade, revoke. Откатить только объекты текущей операции, не удалять существующие чужие сущности.

## F. Prod performance / обновление

Baseline одинакового workload (stream/non-stream, размер контекста, concurrency, provider, logging, DB, cache). Compare p50/p95/p99 TTFT и latency, throughput, failover, memory/CPU, metering correctness, cancellation, tenant isolation. Улучшение считается доказанным только при сопоставимом эксперименте; synthetic benchmark не реальный upstream SLA. Upgrade: backup + staging restore + release/schema diff + canary + проверка ключей, streaming, учёта. Rollback: восстановление совместимой копии по процедуре 09-operations.

## G. Нет интернета

Открыть SKILL и нужный локальный reference. Проверить версию локально, runtime каталог и доступные API если шлюз достижим. При отсутствии оригинального OpenAPI для неизвестного payload не генерировать write: предложить read-only диагностику, работу по консоли или запросить локальный schema/export без секретов. При отсутствии самого upstream не обещать успешную генерацию. Остальные части задачи завершить независимо.
