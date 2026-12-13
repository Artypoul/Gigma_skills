# Интеграции: CLI, MCP, приложение/ERP

Источники: [CLI clients](https://gproxy.leenhawk.com/ru/guides/cli-clients), [MCP](https://gproxy.leenhawk.com/ru/guides/mcp-servers), [embedding](https://gproxy.leenhawk.com/ru/development/embedding), [architecture](https://gproxy.leenhawk.com/ru/development/architecture).

## Клиенты

OpenAI-compatible client обычно указывает base URL с `/v1`; проверь, добавляет ли SDK `/v1` сам. Claude Code — базовый URL и auth конфигурация Claude; Codex — Responses-compatible endpoint и соответствующий model provider. Нельзя механически назначать Claude Messages на Responses или Chat на streaming Responses. Нативные CLI также запрашивают provider service endpoints (usage/account, и др.); `x-gproxy-view` влияет на представление, зависит от канала. Не обещай 100% совместимость всех CLI функций. Точный конфиг по версии клиента/официальным docs. В режиме API key не передавай upstream OAuth secret в клиент.

## MCP

Регистрация MCP provider channel `mcp` с endpoint streamable HTTP, credentials scoped к user/team/org. Два пути: `/connect/mcp/<name>` — конкретный сервер, `/connect/mcp` — агрегатор, где tool names namespaced `server__tool`; `?servers=a,b` может сужать набор. Имя в агрегаторе ограничено 64 символами и допустимым набором символов; при несовместимом имени использовать конкретный сервер. Для OAuth upstream требуется динамическая регистрация; если сервер её не поддерживает, login этим способом на pinned версии невозможен. Client OAuth token требует `gproxy:mcp`.

### MCP scope — отдельная модель допуска

Model permissions, модельные маршруты и rewrite rules к MCP не применяются. Субъект scope — **ровно один** userId или apiKeyId (не оба). Без правил субъекту разрешены видимые серверы. При наличии правил unmatched tool запрещён; большой priority важнее, при равном deny выигрывает. Правила key только сужают user rules: разрешить должны оба. Действует также для instance admin. Формы `mcp:*`, `mcp:<server>:*`, `mcp:<server>:<tool>`, `mcp:*:<tool>`, `mcp:<server>:@read` / @write / @destructive; * — целый сегмент, не glob внутри имени. API `/admin/api/mcp-scopes`, subject не меняется PATCH. Проверить tool list и прямой запрещённый вызов (Unknown tool), audit `mcp.tools.call`, scope user/key, чужие credentials, unknown tool nature и изменение списка. Не полагаться на классификацию характера tool как единственный контроль.

### Транспорт и состояние

По pinned guide поддерживаются stateless MCP 2026-07-28 и более ранние session revisions; upstream session mapping сохраняется долговременно. Нет downstream SSE/GET stream, prompts/resources и progress; client-initiated tools через JSON. Server-initiated sampling/elicitation ограничены input_required при обеих сторонах 2026-07-28; не обещать все возможности. Tool list cache 5 минут per server/credential. Upstream 401 может привести к одному refresh/retry, при повторном отказе 502 JSON-RPC, без передачи WWW-Authenticate. Не обходить scope выдачей upstream secret.

## Пример интеграции внешнего продукта

Для DeepWork используй [фактическую цепочку доступа](deepwork.md). Пример ниже не даёт оснований обращаться к ERP при проверке API Work.

```
Desktop / client ── data plane (gateway key / OAuth token) ──> GPROXY ──> upstream
Backend API Work / ERP ── control plane (server-side management key) ──> GPROXY
IdP / Gigma Auth ── identity + subscription state ──> Backend API Work
```

Решения условны: внешняя система может использовать свой IdP и PKCE, а GPROXY может выступать самостоятельным issuer — это разные потоки. Не подменять Gigma Auth GPROXY OAuth автоматически. Если в продукте пользователь логинится через внешний IdP, backend подтверждает identity, идемпотентно находит/создаёт mapping пользователя GPROXY и отдельно выдаёт обычный scoped API key согласно согласованной архитектуре. У Desktop нет admin key. Для auto-provisioning проверить POST `/admin/api/users`, `/admin/api/api-keys`, `/admin/api/permissions`, `/admin/api/quotas` и scopes. Внешний user ID → mapping → GPROXY user ID; ID ключа, владельцы, тарифные права и состояние синхронизации хранятся в БД, без хардкода.

Bootstrap с уникальным external identity, блокировкой/unique constraint и reconcile при повторе: после timeout проверить уже созданный объект, не создавать второй вслепую. Секрет одноразовой выдачи безопасно вернуть только авторизованному владельцу; в Desktop — хранилище OS. При отзыве/понижении тарифа обновить права, budget, ключи и проверить отрицательные тесты. Management credentials никогда не проходят data plane. Отдельно оценить, нужен ли дополнительный runtime-proxy: не вводить hop без измеримого эффекта, если клиент может напрямую выполнять data-plane запросы.

Финансовая политика продукта: применяй соседний `gproxy-finance/SKILL.md`, особенно `references/04-plans-and-controls.md` и `05-reconciliation.md`. GPROXY не заменяет платёжный биллинг; используйте собственный журнал, версии тарифов, сверку usage и отдельное резервирование hard cap только при обязательном enforcement на всех путях. Прямое обращение Desktop в GPROXY не проходит внешний reserve автоматически.
