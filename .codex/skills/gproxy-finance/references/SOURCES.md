# Источники и границы

GPROXY v4.3.4: commit `ed7975939bbcd42d0c1538470ca6d303ba23d2e5`; docs submodule `cc6b9fe3f579d2925433c21e6f680a3704e631b9`; generated OpenAPI 4.3.2. Общий манифест, schema facts и порядок загрузки оригиналов остаются в соседнем `gproxy-expert`.

Проверяемые ссылки (immutable):
- [Pricing rules, units, cache, tiers, budgets](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/reference/pricing.mdx)
- [Console cost budgets and reset](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/guides/console.mdx)
- [Permissions and admission](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/guides/permissions.mdx)
- [Observability](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/guides/observability.mdx)
- [Fixed-scale money](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/reference/database.mdx)
- [Settlement and metering](https://github.com/LeenHawk/gproxy-docs/blob/cc6b9fe3f579d2925433c21e6f680a3704e631b9/ru/development/architecture.mdx)
- [Quota DTO and estimatedAllowanceUsd](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-sdk/src/dto/quota.rs)
- [Budget window semantics](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-core/src/budget.rs)
- [Budget owner chain](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-app/src/admission/budgets.rs)
- [Usage DTO and grouping](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-sdk/src/dto/usage.rs)
- [Physical usage record identity](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-store/src/entity/usage/usage_record.rs)
- [Usage time filtering](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-core/src/usage_scan.rs)
- [Usage queries and pagination](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-sdk/src/query/usage.rs)
- [Admin quota status/reset routing](https://github.com/LeenHawk/gproxy/blob/ed7975939bbcd42d0c1538470ca6d303ba23d2e5/crates/gproxy-host-axum/src/admin/config.rs)

Факты о шлюзе извлечены из документации, схемы и перечисленных исходников; методика закупок, pricing policy, revenue recognition, forecast и ledger — инженерные рекомендации, не штатные функции GPROXY. Реальные тарифы, инвойсы, подписки, квоты, API Work и панель конкретного владельца не проверены. Перед любым write verify runtime/version, полномочия и условия поставщика. В публичный репозиторий не включаются приватные закупочные данные и полные оригиналы документации.
