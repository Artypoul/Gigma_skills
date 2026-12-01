# Данные, SQLAlchemy, конкурентность и миграции

Использовать для persistence adapters, запросов, constraints, UoW, schema changes и backfill.
Контракт API/domain брать из проекта и активного `ddd-api-standard`; здесь — порядок реализации.
Любая гарантия БД относится к проверенной версии, драйверу, isolation level и реальной конфигурации.

## Содержание

- [1. Восстановить данные и владельцев](#1-восстановить-данные-и-владельцев)
- [2. Настроить session и transaction ownership](#2-настроить-session-и-transaction-ownership)
- [3. Защитить конкурентную запись](#3-защитить-конкурентную-запись)
- [4. Обработать ошибку и повтор](#4-обработать-ошибку-и-повтор)
- [5. Сформировать ограниченный read path](#5-сформировать-ограниченный-read-path)
- [6. Спроектировать миграцию и backfill](#6-спроектировать-миграцию-и-backfill)
- [7. Проверить на целевой базе](#7-проверить-на-целевой-базе)
- [Источники](#источники)

## 1. Восстановить данные и владельцев

1. Прочитать ORM mappings, query/repository adapters, миграции и все writers затронутых таблиц.
2. Сверить версию SQLAlchemy/driver/PostgreSQL с lockfile и доступным runtime.
3. Определить transaction boundaries, auto-begin, isolation, server defaults, triggers и cascade behavior.
4. Найти pool settings, число процессов/реплик, долгие transactions и connection leaks.
5. Проверить tenant isolation в single reads, lists, joins, workers, cache keys и административных путях.
6. Для schema change составить данные до/после и доказательство сохранения значения каждого поля.

Не считать migration-файл доказательством уже развёрнутой схемы.
Без доступа к нужной базе отмечать фактическое состояние как `unverified`; тестовая база доказывает стенд.
Согласованность между сервисами оценивать по владельцу данных и устойчивому контракту, а не общей ORM-схеме.

## 2. Настроить session и transaction ownership

Engine/pool и session factory принадлежат lifespan worker, session — отдельному use case/task.
`AsyncSession` является stateful transaction object и не разделяется между параллельными tasks.
Каждый независимый child task получает свою session; это также означает отдельную transaction, не общий атомарный блок.
Одна sync `Session` принадлежит одному потоку. Не передавать session в threadpool или background worker.
Application/UoW владеет commit, adapter repository может `add`/execute/flush, но не завершает transaction сам.

Фрагмент infrastructure UoW: `factory` — настроенный `async_sessionmaker`, `operation` — внутренняя работа адаптера.
`operation` должна вернуть detached result из загруженных значений, не требующий I/O после закрытия session.

```python
async def run_in_transaction(factory, operation):
    async with factory() as session:
        async with session.begin():
            result = await operation(session)
        # transaction context уже успешно завершил commit
        return result
```

Контекст transaction здесь расположен внутри явной application/UoW-операции, до успешного HTTP-ответа.
Не переносить этот блок в teardown FastAPI dependency с `yield`.
Не открывать `session.begin()` поверх случайной auto-begin transaction от предыдущей auth/query операции:
выбрать один владеющий scope, отдельно проверить порядок чтений и dependencies.
На исключении context manager откатывает transaction; при ручном управлении вызвать `rollback()` до повторного использования.
После failed flush/commit не продолжать запросы в той же неоткаченной session.

Для async ORM исключить implicit I/O: eager-load нужные связи, выбирать columns/read model,
явно получать нужные generated значения в живом scope, не сериализовать detached lazy relationships.
`expire_on_commit=False` помогает доступу к уже загруженным полям, но не загружает отсутствующие связи.
Не передавать ORM objects в durable jobs; передавать ID и открывать новый scope в worker.
Не держать transaction во время внешнего HTTP, backoff, человеческого ожидания или выдачи stream.

## 3. Защитить конкурентную запись

Для каждого существенного инварианта определить механизм, который переживает два одновременных запроса.
Предварительное `SELECT` повышает удобство ошибки, но не заменяет constraint или атомарную запись.

| Требование | Возможный механизм | Что проверить |
| --- | --- | --- |
| Уникальность бизнес-ключа | именованный UNIQUE/partial unique index | duplicate race, scope tenant, nullable semantics |
| Допустимое значение строки | NOT NULL/CHECK/FK | legacy rows, defaults, deletes и ссылочная целостность |
| Нет потерянного обновления | version predicate/optimistic version либо row lock | два writers, conflict behavior, stale version |
| Изменение счётчика с пределом | атомарный conditional UPDATE | affected rows, граничное значение, параллельные writers |
| Межстрочный инвариант | Serializable/согласованный locking protocol | write skew, полный transaction retry, deadlock |
| Tenant isolation | обязательный repository scope, RLS или физическое разделение | все query paths, pool state, обход policy |

`CHECK` не обеспечивает произвольный межстрочный инвариант.
`SELECT FOR UPDATE` защищает выбранные строки; блокировка отсутствующей строки не резервирует будущую вставку.
При optimistic update включать в predicate ID, tenant/scope и ожидаемую version; увеличивать version атомарно.
Проверять `RETURNING`/affected rows, а не считать отсутствие SQL exception успешным обновлением.
Объяснить client conflict policy: не каждый DB-конфликт является HTTP precondition failure.
`If-Match` связывать с реальной version; различать отсутствующее precondition, stale version и domain conflict.

При row locks задавать одинаковый порядок захвата и конечный lock/statement timeout.
При RLS проверить роль подключения, возможный bypass, политики чтения/записи и transaction-local tenant state.
Использовать доверенный tenant из auth context; не переносить client-supplied tenant напрямую в DB session settings.
При schema/database per tenant проверять routing соединения и сброс state при возврате в pool.
Не требовать дополнительную tenant-колонку при обоснованном физическом разделении.

## 4. Обработать ошибку и повтор

1. Дать UoW/context manager выполнить rollback или явно откатить transaction.
2. Извлечь структурированный SQLSTATE и constraint identity способом конкретного драйвера.
3. Перевести только известный ожидаемый constraint в application/domain conflict.
4. Не маскировать неизвестный `IntegrityError` под «объект уже существует»; сохранить безопасную диагностику.
5. Решить, разрешён ли retry этого сценария и нет ли уже совершённого внешнего эффекта.
6. При повторе открыть новую transaction, заново прочитать данные и повторить всю decision logic.

Не искать конфликт по произвольной подстроке SQL/error message, если драйвер предоставляет структурированные поля.
Не возвращать текст driver exception клиенту: он может содержать значения, таблицы и connection metadata.
Для PostgreSQL `40001` предусмотреть bounded transaction retry; `40P01` повторять по явной deadlock policy.
`23505`/`23P01` повторять только при доказанной transient-race семантике; постоянный duplicate не лечится retry.
Повтор ограничить дедлайном/числом попыток и jitter; после исчерпания возвращать определённую ошибку.
Не задерживаться с backoff внутри открытой transaction и не повторять лишь упавший SQL statement.
Savepoint использовать как явную локальную стратегию, с пониманием `begin_nested()` и flush behavior.

Timeout/disconnect во время commit может оставить исход неизвестным клиенту.
Для повторяемой mutation связать idempotency key, fingerprint, local effect и сохранённый результат атомарно.
Для внешнего side effect общей DB-транзакции нет: сохранять durable intent/unknown state и выполнять reconciliation.
Не считать «клиент получил timeout» доказательством rollback.

## 5. Сформировать ограниченный read path

Выбирать только необходимые поля и использовать batch/eager loading вместо N+1.
Pagination ограничивать по размеру и стабильному составному порядку; проверять empty/last page и одинаковые sort keys.
Не вычислять expensive total count без потребности клиента и подходящего бюджета запроса.
Для больших выборок использовать поток/пакеты с контролем connection lifetime и backpressure.
Не держать server-side cursor/transaction пока медленный HTTP-клиент бесконечно принимает данные.
SQL строить параметризованно; динамические имена сортировки/колонок выбирать из разрешённой карты.

Индексы выводить из реальных predicates, joins, ordering и распределения данных.
Сначала получить воспроизводимый запрос и объём данных, затем сравнить план и измерение до/после.
`EXPLAIN ANALYZE` исполняет запрос: использовать разрешённый стенд, особенно для mutation и дорогих запросов.
Учитывать цену write amplification, размеров индексов, vacuum и maintenance, а не только единичный SELECT.
Cache key включает нужный tenant/permission scope и версию representation; invalidation согласована с commit.
Redis lock без доказанной fencing/lease semantics не заменяет DB-инвариант.
Количество соединений считать по worker/replica count плюс migration/worker/admin reserve.
При насыщении pool ограничивать ожидание и входящую работу, а не увеличивать pool без бюджета БД.

## 6. Спроектировать миграцию и backfill

Autogenerate — кандидат SQL/DDL; прочитать diff вручную, проверить rename/type/default и удаление данных.
Перед выпуском пройти человеческое ревью миграции и rehearsal, предусмотренные Gigma API стандартом;
самопроверка агента не заменяет эти требования и не объявляет production readiness.
Планировать изменения в порядке expand → backfill/migrate → contract, когда старый и новый код сосуществуют.
Не запускать migration независимо из startup каждой реплики; использовать управляемый release job/операторский шаг.
Владелец выпуска определяет целевую среду и разрешённое окно, наличие migration-файла не даёт разрешения на production.

| Фаза | Реализация | Условие перехода |
| --- | --- | --- |
| Expand | совместимые новые поля/таблицы/indexes; old code продолжает работать | DDL, locks и совместимость проверены |
| Dual compatibility | новый reader/writer понимает переходное состояние | правила concurrent writes и fallback заданы |
| Backfill | ограниченные idempotent batches с checkpoint | пропуски/дубликаты/ошибки измеряются и устраняются |
| Switch | перевести чтение/запись по управляемой схеме | сравнение старого/нового смысла данных, recovery готов |
| Contract | убрать старые поля/paths после окна совместимости | старые readers/writers отключены, данные сохранены |

Для backfill определить стабильный ключ обхода, batch budget, resume checkpoint, rate limit и метрики прогресса.
Не использовать OFFSET как единственную гарантию полного обхода изменяемой таблицы.
Защитить гонку live writer/backfill: conditional write/version/fence либо явное окно остановки записи.
Не затирать более новые значения старыми данными; повтор batch должен сохранять итоговую корректность.
Проверять бизнес-эквивалентность: count, nulls, ключевые суммы/состояния, duplicates и orphan references.
Число строк само по себе не доказывает сохранность значений и отношений.

Перед rename/`SET SCHEMA` перечислить FK, indexes, views, triggers/functions, policies, grants,
defaults/sequences, ORM mappings и raw SQL со schema-qualified именами.
Для `CREATE INDEX CONCURRENTLY` учесть PostgreSQL transaction restriction, invalid index после отказа,
повторный запуск и Alembic autocommit boundary; не вставлять команду в обычную общую transaction.
Длительное добавление constraint/NOT NULL/переписывание таблицы оценить на реалистичных объёмах и locks.
При необходимости использовать staged validation, проверив поддержку конкретной операции версией PostgreSQL.
Для исправления нескольких migration heads понять branch history; не переписывать уже применённую revision молча.

Rollback описывать по данным после новых записей, а не только по пустой схеме.
Если downgrade теряет данные, назвать его разрушительным и подготовить forward fix/recovery procedure.
Backup полезен только с определёнными RPO/RTO и проверенным восстановлением в разрешённой среде.

## 7. Проверить на целевой базе

- Upgrade пустой и существующей схемы с legacy rows, nulls, duplicates и граничными значениями.
- Чтение/запись старым и новым кодом во время rolling update, затем новые записи после миграции.
- Повтор upgrade, повтор/возобновление backfill, partial failure и recovery.
- Constraints, rollback, named conflict mapping и неизвестная DB-ошибка.
- Конкурентный duplicate/stale update с независимыми connections и управляемой точкой пересечения.
- Retry всей transaction при serialization/deadlock с конечным бюджетом.
- Tenant policy на read/write, joins, background jobs и повторном использовании pooled connection.
- Отказ commit: success не выдан, partial effect отсутствует либо явно показан unknown outcome.
- Query budget, N+1, locks, pool saturation и cleanup после timeout/cancellation.
- Downgrade после новых записей либо честно проверенный forward-fix путь.

SQLite и mocks не подтверждают PostgreSQL RLS, locking, isolation и migration behavior.
Пропущенные integration tests не считать успешными. Записать версию БД, условия стенда и фактический результат.
После последней правки повторять проверки затронутых гарантий; не расширять тестирование без конкретного риска.

## Источники

- SQLAlchemy: [async sessions](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html), [session basics](https://docs.sqlalchemy.org/en/20/orm/session_basics.html), [transaction management](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html).
- PostgreSQL: [constraints](https://www.postgresql.org/docs/18/ddl-constraints.html), [isolation](https://www.postgresql.org/docs/18/transaction-iso.html), [serialization retries](https://www.postgresql.org/docs/18/mvcc-serialization-failure-handling.html), [CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html).
- Alembic: [autogenerate](https://alembic.sqlalchemy.org/en/latest/autogenerate.html), [migration cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html).
- PostgreSQL ссылки фиксируют одну версию документации; для проекта открыть соответствующую фактической версии.
- Локальная политика API/UoW/migrations: активный `backend-workflow:ddd-api-standard`.
