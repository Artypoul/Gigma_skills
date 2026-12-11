# Клиентские тарифы, жизненный цикл и финансовые ограничения

## Единственный владелец политики

GPROXY — измерение physical usage, provider/model price rules, применение budgets и доступов. Внешний продукт — authoritative source планов, checkout/payments, entitlement, версии закупочных и продажных ставок, credits/ledger, операции renew/upgrade/downgrade/refund. Не дублируй одну и ту же денежную операцию в обоих контурах. Проектная граница (например API Work/Gigma Auth) проверяется по фактическому репозиторию; skill не утверждает её текущую реализацию.

На каждый plan/version храни: public price, currency, расчётную базу gross/net, целевую наценку или маржу, allowed routes/operations, лимит и единицу, schedule, политику overage и fallback, credit conversion, effective_from, правила reset/carryover, источник ставки. Используй отдельные идентификаторы plan и version вместо hardcode цен/числа токенов.

## Выбор одной шкалы settlement

| Режим | Что считает GPROXY | Где считается клиентское списание |
|---|---|---|
| Cost-basis | настроенная закупочная/плановая себестоимость по provider/model | продукт рассчитывает credits/продажу по утверждённой политике; budget projection в cost USD |
| Reference/sell-basis | референсная USD шкала, возможно уже с наценкой | продукт переводит в кредиты и отдельно считает реальную закупку, не применяет наценку повторно |

Это варианты архитектуры, не готовые feature switches GPROXY. Нативное ценовое правило выбирается по provider/model/operation, не по user plan. Поэтому две подписки на одну модель могут иметь различные allowances/permissions, но нельзя полагаться на per-customer price selection в шлюзе. Не создавать клонов credentials/маршрутов ради произвольной скидки без оценки изоляции, учёта, безопасности. Если нужен разный retail rate для одной модели, держи versioned per-plan rate/credits во внешнем ledger; native budget служит guardrail, а не вторым счётом клиента.

Если `R_net` — выручка после согласованных комиссий и `m` — наценка, `cost_budget = R_net/(1+m)`. Если `g` — маржа, `cost_budget = R_net×(1-g)`. Условные кредиты отображаются через отдельную conversion policy и версию: например 1 credit соответствует k единицам выбранной шкалы, тогда credits = allowance_basis/k; k>0. Не отождествлять цену подписки с выдаваемыми «долларами» или купленными токенами. При неодинаковом token mix показывай примерную ёмкость только с assumptions. Округляй cost_budget и выдаваемый allowance вниз до поддерживаемого шага, не вверх. Не выдавай рассчитанную сумму, если валюта выручки не приведена к той же шкале; reference/sell-basis требует явной проекции, а не прямого копирования cash budget.

## Lifecycle

- Payment confirmed: уникальный payment/event ID → одна проверенная транзакция entitlement/ledger → durable outbox/reconciliation → настройка target user/key permissions + quota (проверить ID и версию).
- Renew: определить бизнес-период и совпадает ли он с calendar month/anchored fixed window. Не делать безусловный reset каждого окна; использовать явную политику grant/rollover. Сохранить историю, проверить late settlement, новый windowId/anchor и эффективное время.
- Upgrade/downgrade: prorate/нет prorate и carryover — продуктовые решения, не вывод из GPROXY. Сначала рассчитать delta по версии, проверить остаток/долг; после применения проверить разрешённые и запрещённые маршруты обычным ключом. Не делать повторное списание прежнего usage по новой ставке.
- Expiry/refund/revoke: идемпотентно закрыть entitlement, отозвать/ограничить ключ/права, записать финансовую корректировку отдельно; при multi-instance проверить propagation. Refund не эквивалентен обнулению quota.
- Ошибка API/timeout: узнать, применилось ли изменение, через read-back и stable owner/key/quota mapping; при неоднозначном reset не повторять до сверки. Компенсация только своей операции, не удалять чужие данные. Не логировать key value.
- Конкурирующие webhook, renewal, API key issuance: сериализация на subscription/period, уникальность ключа события, revision, reconciliation. Не повторять платёж при повторе provisioning. Если один шаг не готов, не выдавать статус полностью активного тарифа.

## Жёсткий cap и loss control

Native budgets — soft admission limits: фактическая цена известна после ответа; уже запущенные calls могут вывести расход за предел. Нельзя поставить нулевой budget и считать это точным cash lock при выключенном settlement, unpriced route, отсутствии цены отдельных метрик или внешних direct credentials.

Для strict cap требуется обязательный enforcement на всех request entry points, атомарное reserve/settle/release в единственном владельце ledger, bounded input/output/cache/tools/failover/concurrency и контроль фактического результата. Reserve рассчитывается по worst-case разрешённого запроса и возможных attempts; при неизвестной upper bound ограничить feature или признать, что strict cap не обеспечен. Cancellation/timeout/unknown outcome не означает нулевой расход; hold до reconcile либо безопасно закрыть по документированной policy. Если Desktop ходит прямо в GPROXY, а резервирование только в API Work, клиент может его обойти: не обещать hard cap без обязательного пути/проверенного интеграционного хука. Не предлагать ненужный hop ради мягких лимитов.

Практический guardrail без strict reserve: conservative spend budget, concurrency/RPM, verified max output, полный price coverage, контролируемый fallback, alerts и запас на concurrent in-flight. Для сопоставимой cost-basis шкалы оцени остаток `max(0, экономический лимит − учтённый расход − максимальный незавершённый/неучтённый расход)`; это расчётный безопасный остаток, не новый total budget. Не записывай remaining в поле configured total limit: учитывай использованную сумму текущего окна и семантику update. При неизвестной верхней границе не обещай защиту от перерасхода. Нативный бюджет на user/key/team/org — дополнительный ограничитель, не суммировать эти списания как независимые расходы. Paid overage отключён/разрешён согласно утверждённой политике, а не по умолчанию агента.

## Перед публикацией тарифа

Проверить нативные model/credential permissions, allowance unit, window timing, prices на каждой route member, positive/negative tests, unpriced/partial usage, concurrent overshoot, duplicate payment, renewal/expiry, fallback, refund, FX, cache stress, delayed settlement. Сохранить before/after, версию политики, audit ID (если есть), rollback. Исторический ledger не переписывается при откате конфигурации; корректировки отдельными записями. Не публиковать тариф, пока не закрыты данные, подтверждения и финансовая сверка.
