# Финансовая выгрузка, сверка и управленческий отчёт

## Usage contract на pinned v4.3.4

GET /admin/api/usage?fromMs=<ms>&toMs=<ms>&groupBy=provider|credential|model|user|apiKey|operation (одно значение); optional bucketMs, providerId, credentialId, model, operation, userId, apiKeyId. Возвращает summary/groups/trend. Фильтр startedAtMs в полуоткрытом UTC диапазоне [fromMs,toMs); отдельный период признания выручки/затрат — бизнес-правило. GET /admin/api/usage/records — те же основные фильтры плюс page/pageSize и requestId, returns items/total/offset/limit/truncated. Не выдумывать cursor endpoint; page-based чтение при активном трафике требует overlap/reconciliation, иначе late arrivals могут сдвинуть страницы.

Физическая запись:
- requestId — ID физического upstream call (не ID логического диалога/сокета). В БД это primary key; при нескольких независимых инстансах/БД добавь устойчивый идентификатор deployment. Фильтр requestId может также находить связанные downstream captures; не считать результаты одним обменом.
- model — routed upstream model, responseModel — модель из ответа (может отличаться); operation, actualServiceTier, state, completeness, startedAtMs/endedAtMs. userId/apiKeyId nullable. providerId/credentialId берутся из структурированного exchanges; в этой версии DTO содержит один exchange физической записи, его cost повторяет верхний cost. Используй либо top-level physical row, либо exchange detail, не сумму обоих.
- tokens: inputTokens (обычный ввод без read/write), cachedInputTokens, cacheCreation[] (tokens, ttlSeconds nullable), outputTokens (включает reasoning), reasoningTokens (подмножество). Не путать legacy 30m bucket с доказанным TTL: source DTO для старого OpenAI bucket может иметь unknown.
- quantities — отдельные media/tool counts/seconds/characters как decimal strings, metrics — дополнительные измерения/flags. cost/currency nullable; unpriced, estimated, partial/unknown usage должны быть явно различимы. Нулевая aggregate сумма не доказывает, что исходные nullable поля измерены.

Нативный cost рассчитывается в engine один раз для settlement и usage; каждый физический обмен хранится отдельно. При ошибке settlement уже доставленный ответ может остаться без учёта. Native usage cost не гарантирует совпадение с инвойсом поставщика. Не складывай usage с quota windows, aggregate с raw, retry с исходным логическим запросом как два клиентских тарифа. Политика charge attempts клиенту должна быть утверждена отдельно; COGS физические оплаченные attempts учитывает все.

## Как сверить конкретное окно расходов

1. Сними `GET /admin/api/quotas/status?owners=user:{id}`. Для каждого периода зафиксируй `quotaId`, `windowId`, границы, лимит и `used`. Сравнивай прирост по двум снимкам одной квоты и одного окна без сброса. Один снимок показывает текущий остаток, но не объясняет историю.
2. Для личного бюджета выбирай `/admin/api/usage/records` по `userId` за все ключи, в том числе заменённые, и все маршруты. Фильтр `apiKeyId` подходит для детализации. Проверь полноту страниц, `truncated` и поздние записи.
3. В GPROXY 4.3.4 фильтр времени отбирает **начала** вызовов. Окно определяется при списании. Захвати вызовы, начатые раньше и ещё открытые у левой границы. У правой проверь поздние завершения, в том числе при повторном чтении. Известный `requestId` ищи без узкого фильтра времени и сверяй точное совпадение. Не считай произвольный запас времени гарантией полноты.
4. На один `(экземпляр БД, requestId)` оставь одну идентичную физическую запись. Разные версии одной записи перечитай, неразрешённый конфликт вынеси отдельно. Разные физические вызовы одного диалога учитывай раздельно. Не прибавляй `exchanges` к верхнему `cost`. Укажи число строк с `cost=null` и незавершённых запросов отдельно от известной суммы.
5. В записи расхода нет идентификатора окна списания или точного времени проводки. `endedAtMs` этого не доказывает. Например, запрос начат до сброса, а списан после него. В отбор по началу нового окна он не войдёт, хотя увеличит новый `used`. Для точного отнесения нужна подтверждённая проводка или изолированное наблюдение изменения счётчика. Если доказательств нет, покажи известную сумму, прирост, неразобранные строки и пометь сверку как частичную. Не исправляй расхождение сбросом.

