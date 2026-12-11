# Rust SDK, сборки и собственные каналы

Источники: [architecture](https://gproxy.leenhawk.com/ru/development/architecture), [embedding](https://gproxy.leenhawk.com/ru/development/embedding), [building](https://gproxy.leenhawk.com/ru/development/building), [adding a channel](https://gproxy.leenhawk.com/ru/development/adding-a-channel). Для изменения upstream кода необходим точный checkout/tag и лицензии; этот справочник — не копия исходников.

## Архитектурная граница

Core engine отвечает за попытки/конверсию/перезапись/наблюдение/расчёт. SDK собирает engine, конфигурацию, модельный план, вызовы, данные и sync. App отвечает за identity (users, keys, org/team), admission, scopes и issuer. Host (например Axum) за HTTP/WS routing, middleware/transport, CLI и console. SDK сам по себе не предоставляет полноценную multi-tenant авторизацию и сервер.

`GproxyBuilder::sqlite`, `sqlite_memory`, `database_url`, `connection` — формы создания SDK. Явно выбрать master_key либо plaintext_secrets; production plaintext не рекомендован. Build может синхронизировать схему и загрузить начальный snapshot; build_unsynced не проверяет совпадение схемы и применяется только при управляемом bootstrap. Cache, observer, file_storage, fetch_policy и sync mode — точки расширения. Для нескольких replicas — общее состояние и shared DB.

Call builder принимает OperationKey и WireRequest; `call` для запросов, `connect` для WebSocket. Обязателен caller scope; attribution, budgets, providers, credentials передаются из проверенного application layer. None в allowlist означает отсутствие ограничения, пустое множество — запрещено всё; ошибка при этом принципиальна для tenant isolation. session/agent_session_id, request_id, max_attempts, deadline и cancellation должны соответствовать жизненному циклу пользователя. Никогда не создавать общий fallback scope для всех tenants. Native channel restriction не отменяет права/себестоимость. Точная API surface и Cargo features сверяются с версией SDK.

## Нужен ли новый channel?

Если upstream отличается только origin/headers и уже поддержанным wire dialect, достаточно `custom`. Собственный канал нужен для нового auth, протокола, service methods или специальных возможностей, которые нельзя выразить конфигурацией. Не форкать core для одного адаптера. Добавление channel требует договорных полномочий на upstream и проверки license/attribution.

Ключевые контракты v4: UpstreamKind и BaseChannel, descriptor с capabilities/config keys, отдельные optional traits credentials/refresh/quota/service, preparation и rejection classification. Pending OAuth provider_state не должен раскрывать секреты. Refresh возвращает полный secret, хост делает CAS. Транспорт, cancellation, ограничение retries, settlement и health остаются на своих слоях. Не повторять неопределённый stream/tool side effect.

Сборка: проверять Cargo feature matrix (channels, store, cache, headless/console, native/WASM) и зависимости в закреплённом workspace, не переносить произвольные опции из другой версии. Console bundle, TypeScript export и API schema генерируются совместимо с Rust serde contracts. Для внешнего канала держать отдельный crate и host integration, фиксировать версии и не копировать секреты. Тесты: native protocol fixtures, conversion fixtures, credential refresh/CAS, retry/stream cancel, capability omission, usage, negative auth, build minimal/full и подходящие OS/host targets. Публикация через официальные release/update channels и подписи; пользователь не просил сборку или релиз шлюза.

## Граница глубины

Справочник покрывает архитектурные контракты и выбор пути. Он не содержит полный Rust API, Cargo manifests или пошаговый код каждого channel. Для конкретного implementation необходимо открыть закреплённые MDX и исходники соответствующего tag; если сети нет, предоставить проверенный локальный checkout. Не подменять этот prerequisite выдуманным trait или компиляцией, которую не запускали.
