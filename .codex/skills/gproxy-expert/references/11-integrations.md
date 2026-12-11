# Интеграции: CLI, MCP, приложение/ERP

Источники: [CLI clients](https://gproxy.leenhawk.com/ru/guides/cli-clients), [MCP](https://gproxy.leenhawk.com/ru/guides/mcp-servers), [embedding](https://gproxy.leenhawk.com/ru/development/embedding), [architecture](https://gproxy.leenhawk.com/ru/development/architecture).

## Клиенты

OpenAI-compatible client обычно указывает base URL с `/v1`; проверь, добавляет ли SDK `/v1` сам. Claude Code — базовый URL и auth конфигурация Claude; Codex — Responses-compatible endpoint и соответствующий model provider. Нельзя механически назначать Claude Messages на Responses или Chat на streaming Responses. Нативные CLI также запрашивают provider service endpoints (usage/account, и др.); `x-gproxy-view` влияет на представление, зависит от канала. Не обещай 100% совместимость всех CLI функций. Точный конфиг по версии клиента/официальным docs. В режиме API key не передавай upstream OAuth secret в клиент.

## MCP

Регистрация MCP provider channel `mcp` с endpoint streamable HTTP, credentials scoped к user/team/org. Два пути: `/connect/mcp/<name>` — конкретный сервер, `/connect/mcp` — агрегатор, где tool names namespaced `server__tool`; `?servers=a,b` может сужать набор. Model permissions не управляют MCP. По умолчанию при доступном credential MCP разрешён; вводить explicit scopes отдельно (`mcp:<server>:<tool>` и `@read`, `@write`, `@destructive`). MCP при равном приоритете предпочитает deny; не переносить эту семантику на model permissions. OAuth token нуждается в `gproxy:mcp`. Проверить audit `mcp.tools.call`. Не полагаться на классификацию характера tool как единственный контроль. По документации v4 агрегатор проксирует tools, но не все prompts/resources/progress, имеются ограничения транспорта и OAuth dynamic registration. Проверять актуальную версию, а destructive операции запрещать по умолчанию на уровне продукта.

## Предлагаемая схема для внешнего продукта (не факт о текущем развёртывании)

```
Desktop / client ── data plane (gateway key / OAuth token) ──> GPROXY ──> upstream
Backend API Work / ERP ── control plane (server-side management key) ──> GPROXY
IdP / Gigma Auth ── identity + subscription state ──> Backend API Work
```

Решения условны: внешняя система может использовать свой IdP и PKCE, а GPROXY может выступать самостоятельным issuer — это разные потоки. Не подменять Gigma Auth GPROXY OAuth автоматически. Если в продукте пользователь логинится через внешний IdP, backend подтверждает identity, идемпотентно находит/создаёт mapping пользователя GPROXY и отдельно выдаёт обычный scoped API key согласно согласованной архитектуре. У Desktop нет admin key. Для auto-provisioning проверить POST `/admin/api/users`, `/admin/api/api-keys`, `/admin/api/permissions`, `/admin/api/quotas` и scopes. Внешний user ID → mapping → GPROXY user ID; ID ключа, владельцы, тарифные права и состояние синхронизации хранятся в БД, без хардкода.

Bootstrap с уникальным external identity, блокировкой/unique constraint и reconcile при повторе: после timeout проверить уже созданный объект, не создавать второй вслепую. Секрет одноразовой выдачи безопасно вернуть только авторизованному владельцу; в Desktop — хранилище OS. При отзыве/понижении тарифа обновить права, budget, ключи и проверить отрицательные тесты. Management credentials никогда не проходят data plane. Отдельно оценить, нужен ли дополнительный runtime-proxy: не вводить hop без измеримого эффекта, если клиент может напрямую выполнять data-plane запросы.

Финансовая политика продукта: см. 05-limits и 06-pricing. GPROXY не заменяет платёжный биллинг; используйте собственный журнал, версии тарифов, сверку usage и отдельное резервирование hard cap при необходимости.