## Reconciliation workflow

1. Export sanitized config/price rules/rates/tiers, revision/effective times, enabled settlement/usage, budget status и provider/credential quota samples. Не экспортировать secret или тела; configuration export не содержит usage, нужен отдельный API/backup.
2. Выгружать raw physical records по bounded period, key `(deployment,requestId)`, upsert idempotently; сохранить source timestamps, currency, state, actual model/provider, version и quality flags. Для late arrivals повторно читать overlap закрываемого окна и сверять total; offset не является durable cursor. Не удалять старые usage до подтверждённого сохранения отчётности.
3. Сравнить raw sums с GET usage на том же scope, time, grouping и filtering. Проверять scanned/truncated, page totals, nullable values, duplicates, unknown model/rate, orphan attribution, estimated tokens, cancelled/failed calls, nonpriced quantity. При truncated уменьшить окно/разбить без пересечения; не складывать scanned по группам одной выдачи. Если нет достаточного доказательства полноты — статус partial.
4. Сопоставить закупки: paid invoice/FX/fee, subscription period, provider account и purchase allocation, баланс/квоты только как observations. Для PAYG сверить физические quantities и invoice/credits/discounts; для подписки не сверять invoice напрямую с reference USD, распределять по согласованному правилу. Выделить usage outside gateway, paid overage и недоиспользованную ёмкость.
5. Сопоставить product ledger: payment/grant event, subscription period, account mapping, versioned pricing policy, debit/adjustment/refund, opening+grants−debits±adjustments=closing balance в одной шкале. Сверить budget windows по owner отдельно (не суммировать user+key+org). Выяснить late settlements и неподтверждённый provisioning.
6. Зафиксировать расхождения и допуск: expected precision, currency, closed vs open period, invoice lag, duplicates/unpriced/estimated. Не закрывать неизвестное нулём. Correction entry с reason/id/evidence, а не переписывание закрытых записей. Секреты и реальные бизнес-данные хранятся в разрешённой системе, не в публичном skill.

## Минимальный dashboard

KPI: реальные затраты/выручка за период, валовая/маржинальная прибыль с явной базой, допустимый остаток клиентских средств в его шкале, прогноз расходов до конца периода, unpriced/unknown usage, ёмкость ограничивающих upstream окон. Таблица provider×model×period: input/read/write по TTL/output, физические попытки, reference cost, purchase COGS (actual/allocated/estimated), cost/1M при workload, доход (если есть корректная атрибуция), margin; не превращать чужие квоты в USD.

Дополнительно только при необходимости: cash vs accrued, FX/fees, idle allocation, projected full-utilization liability, fallback mix, cache hit по токенам, p95 TTFT для компромисса цены/качества. Показывать period, currency, rate version и метку факт/оценка рядом с каждым спорным числом. Forecast не прибавляется к историческому итогу второй раз. Для закупочного сценария с cache read 80% показать обычный/read/write/output, no-cache vs cache PAYG, абсолютную и относительную разницу, отдельно fixed cash-out и модельную unit cost подписки. Для flat subscriptions показывать 0/неизвестный denominator как undefined, не $0/M. Сравнения по смешанным токенам только при одинаковом workload и явном периоде.

## Алерты и действия

- unpriced/settlement disabled/usage missing/unknown provider cost → расследование, предупреждение и по согласованной policy изоляция route; gateway не обязан автоматически deny при отсутствии цены.
- spend/burn превышает план или upstream window близок к исчерпанию → оценка оставшегося периода, осторожный failover, проверка paid overage; не сбрасывать quota автоматически.
- negative contribution, рост cache write и падение hit, увеличение retries → сравнить workload и версию ставок; только потом менять routing/price/tier.
- invoices, duplicate event или budget reconciliation mismatch → hold финансовое закрытие и проверить ledger. Мониторинг должен быть read-only по умолчанию, автоматические изменения требуют отдельной авторизации.
