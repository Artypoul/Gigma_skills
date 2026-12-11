# Разрешённый объём работы: лимиты, квоты, бюджеты

Источники: [permissions](https://gproxy.leenhawk.com/ru/guides/permissions), [console](https://gproxy.leenhawk.com/ru/guides/console), [pricing](https://gproxy.leenhawk.com/ru/reference/pricing).

## Различай четыре независимые сущности

| Механизм | Что измеряет | Когда применяется |
|---|---|---|
| Request rate | количество запросов в окне | admission |
| Concurrency | активные запросы, включая незавершённый stream | admission / release |
| Spend budget | расчётную стоимость в USD у user/key/org/team | проверка до вызова, списание после |
| Upstream quota | окно/баланс самого аккаунта поставщика | upstream + health/observations |

Локальные ограничения credentials и provider defaults — ещё один уровень. Default провайдера работает отдельно на каждый credential. Одноимённое включённое override заменяет default; отключение override возвращает default, а не убирает ограничение. Сброс default влияет на наследников; reset локальной quota не изменяет внешнюю.

Rate limit поля: `metric`, `limitValue` (decimal string), `periodSeconds`, `scope` (`shared`, `user`, `key`), опциональные userId/apiKeyId/modelPattern/enabled. Concurrency считает длительность активного вызова; прочие названия метрик rate-limit не становятся TPM. Для токенов/стоимости не объявляй произвольную метрику RPM как токенную. Shared cache необходим для общих счётчиков; отказ backend должен блокировать контролируемые запросы.

## Допуск и расход

После аутентификации: OAuth scope → модельные permission → видимые credentials → применимые budgets → request limits. Budget перепроверяется перед upstream; счёт известен после обмена. Параллельные in-flight requests способны выйти за лимит: нативный бюджет — не hard cap. Бюджет применяется к key, user и фактическим group bindings; team membership сам по себе не означает debit родительской org. Отдельно проверяй `instance.enableSettlement` в Settings (при false бюджеты не проверяются) и покрытие цен.

## Подписка как продукт (инженерная рекомендация)

Для финансового жизненного цикла, точных period/anchor/reset, версии тарифов, allowances и контроля убытков открой соседний `gproxy-finance/SKILL.md` (особенно `references/02-panel-finance.md` и `04-plans-and-controls.md`).

GPROXY обеспечивает metering и локальные budgets, но не следует считать его полноценной биллинговой системой подписок. Планы, период продления, платёжный статус, тарифные права и резервирование средств должны иметь владельца в приложении/ERP. Не сбрасывать все бюджеты при продаже одного тарифа. В одном месте хранить политику, а в GPROXY применять вычисленные разрешения и бюджеты через идемпотентную синхронизацию с mapping IDs.

Если лимит обозначен «условный доллар», а не USD, документируй отдельно conversion policy и версию ставок. Нативная шкала GPROXY — USD; в неё нельзя молча записать произвольные единицы и затем считать отчёт реальными долларами. Для жёсткого бюджета нужен внешний атомарный reserve/settle/release с bounded worst case и сверкой, либо явно принять overrun и управлять concurrency.

## Проверки

Тесты: limit per key vs shared; два параллельных streams; отключение cost accounting (только тестовый контур); отсутствие цены; expiry и смена тарифа; отсутствие double debit; смена периода и сброс только целевого scope. Не сбрасывать лимиты для обхода upstream условий.
