# FastAPI: контракты, зависимости и жизненный цикл

Использовать при реализации HTTP-слоя, схем, DI, lifecycle и обработчиков ошибок.
Для Gigma API применять действующий `ddd-api-standard`; этот справочник уточняет реализацию.
Примеры показывают технические границы и не задают продуктовые правила или лимиты.

## Содержание

- [1. Установить фактическую версию и контракт](#1-установить-фактическую-версию-и-контракт)
- [2. Разделить вход, выход и доменные сообщения](#2-разделить-вход-выход-и-доменные-сообщения)
- [3. Собрать обработчик и зависимости](#3-собрать-обработчик-и-зависимости)
- [4. Выбрать sync или async по цепочке вызовов](#4-выбрать-sync-или-async-по-цепочке-вызовов)
- [5. Назначить владельцев ресурсов](#5-назначить-владельцев-ресурсов)
- [6. Завершить HTTP-контракт](#6-завершить-http-контракт)
- [7. Проверить границы и отказы](#7-проверить-границы-и-отказы)
- [Источники](#источники)

## 1. Установить фактическую версию и контракт

1. Прочитать manifest и lockfile: Python, FastAPI, Starlette, Pydantic, AnyIO, HTTP-клиент, драйвер БД.
2. При доступном runtime сверить установленные версии; отличия от lockfile записать как отдельный дефект среды.
3. Найти app factory, router registration, middleware, exception handlers, dependencies, lifespan и настройки сервера.
4. Проследить хотя бы один изменяемый маршрут до use case, persistence и реального потребителя.
5. Проверить активную схему OpenAPI и contract tests; документация показывает намерение, runtime — поведение.
6. Для нового API из upstream сначала проверить наличие и семантику в закреплённой версии проекта.

Особенно проверить версионность `Depends(scope=...)`, cleanup зависимостей с `yield`, streaming/SSE API,
ограничений body/concurrency и встроенной телеметрии. Наличие примера в `master` не доказывает поддержку.
Не обновлять весь стек ради удобного примера; выбирать совместимый способ или отдельно обосновывать upgrade.
Для Pydantic V1 не подменять поведение V2 синтаксисом без полноценной миграции.

Зафиксировать минимальный контракт до реализации:

| Граница | Что определить |
| --- | --- |
| Вход | path/query/body, обязательность, неизвестные поля, допустимые размеры, нормализация |
| Доступ | identity, доверенный tenant, действие, object/property policy |
| Выход | response DTO, status, headers, pagination, секреты и исключённые поля |
| Ошибки | валидация, отсутствие объекта, отказ в доступе, конфликт, недоступная зависимость |
| Побочный эффект | момент commit, idempotency, событие, фоновой или синхронный результат |
| Совместимость | действующие клиенты, OpenAPI diff, период миграции при breaking change |

## 2. Разделить вход, выход и доменные сообщения

Создать отдельные Pydantic DTO для create/update/read, когда различаются доступные поля.
Не выводить публичную схему напрямую из ORM и не принимать поля владельца, роли или tenant без policy.
Pydantic проверяет транспортные типы и форму. Правило, зависящее от сохранённого состояния,
выполнять в use case/domain с транзакционной защитой, а не в `field_validator`.

Минимальный пример Pydantic V2; отказ от неизвестных полей здесь — явная политика примера:

```python
from uuid import UUID
from pydantic import BaseModel, ConfigDict

class ThingCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str

class ThingView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
```

`model_config` — атрибут модели, `ConfigDict` — тип конфигурации; не импортировать и не вызывать `model_config`.
Для частичного обновления различать «поле не прислали», `null` и новое значение;
использовать `model_fields_set`/`model_dump(exclude_unset=True)` с явным контрактом nullable-полей.
Не применять глобальную нормализацию строк к паролям, подписанным payload и opaque tokens.
Не считать `SecretStr` достаточной защитой: публичный response DTO вообще не должен иметь секрета.
`from_attributes=True` не загружает ORM relationships заранее; собрать read model при живой session.
На границе application передавать собственную command/query, на выходе — application result.

## 3. Собрать обработчик и зависимости

Router должен извлечь HTTP-вход, получить проверенный principal, вызвать use case и отобразить результат.
Dependency injection оформлять через `Annotated[T, Depends(factory)]` в поддерживаемых версиях.
Factories и composition root связывают application ports с адаптерами; domain не импортирует FastAPI.
Не вызывать dependency-функцию вручную в расчёте на автоматическое разрешение её `Depends`.
Не помещать stateful request session в глобальный singleton или `lru_cache`.

Порядок успешной mutation:

1. Проверить credential и грубое право на действие.
2. Открыть UoW; загрузить объект в разрешённой tenant-области.
3. Проверить объектное право и допустимость изменяемых полей.
4. Выполнить domain behavior, persistence и запись outbox при необходимости.
5. Явно завершить commit внутри application/UoW и обработать его отказ.
6. Вернуть application result; преобразовать в response DTO без нового скрытого I/O.

Dependency с `yield` предоставляет и освобождает ресурс; не прятать в её teardown успешный commit.
Выбор `scope` и порядок cleanup проверить по версии; этот выбор не переносит бизнес-транзакцию за response.
Для ранней ошибки важнее корректный rollback/cleanup, чем попытка продолжить уже испорченную session.
Не перехватывать `BaseException` ради успешного ответа; cancellation должна дойти до владельца задачи.
Background task получает собственные ресурсы и устойчивые идентификаторы, а не request session/ORM object.

## 4. Выбрать sync или async по цепочке вызовов

| Реальная работа | Решение |
| --- | --- |
| I/O через async driver/client | `async def` и ожидаемые операции `await` |
| Полностью синхронный маршрут со sync SDK/БД | допустим `def`, если подходят threadpool и нагрузочный бюджет |
| Изолированный blocking SDK внутри async-пути | явный ограниченный offload с проверкой thread safety |
| Чистая короткая domain-функция | обычный вызов `def`, без искусственного `async` |
| CPU-heavy Python | профиль нагрузки; process worker/очередь либо иной обоснованный исполнитель |

FastAPI выносит управляемые им sync endpoints/dependencies в threadpool.
Обычная helper-функция `def`, вызванная из `async def`, выполняется прямо в event loop.
`requests`, sync-драйвер и `time.sleep` в таком helper остаются blocking.
Threadpool имеет ёмкость; не считать offload бесконечным резервом и не разделять session между потоками.
Отмена ожидания threadpool-функции не доказывает остановку самой операции или отсутствие side effect.
Не запускать `asyncio.run()` внутри уже работающего event loop.
Проверять timeout, отмену и ограничения параллелизма всей цепочки, а не только сигнатуру router.

## 5. Назначить владельцев ресурсов

| Ресурс | Владелец и завершение |
| --- | --- |
| DB engine/pool, общий HTTP client | lifespan конкретного worker; закрыть на shutdown |
| Session/UoW | один use case/task; завершить transaction и закрыть |
| Stream и его producer | явный scope стрима; cancel/close при disconnect и shutdown |
| Durable job | worker job scope; состояние и повтор определяются хранилищем/очередью |
| Тестовый engine/client | fixture в том же event loop; cleanup даже при ошибке теста |

Создавать внешние ресурсы в `lifespan`, а не при импорте модулей.
При частичном startup закрывать уже созданные ресурсы; `AsyncExitStack` удобен для нескольких владельцев.
Сначала завершать зависимые workers/tasks, затем закрывать clients/pools; задавать конечный бюджет shutdown.
Не держать DB-транзакцию на весь SSE/WebSocket: читать/писать короткими scope и отдавать detached данные.
Размер pool считать по числу worker-процессов и реплик; app-level pool существует в каждом процессе.
Readiness должна отражать способность обслужить запрос; liveness не должна перезапускать все replicas из-за БД.
Миграции выполнять управляемым шагом выпуска, а не конкурентно из lifespan каждой реплики.

## 6. Завершить HTTP-контракт

Использовать `response_model`/типизированный выход для validation и фильтрации публичных полей.
При прямом возврате `Response`/`JSONResponse`/`StreamingResponse` обеспечить сериализацию и фильтрацию явно:
обычный `response_model` не превращает такой путь в автоматически проверенный payload.
Response validation failure — дефект сервера; не представлять его как ошибку входа клиента.
Отображать ожидаемые domain/application exceptions централизованно, без SQL, traceback и секретов в `detail`.
Для Gigma соблюдать Problem Details из `ddd-api-standard`; не вводить второй несовместимый error envelope.

- `201` означает созданный ресурс; `202` — принятая работа с определённым состоянием и способом наблюдения.
- `204` возвращать без body; `null` не является отсутствующим body.
- `401`/challenge, `403`, скрывающий существование `404` выбирать по принятой security policy.
- Для optimistic precondition различать обязательный отсутствующий `If-Match` и несовпавшую версию.
- Для pagination использовать стабильный порядок с tie-breaker, ограничение размера и корректный последний page.
- Для quota/rate limit различать временный отказ и постоянное ограничение плана; не обещать, что ожидание поможет всегда.
- Для streaming определить content type, framing, terminal event, ошибки после headers и reconnect/replay.

Сверить generated OpenAPI с фактическим JSON и status/headers; снимок schema сам не проверяет runtime.

## 7. Проверить границы и отказы

Минимальный набор подбирать по изменённому поведению:

- Успех, malformed input, omitted/null, неизвестные поля и boundary значения из настоящего контракта.
- Отсутствующий/чужой объект, чужой tenant и запрещённое поле; valid token не снимает эти проверки.
- Response filtering: внутренний ORM-секрет не попадает в JSON ни по обычному, ни по raw Response пути.
- Commit failure: успешный status не отправлен, partial write отсутствует, ошибка безопасна для клиента.
- Lifespan: startup запускается в тесте, partial startup и shutdown освобождают ресурсы.
- Async HTTP tests: `ASGITransport` сам не запускает lifespan; использовать явный lifespan manager/fixture.
- Синхронный `TestClient` использовать как context manager для lifecycle-зависимых тестов.
- Streaming/disconnect проверить отдельным transport-level тестом; обычный буферизованный client может скрыть дефект.
- После последней правки запустить релевантные tests, typing/lint и schema/consumer checks из проекта.

Без runtime-доступа записать точные непроверенные сценарии и команды; не объявлять их пройденными.

## Источники

- FastAPI: [dependencies with yield](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/), [async/sync](https://fastapi.tiangolo.com/async/), [lifespan](https://fastapi.tiangolo.com/advanced/events/).
- FastAPI: [response models](https://fastapi.tiangolo.com/tutorial/response-model/), [direct responses](https://fastapi.tiangolo.com/advanced/response-directly/), [async tests](https://fastapi.tiangolo.com/advanced/async-tests/).
- Pydantic: [configuration](https://docs.pydantic.dev/latest/api/config/), [models](https://docs.pydantic.dev/latest/concepts/models/).
- SQLAlchemy: [async resource/session ownership](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html).
- Локальный нормативный слой: активный `backend-workflow:ddd-api-standard`; текущую версию читать из его `references/standard.md`.
