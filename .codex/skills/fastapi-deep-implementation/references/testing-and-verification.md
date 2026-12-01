# Проверка реализации и доказательства результата

## Содержание

- [Выбрать проверку по риску](#выбрать-проверку-по-риску)
- [Поднять корректный test lifecycle](#поднять-корректный-test-lifecycle)
- [Проверить БД и конкурентность](#проверить-бд-и-конкурентность)
- [Воспроизвести отказы](#воспроизвести-отказы)
- [Проверить настоящий stream](#проверить-настоящий-stream)
- [Закрыть проверку на актуальной ревизии](#закрыть-проверку-на-актуальной-ревизии)
- [Первоисточники](#первоисточники)

## Выбрать проверку по риску

Начни с изменённого поведения и обещанных гарантий. Не дублируй реализацию тестом, который лишь повторяет те же присваивания. Для каждой существенной гарантии назови нарушающий сценарий и наблюдаемый результат.

| Риск | Основная проверка | Чего она не заменяет |
| --- | --- | --- |
| Доменный переход/расчёт | Unit test чистого доменного кода, границы и запрещённые состояния | DB isolation и интеграцию |
| Оркестрация use case | Unit с управляемыми ports, порядок commit/error/result | Реальную атомарность БД |
| SQL, constraints, RLS, locking | Integration на целевой СУБД и эквивалентной роли | Проверку публичного контракта |
| HTTP DTO/status/auth | App/contract tests и сгенерированный OpenAPI | Сетевой streaming и proxy |
| Provider/SDK compatibility | Contract fixtures + проверка реального адаптера | Поведение недоступного provider |
| Crash/retry/lease | Failure injection в изолированном стенде | Производственные гарантии без эквивалентности среды |
| Ёмкость и latency | Сопоставимый workload и реальные измерения | Обоснование бизнес-корректности |

Узкая правка требует проверок затронутого риска, а не произвольного расширения test suite. Сохрани обязательные gates проекта. Не понижай требования безопасности или целостности данных из-за отсутствия стенда: отметь недоказанную гарантию.

Для найденного дефекта по возможности сначала получи воспроизводимый failure на прежней реализации, затем pass исправления. Если red-run невозможен, явно укажи это; написанный regression test сам по себе не доказывает, что причина воспроизведена.

## Поднять корректный test lifecycle

Зафиксируй Python, FastAPI, Starlette, HTTPX, test runner, async backend и DB driver из lockfile. Используй существующие команды проекта. Не меняй версии и fixture architecture только ради копирования примера из другого репозитория.

Синхронный путь: `with TestClient(app) as client:` запускает lifespan и завершает его при выходе. Само создание `TestClient(app)` вне context manager не является доказательством startup/shutdown. [FastAPI testing events](https://fastapi.tiangolo.com/advanced/testing-events/).

Для async-кода HTTPX `ASGITransport` не запускает lifespan самостоятельно. Если проект использует `asgi-lifespan`, сочетай transport с `LifespanManager`; иначе используй существующий эквивалентный harness. Не смешивай resources разных event loops. [HTTPX transports](https://www.python-httpx.org/advanced/transports/#asgi-startup-and-shutdown).

Минимальный helper для уже созданного test-приложения; зависимости и path выбирает проект:

```python
import httpx
from asgi_lifespan import LifespanManager
from starlette.types import ASGIApp


async def probe_endpoint(app: ASGIApp, path: str) -> httpx.Response:
    async with LifespanManager(app) as manager:
        transport = httpx.ASGITransport(app=manager.app)
        async with httpx.AsyncClient(
            transport=transport, base_url="http://testserver"
        ) as client:
            return await client.get(path)
```

Функция показывает управление lifecycle, а не готовый test case: вызывающий тест проверяет status, schema, эффект и отсутствие лишних полей. Для проверки обработанного 500 при необходимости настрой `raise_app_exceptions=False` осознанно; не скрывай исключения во всех тестах.

Выбери async backend, совместимый с драйвером: asyncio-only драйвер нельзя автоматически прогонять под Trio. Fixtures для app/clients/sessions должны иметь согласованные event-loop scopes. Dependency overrides и окружение восстанавливай в teardown даже при падении теста.

## Проверить БД и конкурентность

Миграции тестового стенда должны создавать проверяемую схему. `create_all()` не подтверждает корректность цепочки Alembic, data migration, индексов и permissions. Для PostgreSQL-specific SQL, RLS, constraints и блокировок не подставляй SQLite как эквивалент.

Используй production-equivalent runtime role для RLS и отдельную роль для миграций. Зафиксируй отличия major version, extensions, isolation level, pooler и конфигурации. Чистые доменные тесты не требуют полноценной БД.

Конкурентный сценарий выполняется через отдельные connections/sessions и настоящие commits. Одна общая test transaction с savepoints удобна для изоляции обычных тестов, но может скрыть исследуемую гонку и не подходит как единственное доказательство конкурентной гарантии.

Синхронизируй участников явными Events/barriers или наблюдаемым состоянием БД:

1. Создай независимые транзакции A и B в выделенном test namespace.
2. Доведи их до конкретной точки алгоритма; зафиксируй достижение, не ожидай «достаточно долгий sleep».
3. Разреши конфликтующие записи/commits в нужном порядке; каждый wait имеет deadline.
4. Проверь все outcomes, число эффектов и итог отдельным новым соединением после завершения обоих участников.
5. Проверь cleanup даже при timeout; удали только тестовые объекты после закрытия соединений.

Не размещай barrier так, чтобы A ожидал сигнал B, который B сможет отправить только после освобождения lock A: это deadlock самого теста. Для ожидания lock допускается bounded polling реального состояния; длительность sleep не должна задавать доказательство порядка.

Покрой одинаковый idempotency key с одинаковым и разным payload, двух tenant, rollback первого победителя, lost response после commit и replay сохранённого результата. Отдельно проверь уникальность и cross-tenant FK реальными SQL-операциями.

## Воспроизвести отказы

Выбирай crash windows из [distributed jobs](distributed-jobs.md), ownership/lifecycle из [async and capacity](async-and-capacity.md), auth cases из [security and tenancy](security-and-tenancy.md). Не требуй всех сценариев для изменения, которое их не затрагивает.

Для критической границы создай детерминированную injection point: после durable commit, до publish, после provider effect, до ack, после lease expiry или между append и delivery. Фиксируй, какой процесс остановлен и какие данные пережили его остановку.

Падение coroutine через exception и kill worker — разные проверки. `finally` может сработать в первом случае и не сработать во втором. Для проверки crash recovery используй изолированный subprocess/container и настоящий повторный запуск; не направляй injection в рабочую среду.

Mocks подходят для выбора ветки timeout/error, но не доказывают broker redelivery или provider idempotency. Симулятор провайдера должен воспроизводить «эффект применён, ответ потерян»; обычный mock, который всегда бросает до эффекта, не покрывает этот риск.

Проверяй не только отсутствие exception: итоговое состояние, число внешних попыток/логических эффектов, outbox/inbox, текущий fence, reclaim и отсутствие потерянного задания. Сверяй наблюдения независимым read path.

## Проверить настоящий stream

In-process ASGI client может буферизовать ответ; pass такого теста не доказывает incremental delivery, backpressure или disconnect. Подними реальный ASGI server на выделенном локальном порту и используй сетевой streaming client. Startup ожидай по факту readiness, не фиксированной задержкой.

1. В fixture удерживай producer после первого события до явного разрешения теста.
2. Убедись, что клиент получил первый frame до разрешения второго: это проверяет incremental delivery без выдуманного p95.
3. Закрой клиент в этой точке и проверь освобождение ресурсов и нужный исход run/subscription.
4. Проверь slow consumer и ограничение буфера; измерь память/очередь, если утверждается их bounded поведение.
5. Для replay подключись заново через другой worker; проверь duplicate/gap/terminal и чужой cursor.
6. Если менялся proxy, повтори через соответствующую proxy-конфигурацию; тест напрямую к серверу покрывает другой путь.

Не делай benchmark утверждения из этого функционального теста. Для latency/throughput сохрани workload, duration, warmup, concurrency, dataset, ресурсы, ошибки и исходные измерения; отсутствие замера обозначь явно.

## Закрыть проверку на актуальной ревизии

| Статус | Значение |
| --- | --- |
| `PASS` | Команда/сценарий выполнен, проверяемый результат подтверждён в указанной среде |
| `FAIL` | Проверка выполнена и наблюдён неправильный результат; сохранить ошибку |
| `NOT_RUN` | Проверку не запускали; тестовый файл и намерение не равны выполнению |
| `BLOCKED` | Запуск невозможен из-за конкретной зависимости/доступа; указать что нужно |
| `N/A` | Проверка неприменима к scope с коротким обоснованием |

Для каждого результата сохрани commit/tree revision, команду, среду, exit code/outcome и ссылку на очищенный лог/CI job. После содержательной правки переоткрой затронутые проверки; предыдущий PASS остаётся историей.

CI должен относиться к последнему PR HEAD либо точно указанному merge candidate, содержащему этот HEAD. Queued/running/skipped job не считается PASS. Отдельно укажи неуспешный required check; не заменяй его локальным тестом без объяснения области проверки.

При GitHub-only доступе анализируй source/tests/CI, но не утверждай локальное выполнение. Дай команды и критерии для незапущенного; продолжай независимую работу. По завершении перечисли доказанные изменения, открытые риски и ровно те checks, которые реально наблюдались.

## Первоисточники

- [FastAPI: lifespan в тестах](https://fastapi.tiangolo.com/advanced/testing-events/).
- [FastAPI: async tests](https://fastapi.tiangolo.com/advanced/async-tests/).
- [HTTPX: ASGITransport и lifespan](https://www.python-httpx.org/advanced/transports/).
- [pytest: fixture teardown и безопасная структура fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html).
- [PostgreSQL: transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html).
- [ASGI: HTTP/WebSocket disconnect contract](https://asgi.readthedocs.io/en/latest/specs/www.html).
