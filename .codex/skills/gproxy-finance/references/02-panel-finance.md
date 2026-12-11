# Управление финансами в панели и API

База v4.3.4 / generated OpenAPI 4.3.2. Точные структуры из соседнего `gproxy-expert/references/api-contracts.json` и `management-schema-facts.json`. Для вызова admin API — разрешённый management key или console session и фактически предоставленный scope. Не давать admin access клиентам. Все пути ниже относительно gateway origin.

## 1. Read-only обследование

| Экран / задача | API и данные |
|---|---|
| Общие настройки: включены учёт стоимости и хранение usage | GET /admin/api/settings → instance.enableSettlement, enableUsage, retention |
| Модели: глобальная цена | GET /admin/api/price-rules, /price-rates, /price-tiers (каждый под /admin/api) |
| Провайдеры → Модели: provider-specific цена | те же API, providerId/rule ID; GET /admin/api/provider-models |
| Управление доступом → Пользователи/Ключи → Бюджет расходов | GET /admin/api/quotas, /quotas/status?owners=user:<id>,api_key:<id> |
| Провайдер → Учётные данные: лимиты и фактические upstream окна | GET /admin/api/credentials/usage, /credentials/{id}/quota, /credentials/{id}/limits, /credentials/{id}/quota-observations |
| Использование и статистика | GET /admin/api/usage, /usage/records |
| Личный кабинет пользователя | GET /portal/api/usage, /portal/api/quota |

Применяй обычную пагинацию, server-returned IDs, явный временной фильтр и scope. Формат owners — comma-separated `kind:id`, URL encode; status возвращает limit/used, quotaId/windowId, startsAtMs/endsAtMs/resetsAtMs. Значения `used` в разных owners описывают расход по разным ограничениям одного трафика, а не независимые суммы для P&L.

## 2. Ставки

В GPROXY v4 цены формируются из price_rules → price_rates → price_tiers. Canonical matching и priority — в expert 06-pricing; provider-specific выигрывает global, внутри группы меньший priority. Правила сопоставляются с upstream model, не публичным именем route. Ставки USD, decimal strings; строки без собственной цены cache read наследуют input. Для общей цены достаточно global только при одинаковой политике для всех providers. Для разных **утверждённых configured rates** одного имени модели используй provider-specific rules. Не переносить новую фактическую себестоимость поставщика в gateway rate автоматически: сначала определить выбранную settlement basis, эффект на действующие бюджеты и план cutover. Не делай отдельные provider credentials только ради переименования тарифа без доказанной необходимости.

Синтетические JSON-примеры (не исполнение):
- POST /admin/api/price-rules: `{"providerId":"<verified-id>","modelPattern":"<upstream-model>","currency":"USD","priority":0,"enabled":true}`.
- POST /admin/api/price-rates: `{"priceRuleId":"<returned-rule-id>","metric":"cached_input_tokens","unit":"token","unitQuantity":"1000000","value":"0.30"}`.
- Для `cache_creation_tokens` можно задать условие `{"ttl_seconds":300}` и отдельную fallback rate. `cacheCreationPerMillion` в price tiers — массив `[{"ttlSeconds":300,"price":"3.75"}]`, цена за 1M. Для rate condition и tier DTO не смешивать `ttl_seconds` и `ttlSeconds`.
- Тарифы по контексту/фактически выданному service tier сверяй отдельно; не суммируй fallback и conditional rate. Для request/media units multiplier service tier не применяется.

Нативные CRUD и batch доступны для price rules, rates, tiers. Batch одного семейства — одна ревизия, но последовательность разных семейств не обещает общий atomic commit. При публикации multi-entity pricing избегай промежутка unpriced (например staged test route и controlled cutover). `POST /admin/api/default-model-catalog/apply-prices` с `overwrite:false` сохраняет существующие правила, но release catalogue не доказывает актуальную закупочную цену. Сначала dry analysis, snapshot, выбор моделей; не применять overwrite:true или массовые изменения по умолчанию. Проверить warning logs: невалидные строки могут быть пропущены при сборке snapshot, а трафик продолжит обслуживаться.

## 3. Клиентские бюджеты

`POST /admin/api/quotas` с `ownerKind` (user/api_key/team/org), `ownerId`, `metric:"cost"`, `unit:"USD"`, `limitValue` (string), `period`; опционально `windowKey`, `periodSeconds`, `anchorAtMs`, `modelPattern`, `enabled`. PATCH /admin/api/quotas/{id} — только нужные поля. На создании ключа POST /admin/api/api-keys поддерживает вложенный budget с обязательным limitValue: key и initial budget сохраняются вместе; это не транзакция внешнего платежа.

В v4.3.4: `5h`, `1d`, `7d` — фиксированные последовательные окна от anchorAtMs (epoch 0 по умолчанию), не sliding; `1m` — календарный месяц UTC, а не 30 дней от оплаты; `total` — постоянное окно; custom с положительным periodSeconds. Не обещай автоматическое совпадение месячного окна GPROXY с подпиской клиента. Читай фактические startsAtMs/resetsAtMs. Бюджет по pattern относится к upstream model; без modelPattern применяется ко всем подходящим запросам.

Все применимые включённые budgets должны проходить (AND). Ключ, user, фактические team/org bindings; только team не списывает бюджет родительской org. Отдельно request rate/concurrency и operator limits ownerKind provider/credential. Provider default limit применяется на каждый credential, не на сумму всех аккаунтов. Заданное имя windowKey участвует в конфигурации; проверяй наследование перед изменением.

## 4. Три разных сброса и одно ограничение расходов

| Операция | Реальный смысл |
|---|---|
| POST /admin/api/quotas/{id}/reset | закрывает текущее окно caller budget и открывает новое; сохраняет историю, меняет anchor; для 1m новое окно до ближайшей календарной границы |
| POST /admin/api/quotas/{id}/limit-reset | local operator limit; provider default влияет на наследующих credentials |
| POST /admin/api/credentials/{id}/quota-reset | upstream reset если поддержан; может стоить денег, не взаимозаменяем с локальным reset |

До upstream reset можно изучить quota-reset-credits и условия поставщика; запрос quota-probe обращается upstream, поэтому проверять разрешение и нагрузку. Health-reset — не сброс средств или подписки. Ручной reset требует полномочий, snapshot старого окна, подтверждения суммы и периода, проверки нового windowId и late settlement. После ambiguous timeout не повторять reset вслепую. Нельзя компенсировать неопределённый ответ массовым reset.

Native spend budget проверяет остаток до вызова, списывает после; in-flight запросы, fallback и ошибки учёта могут дать превышение/пропуск. Не отключать enableSettlement или enableUsage; нулевая цена/отсутствие matching rule не останавливают запрос автоматически. Настрой внешний мониторинг и при необходимости enforceable control plane, см. 04-plans-and-controls. Никогда не выдавай прямой upstream secret для потока с обязательным gateway metering.
