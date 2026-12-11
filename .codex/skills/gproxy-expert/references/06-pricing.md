# Тарификация, кэш и юнит-экономика

Источники: [pricing](https://gproxy.leenhawk.com/ru/reference/pricing), [caching](https://gproxy.leenhawk.com/ru/guides/claude-caching), [usage](https://gproxy.leenhawk.com/ru/guides/observability).

## Настройка

В Модели — глобальная цена; в Providers → Models — provider-specific. Rule задаёт `providerId` (null = global), `modelPattern` (имя upstream, не публичный alias), `operation`, `currency` (USD), `priority`, `enabled`. Сначала provider-specific rules, затем global; в группе выигрывает наименьший `(priority,id)`. Это противоположно model permission priority. Нет совпадения → `dimensions.unpriced` и расчёт без цены, не отказ запроса. Для production — сигнализация и сверка всех обслуживаемых целей.

Rate: `priceRuleId`, `metric`, `unit`, `unitQuantity`, `value` — денежные числа как строки. Условные строки выбираются по совпадению условий и priority; они заменяют fallback, не прибавляются к нему. Контекстный tier выбирает достигнутый minPromptTokens; далее service tier с фактически предоставленным уровнем переопределяет или умножает унаследованную ставку. `null` наследует, 0 — бесплатно. Контекстный tier и service tier выбираются по наибольшему достигнутому порогу, равенство — меньшая пара `(priority,id)`. Явная цена service tier заменяет нижние ступени, multiplier умножает уже выбранную ставку.

## Четыре ключевые метрики

| Metric GPROXY | Смысл |
|---|---|
| `input_tokens` | обычный ввод после нормализации, без повторного начисления за cache groups |
| `cached_input_tokens` | чтение готового prompt cache |
| `cache_creation_tokens` | создание cache; группы различаются `ttl_seconds` |
| `output_tokens` | оплачиваемый вывод |

В GPROXY reasoning входит в output: если задана отдельная ставка reasoning, движок вычитает эти токены из output и начисляет их по отдельной цене; без ставки они остаются в output. Cache read без собственной цены наследует input, тогда как иные виды токенов без цены могут оказаться бесплатными. Отдельные media/tool metrics добавляй только для непересекающихся начислений; например `tool_calls` и `web_searches` не должны дважды оплачивать один вызов. TTL выбирает ставку, а не множитель. Для tiers используем `cacheReadPerMillion`, `cacheCreationPerMillion` (массив `ttlSeconds` + `price`, null fallback). Порог по контексту учитывает prompt tokens без повторного подсчёта; перед ETL сверяй `tokens`, `metrics` и нормализацию конкретного upstream. В сырых OpenAI usage поля cached часто входят в общий prompt; в сырых Anthropic usage input и cache counters могут быть раздельными. Сначала установи контракт конкретного источника и версии; не вычитай cached повторно из уже нормализованного `input_tokens`.

Для каждой нормализованной группы: `cost = amount × rate / unitQuantity`. Для токенов unitQuantity=1000000. Суммировать группы. Пример (синтетические цены, не цены поставщиков):

| Вид | Кол-во | USD/1M | USD |
|---|---:|---:|---:|
| обычный ввод | 20 000 | 3.00 | 0.060 |
| cache read | 80 000 | 0.30 | 0.024 |
| cache write | 10 000 | 3.75 | 0.0375 |
| output | 2 000 | 15.00 | 0.030 |
| Итого | 112 000 | — | 0.1515 |

Cache hit ratio (по токенам) = 80 000/(20 000+80 000+10 000)=72.727…%; это не процент запросов с hit. Для экономии сравни контрфакт той же модели, контекста и операций. Запись cache дороже чтения и может не окупиться. `estimated=true`, `completeness`, `null` и `unpriced` — отдельные флаги качества данных; нельзя превращать null в ноль без оговорки. Если usage полностью отсутствует, система может оценить токены локально — это не доказательство cache hit.

## Граница с финансовым управлением

Нативный GPROXY cost — расчёт по настройкам шлюза, не фактический банковский расход и не обязательно цена продажи. Для закупок подписок/PAYG, распределения себестоимости, markup/margin, клиентских allowances, прогноза и сверки применяй соседний `gproxy-finance`. Методика и примеры финансовых вычислений хранятся в его `references/01-economics.md`; не дублировать бизнес-политику здесь. Ставки, provider/model IDs и тарифные лимиты не хардкодить.
