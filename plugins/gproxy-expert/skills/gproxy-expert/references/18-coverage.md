# Матрица покрытия документации

База v4.3.4, docs commit `cc6b9fe3f579d2925433c21e6f680a3704e631b9`. Это карта доступности тем, не утверждение о полной дословной локальной копии.

| Официальный раздел | Локальные знания | Глубина |
|---|---|---|
| ru/index.mdx, ru/download.mdx | 01-console, 09-operations, 15-deployment-migration | выбор поставки, не актуальные ссылки/хэши бинарников |
| ru/introduction/concepts.mdx | 01-console, 03-routing, 04-access | модель сущностей |
| ru/getting-started/quick-start.mdx, first-request.mdx | 01-console, 02-providers, 10-api | первый безопасный запрос |
| ru/guides/console.mdx | 01-console, 05-limits, 06-pricing, 16-runtime-security | основные экраны и поля |
| ru/guides/providers.mdx | 02-providers, 13-channel-specialization, channel-index.json | все ID/capability flags, отдельные provider cases; не все config semantics |
| ru/guides/models.mdx | 03-routing, 06-pricing, 14-protocols-resources | route/namespace/catalog |
| ru/guides/users-and-keys.mdx, permissions.mdx | 04-access, 05-limits, 11-integrations | keys/org/team/admission |
| ru/guides/cli-clients.mdx | 04-access, 07-cache-rules, 11-integrations, 14-protocols-resources | OAuth/CLI/affinity |
| ru/guides/claude-caching.mdx | 06-pricing, 07-cache-rules, 12-runbooks | cache/TTL/экономика |
| ru/guides/gemini-tool-delivery.mdx | 14-protocols-resources | поведение и риски; exact markers требуют оригинала |
| ru/guides/rules.mdx | 03-routing, 07-cache-rules, 13-channel-specialization | порядок, selectors, stream, endpoints |
| ru/guides/mcp-servers.mdx | 11-integrations, 16-runtime-security | регистрация, scopes, audit, transport |
| ru/guides/observability.mdx | 08-observability, 16-runtime-security | usage/capture/retention |
| ru/reference/channel-catalog.mdx | 13-channel-specialization, channel-index.json | 41 generated channel + отдельно MCP |
| ru/reference/configuration-schema.mdx, configuration.mdx | 09-operations, 15-deployment-migration, 16-runtime-security, config-facts.json | boot schema facts, runtime DTO facts |
| ru/reference/database.mdx | 09-operations, 16-runtime-security | DB, leases, sync, backup |
| ru/reference/http-api.mdx, routing-table.mdx | 03-routing, 10-api, 14-protocols-resources, api-contracts.json | все 349 method/path, query/body media/status, security declarations; вложенные data-plane схемы частичны |
| ru/reference/pricing.mdx | 05-limits, 06-pricing, 08-observability | unit/tiers/settlement/metrics |
| ru/deployment/containers.mdx, lite.mdx | 09-operations, 15-deployment-migration | выбор host и ограничений |
| ru/deployment/v2-to-v3.mdx, v2-to-v4.mdx, v3-to-v4.mdx | 15-deployment-migration | безопасный маршрут и checks; exact offline migration script требует оригинала |
| ru/development/architecture.mdx, embedding.mdx, building.mdx, adding-a-channel.mdx | 17-sdk-development, 03-routing, 09-operations | архитектурный ориентир, не замена checkout |
| ru/legal/privacy.mdx | 16-runtime-security | сетевые потоки/ретеншн; не юридическое заключение |
| generated/{openapi,channels,configuration.schema,configuration.defaults}.json, snippets/generated/{channels,configuration}.ru.mdx | api-contracts.json, management-schema-facts.json, channel-index.json, config-facts.json | структурные факты; полный оригинал доступен по manifest |

## Что не обещает профиль

- Доступ к работающему экземпляру, его версии, реальным данным, аккаунтам или текущим условиям поставщиков.
- Все вложенные schema variants для каждого data-plane протокола, полный UI/видео, исходный Rust API, полный рецепт миграции без исходников или точный контракт новой версии.
- 100% фактологическую проверку каждого параграфа MDX или успешную модельную оценку только потому, что страницы перечислены.

Для пробела открой проверенный snapshot или runtime контракт, отметь, что неизвестно. Не выдумывай write payload, версию или данные. При отсутствии сети продолжи независимую проверку по локальным фактам; если точного контракта недостаточно, останови только соответствующую опасную операцию.
