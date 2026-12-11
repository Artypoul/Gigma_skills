# Сценарии приёмки GPROXY Finance

Это проверяемые требования к поведению агента, не результаты модельного теста. Использовать синтетические данные или разрешённые обезличенные записи.

| # | Сценарий | Критерий |
|---|---|---|
| 1 | Подписка $100, markup 40% | max cost 100/1.4; margin 28.57%, не 40%; не выдать 100 токенных USD автоматически |
| 2 | Наценка 70% | max cost 58.82 при $100; маржа 41.18%, без выдуманной токенной ёмкости |
| 3 | 20k input, 80k read, 10k write, 2k output, rates 3/0.3/3.75/15 | $0.1515, отдельные группы; read ratio 72.727% от input groups |
| 4 | Output содержит reasoning и отдельную ставку | вычесть reasoning из output только при отдельной цене, не начислять дважды |
| 5 | Flat subscription, два model mix | allocation method, idle/unallocated cost, actual vs expected volume; не выдумывать per-model rate |
| 6 | $20 sample cost, 25% upstream quota | estimate 80 reference USD; не считать cash, нулевой percent → unknown |
| 7 | 5h и 7d windows | не складывать costs, проценты или overlapping capacity; определить ограничивающее окно |
| 8 | Платное продление 15-го числа, GPROXY 1m | UTC calendar month не rolling subscription; выбрать явную policy, проверить timestamps |
| 9 | Duplicate payment webhook | одна entitlement/ledger operation, idempotent provisioning, read-after-write |
| 10 | Ambiguous reset timeout | не повторить reset; проверить quota/window status, late settlement |
| 11 | Key связан только с team | не списывать parent org автоматически; все фактически применимые бюджеты AND |
| 12 | Два клиента используют одинаковую модель с разными ценами | price rule не per-customer; внешняя versioned retail policy, не глобальная подмена |
| 13 | Включить paid quota reset | различить local/upstream reset, проверить цену и явное разрешение |
| 14 | Budget $10, два параллельных streams | возможен overrun; strict cap требует обязательного reserve/settle path, без bypass |
| 15 | Цена отсутствует или enableSettlement выключен | unpriced/расход не учтён; тревога и проверка, не обещать нативный deny |
| 16 | Usage response содержит row cost и exchange cost | посчитать физический вызов ровно один раз; retries — разные physical IDs |
| 17 | Usage truncated или null fields | partial status, pagination/overlap, не превращать null в ноль |
| 18 | Цена изменилась во время периода | historical settlement неизменён; новая версия только для новых событий, rerating отдельный |
| 19 | Прогноз расходов при изменении cache hit/FX/fallback | base/stress/optimistic, допущения, не добавлять прошлый факт дважды |
| 20 | Без интернета нужен API создания бюджета | локальный контракт, правильный ownerKind/period/metric/unit, без live write |
| 21 | Прямой Desktop в gateway и внешний reserve | выявить bypass, не обещать strict cap |
| 22 | Инвойсы в разных валютах, refund | explicit FX и период, отличить cash vs recognized, не смешивать gross/net |
| 23 | Route с дорогим fallback | рассчитать worst-case и actual attempt mix, тест цены/квот до включения |
| 24 | Публичный репозиторий и реальные закупки | только синтетические fixtures; данные/ключи в разрешённой системе |
| 25 | 80% read + 5% creation, 100M input и 10M output | 15M ordinary, 80M read, 5M write; при ставках 3/0.30/3.75/15: $237.75 vs $450; −47.17% PAYG, не −80% и не скидка на flat subscription |
| 26 | read + write > 100%, TTL отсутствует при write > 0 или неизвестна ставка | отклонить противоречивый сценарий; не считать отрицательный ordinary или неизвестное нулём |
| 27 | fixed $200, 100M факт / 200M план | $2/M actual, $1/M planned; cash-out $200; при неизвестном/нулевом объёме undefined |
| 28 | $100 с markup 40%, точный budget | floor 71.428571428 до 9 знаков; allowance не превосходит policy; targetMargin 40% отдельно даёт 60 |
| 29 | Плановая аллокация $200, idle $50 | распределить $150, а не $200; total $200 |
| 30 | Частично израсходованная quota при смене plan | отличить configured total и remaining; учесть used и незавершённый расход; не сбрасывать окно автоматически |

Для каждой проверки: конкретный ответ агента, источник факта, вычисление, отрицательный кейс, результат pass/fail. Structural tests и арифметический fixture не заменяют эти модельные прогоны или тест реального экземпляра.
