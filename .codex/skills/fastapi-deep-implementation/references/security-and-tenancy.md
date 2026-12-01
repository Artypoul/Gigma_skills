# Авторизация, tenant isolation и безопасные границы

## Содержание

- [Порядок реализации](#порядок-реализации)
- [Tenant context](#tenant-context)
- [База данных и RLS](#база-данных-и-rls)
- [Токены и ключи](#токены-и-ключи)
- [Внешние URL и загрузки](#внешние-url-и-загрузки)
- [Секреты и наблюдаемость](#секреты-и-наблюдаемость)
- [Проверки](#проверки)
- [Первоисточники](#первоисточники)

## Порядок реализации

1. Найди фактические identity provider, credential types, точки доверия и авторитетный источник membership/permissions.
2. Для каждого use case опиши actor, tenant, действие, объект и разрешённые поля; права проверяй на этих уровнях.
3. Отдели проверенные identity/claims от пользовательского selector `tenant_id`, header или hostname.
4. Передавай неизменяемый проверенный security context в use case/repository; не читай новый tenant из случайного body в глубине вызова.
5. Защити данные ниже HTTP слоя: обязательный tenant scope, RLS или фактическое физическое разделение по политике проекта.
6. Проверь все альтернативные входы: jobs, WebSocket, exports, search, attachments, cache и admin endpoints.
7. До объявления гарантии выполни отрицательные тесты с чужим tenant и production-equivalent DB role.

Не проектируй права конкретного продукта по памяти. В GLAIM source token может быть публичным chat-scoped credential по канону проекта; это не административный ключ, не agent token и не основание расширять его scope.

## Tenant context

Заголовок `X-Tenant-ID`, URL и subdomain могут выбирать tenant, но не подтверждают право пользователя на него. Проверь membership/разрешённую делегацию относительно авторитетного источника и политики отзыва доступа. Host/proxy headers принимай только по настроенной trust-модели.

Для object lookup предпочитай запрос сразу с tenant scope. Не загружай произвольный глобальный объект с последующей забываемой проверкой в части routes. Выбор `404` или `403` согласуй с существующим контрактом и политикой раскрытия существования объекта.

| Поверхность | Что изолировать |
| --- | --- |
| Репозитории и query ports | Select/update/delete/bulk и raw SQL |
| Ограничения БД | Tenant-scoped uniqueness и связи между объектами |
| Кэш | Namespace tenant/объекта и необходимая версия прав |
| Object storage | Проверка владения перед подписанной ссылкой, непредсказуемые ключи |
| События/jobs | Tenant в durable envelope, проверка producer и consumer |
| Stream replay | Tenant + run + cursor, авторизация повторного подключения |

`ContextVar` удобен для correlation/lifecycle, но не должен быть единственным источником обязательного фильтра. Worker восстанавливает контекст из проверенного durable сообщения, а не из оставшегося состояния прошлой задачи.

## База данных и RLS

В схеме с общей таблицей составной FK `(tenant_id, parent_id)` → `(tenant_id, id)` предотвращает cross-tenant связь на уровне БД, если ссылка и уникальность настроены согласованно. Одного FK на глобальный `id` для этой гарантии недостаточно.

RLS добавляет защиту, но не заменяет проверку membership. Runtime role не должна быть superuser, иметь `BYPASSRLS` или быть владельцем таблиц. Владельцы обычно обходят RLS; `FORCE ROW LEVEL SECURITY` меняет owner-поведение, но не отменяет superuser/BYPASSRLS. [PostgreSQL RLS](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).

Установи tenant только внутри явно открытой транзакции с bind parameter. Ключ настройки — константа приложения, значение получено из проверенного контекста:

```python
from sqlalchemy import text

async with session.begin():
    await session.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(authorized_tenant_id)},
    )
    # Все запросы этого use case выполняются здесь, в той же транзакции.
```

`set_config(..., true)` действует до конца текущей транзакции. Session-level `SET` может пережить запрос и попасть следующему пользователю через пул; f-string SQL со значением tenant недопустим. Не вызывай `begin()` поверх неучтённого autobegin: владелец UoW задаёт транзакционную границу заранее. [PostgreSQL configuration functions](https://www.postgresql.org/docs/current/functions-admin.html#FUNCTIONS-ADMIN-SET).

Пример выражения policy для UUID tenant с отказом при отсутствующем/пустом контексте:

```sql
USING (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
)
WITH CHECK (
  tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid
)
```

Это фрагмент, не готовая миграция. Добавь policy к нужной таблице и роли, включи RLS, проверь все операции, permissive/restrictive комбинации и SQL privileges. Runtime не должен получать `TRUNCATE` или административные обходы; RLS не фильтрует каждую возможную операцию БД.

Неверное значение контекста должно приводить к отказу, а не к запросу без tenant. Custom DB setting не защищает от SQL injection или произвольного доверенного SQL: параметризованные queries и минимальные DB права остаются обязательными.

При schema/database-per-tenant подходе вместо искусственных tenant колонок проверяй маршрутизацию соединения, разрешённые schema identifiers и очистку pooled state. Не смешивай модели изоляции без явного решения.

## Токены и ключи

- Проверяй подпись и разрешённый алгоритм из серверной конфигурации, не из желания самого токена.
- Проверяй обязательные для контракта `iss`, `aud`, `exp`, `nbf`, `sub`, тип токена и необходимые scopes; отсутствие обязательного claim — отказ.
- Не смешивай правила ID token, access token, service token и публичного source token.
- `kid` выбирает ключ только из доверенного набора заданного issuer. Не загружай произвольный `jku`/URL из недоверенного JWT.
- Для JWKS задай bounded cache/refresh, rotation и неизвестный `kid`; ошибка обновления не разрешает пропустить проверку подписи.
- Валидный JWT не доказывает право на конкретный объект. Определи актуальность membership, revocation и привилегий для чувствительных действий.
- API keys храни по принятой модели безопасной проверки и ротации; сравнение секретных значений выполняй без утечек через логи/ошибки.

JWT best practices требуют явного выбора допустимых алгоритмов и разделения контекстов проверки. Следуй фактическому IdP-контракту; не создавай собственный auth-протокол ради короткого примера. [RFC 8725](https://datatracker.ietf.org/doc/html/rfc8725).

Для cookie authentication настрой SameSite/Secure/HttpOnly и CSRF-защиту в соответствии с browser flow. CORS управляет поведением браузера и не заменяет server-side authorization. Ограничивай доверие к forwarded headers перечнем реальных proxies.

## Внешние URL и загрузки

SSRF-защиту строй по фактическому разрешённому назначению: allowlist schemes/hosts/ports, проверка IPv4/IPv6 после DNS resolution, блокировка запрещённых внутренних/metadata адресов и сетевой egress policy. Учитывай redirects и DNS rebinding: проверка одного исходного URL до подключения недостаточна. Безопасность проверенного адреса должна сохраняться на фактическом connect и каждом redirect. [OWASP SSRF](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).

Не передавай service credentials на новый origin после redirect. Ограничивай connect/read время и реально прочитанные байты ответа; huge/decompression payload не должен обходить бюджет. Для business-required private targets используй отдельную проверенную policy, а не глобальное снятие ограничений.

Для uploads лимитируй **фактически принятые байты** до полной буферизации и тяжёлого парсинга. `Content-Length` годится для раннего отказа, но может отсутствовать/не доказывает реальный объём. Сверяй наличие native `max_body_size` с установленной версией; иначе используй проверенный эквивалент на ASGI/proxy уровне. [Starlette routing](https://www.starlette.io/routing/).

Ограничения полей multipart не обязательно ограничивают файлы и общий body. Задай лимиты количества parts, размера файла, temp disk, распакованного архива и времени обработки. Не делай безразмерный `await upload.read()` перед проверкой лимита.

Генерируй storage name на сервере, проверяй тип содержимого и разрешённые форматы, изолируй обработчики документов, удаляй неполные загрузки при error/cancel. Пользовательский filename не становится путём. Выдачу файла авторизуй отдельно от его загрузки. [OWASP uploads](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).

## Секреты и наблюдаемость

Используй структурированные metadata: operation, безопасный correlation ID, error code, duration и агрегируемые показатели. По умолчанию исключай Authorization/Cookie/API keys, тела запросов, prompt/completion, документы, персональные данные и raw provider errors со скрытыми payload.

Отдельно проверь tracing, exception reporting, SQL logging, CLI stderr, reverse-proxy access logs и экспорт метрик. Redaction одного logger не защищает остальные выходы. Не помещай unbounded user/run IDs в metric labels.

Подробную диагностику включай только в согласованном scope с ограниченными доступом и retention; соблюдай действующие правила размещения и передачи данных проекта. Для воспроизведения предпочитай синтетические данные и минимальный очищенный пример.

## Проверки

1. Переставь tenant header, path ID, body owner, subdomain и JWT claims: доверие возникает только после соответствующей проверки.
2. Используй actor tenant A против всех read/write/bulk/export/stream путей tenant B; проверь и отсутствие записи, и отсутствие утечки в error/cache.
3. На той же pooled connection последовательно выполни A, rollback, B и запрос без контекста: A не должен «наследоваться».
4. Запусти RLS-тесты реальной runtime role; owner/superuser fixtures не доказывают изоляцию.
5. Проверь cross-tenant FK, tenant-scoped uniqueness, joins и background jobs на реальном PostgreSQL.
6. Проверь wrong issuer/audience/algorithm, expired token, missing claims, неизвестный key и rotation; fail closed сохраняется при сбое JWKS.
7. Проверь chunked upload без Content-Length, слишком много parts, отмену загрузки, temp-disk quota и cleanup.
8. Проверь redirects к private IP, IPv6/metadata targets, DNS rebinding и отсутствие переноса credentials на другой origin.
9. Просмотри собранные logs/traces/error reports на canary secret и синтетические персональные поля; чувствительные значения отсутствуют.

## Первоисточники

- [PostgreSQL: Row Security Policies](https://www.postgresql.org/docs/current/ddl-rowsecurity.html).
- [PostgreSQL: transaction-local set_config](https://www.postgresql.org/docs/current/functions-admin.html#FUNCTIONS-ADMIN-SET).
- [IETF RFC 8725: JWT Best Current Practices](https://datatracker.ietf.org/doc/html/rfc8725).
- [OWASP: SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html).
- [OWASP: File upload](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html).
- [Starlette: body limits](https://www.starlette.io/routing/) и [multipart limits](https://www.starlette.io/requests/).
