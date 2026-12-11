# Маршруты, протоколы и failover

Источники: [модели](https://gproxy.leenhawk.com/ru/guides/models), [таблица маршрутов](https://gproxy.leenhawk.com/ru/reference/routing-table), [архитектура](https://gproxy.leenhawk.com/ru/development/architecture). Закреплённые docs — см. SOURCES.

## Разрешение модели

Публичный route name (`coding`) задаёт группу целей. `provider/model` ограничивает выбор одним провайдером; mount `/provider/v1` позволяет указывать имя без этого префикса. Namespace `product/coding` формируется именем маршрута, не является отдельным tenant. Избегай коллизий первого сегмента с именем provider: при совпадении namespace имеет приоритет. `GET /v1/models` выдаёт настроенный доступный каталог; `/portal/api/models` также показывает запрещённые строки с `permitted: false`. Переименование provider меняет его mount, поэтому route aliases предпочтительнее как долгоживущий API-контракт.

## План запроса

Route member: `routeId`, `providerId`, `upstreamModel`, `tier`, `weight`, `enabled`. Маршрут: `name`, `strategy`, `sessionAffinity`, `maxAttempts`, `enabled`. Движок выбирает разрешённый provider и credential, выполняет конверсию/правила, вызывает upstream, конвертирует ответ и учитывает расход.

| Strategy | Поведение |
|---|---|
| `failover` | Сохраняет порядок приоритетных целей |
| `round_robin` | Ротация внутри лидирующей группы |
| `weighted` | Плавное взвешенное распределение внутри группы |

Меньший tier приоритетнее; сравнение учитывает здоровье и вес, а стабильный ID разрешает равенство. Разные уровни не балансируются вместе. Ротационные счётчики процесса не глобальны. Affinity предпочитает предыдущий успешный target в пределах допустимой ведущей группы. Это не абсолютное закрепление.

**Два уровня повторов:** сначала другие пригодные credentials выбранного провайдера, затем другая цель. Общий attempt budget ограничивает весь план. Обычно смена цели допустима при недоступности credential, transport error, upstream 401/403/429/5xx; не следует повторять при запрете вызывающего, исчерпании бюджета, отмене, неверном маршруте или локальной ошибке конфигурации/хранилища. Конкретный error class проверяется в логах. После начала отдачи stream не обещать прозрачное продолжение на другом upstream: есть риск дублирования событий или инструментов.

## Протоколы

| Клиентский формат | Типичный путь |
|---|---|
| OpenAI Chat | `POST /v1/chat/completions` |
| OpenAI Responses | `POST /v1/responses` |
| Claude Messages | `POST /v1/messages` |
| Gemini | `POST /v1beta/models/{model}:generateContent` |
| Gemini stream | `POST /v1beta/models/{model}:streamGenerateContent` |

Поддержка конкретной операции зависит от channel, provider и модели. Конверсия не создаёт отсутствующие capabilities. Проверь tool calls/results, reasoning, изображения, terminal events, cancellation, usage отдельно. Operation rules и operation endpoints меняют протокол/URL, а не балансировку маршрута. Офлайн доступны facts для всех методов/путей; полные nested data-plane schemas — в проверенном OpenAPI. WebSocket и SSE не взаимозаменяемы. См. [14-protocols-resources.md](14-protocols-resources.md).

## Практические стратегии (рекомендации)

Для горячего кэша — отдельный маршрут совместимых моделей, affinity и стабильная сессия. Для резервного поставщика — tier выше, проверка цен и форматов, тест на отказ. Для фиксированного прайса — не объединять модели с несопоставимой себестоимостью без согласованного расчёта. Для долгих streams — измерять p95 TTFT, время до конца, долю оборванных/повторных запросов и release concurrency slot.
