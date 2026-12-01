# Домен, use cases и границы зависимостей

Использовать для реализации бизнес-сценариев, модульных границ и транзакционных application handlers.
Для Gigma API обязательный смысл DDD и gates брать из активного `ddd-api-standard`.
Не переносить в продукт выдуманные бизнес-правила из учебного примера или имени таблицы.

## Содержание

- [1. Восстановить сценарий](#1-восстановить-сценарий)
- [2. Выбрать достаточную архитектуру](#2-выбрать-достаточную-архитектуру)
- [3. Развести модели и зависимости](#3-развести-модели-и-зависимости)
- [4. Спроектировать ports и UoW](#4-спроектировать-ports-и-uow)
- [5. Реализовать вертикальный сценарий](#5-реализовать-вертикальный-сценарий)
- [6. Сохранить границы при интеграции](#6-сохранить-границы-при-интеграции)
- [7. Проверить смысл и поведение](#7-проверить-смысл-и-поведение)
- [Источники](#источники)

## 1. Восстановить сценарий

Начинать с пользователя, его действия и наблюдаемого результата, затем читать нынешнюю реализацию.
Проследить caller → transport → handler → storage/integration → response/event.
Различать подтверждённое намерение и существующее поведение: тест может закреплять старый дефект.
Не переименовывать предметные понятия лишь ради единообразия папок.

Для каждого изменяемого сценария заполнить короткую запись:

| Поле | Содержание |
| --- | --- |
| Actor | кто действует и какой tenant/область доступа подтверждены |
| Command/query | действие или информация, которую действительно просит consumer |
| Preconditions | проверяемые условия и их источник |
| Transition | допустимое исходное состояние, действие, итоговое состояние |
| Invariants | что нельзя нарушить; уровень защиты domain/DB/authorization |
| Transaction | какие изменения должны стать видимыми атомарно |
| Failure | конфликт, отсутствие, повтор, cancellation, неизвестный внешний результат |
| Result | application result, HTTP-представление, событие и consumer |

Для отсутствующего правила записать unknown и его влияние; не объявлять догадку product decision.
Неостанавливающую неопределённость изолировать и продолжать независимую реализацию.
Решение, меняющее деньги, права, совместимость или потерю данных, доводить до владельца с конкретной развилкой.

## 2. Выбрать достаточную архитектуру

| Контекст | Достаточная модель |
| --- | --- |
| Простой CRUD без сложных переходов | тонкий application service, DTO, persistence и обязательные access/transaction checks |
| Состояния, лимиты, деньги, пересекающиеся правила | domain behavior, entities/value objects, обоснованные aggregate boundaries |
| Независимые модели и язык разных частей системы | bounded contexts и явные contracts/translation |
| Различия только в read shape/SQL | отдельный query/read model без обязательного CQRS-фреймворка |
| Независимый deployment нужен по измеримой причине | оценить service extraction и цену распределённой согласованности |

Для нового domain-rich сервиса предпочитать модульный монолит, если нет подтверждённой причины выделять сервис.
Bounded context обозначает границу модели и языка; он не требует своего процесса, брокера или базы.
Aggregate — граница согласованности, выбранная по инварианту; не делать aggregate из каждой таблицы.
Не собирать огромный aggregate, загружающий весь tenant ради изменения одной строки.
Если инвариант пересекает aggregates, назвать источник истины и допустимость eventual consistency.
При требовании атомарности выбрать реальную DB/transaction protection, а не компенсировать всё событием постфактум.

## 3. Развести модели и зависимости

| Модуль | Что хранит | Разрешённые зависимости |
| --- | --- | --- |
| `domain` | entities, value objects, правила, domain errors/events | Python и обоснованные domain libraries |
| `application` | commands/results, handlers, orchestration, UoW и integration ports | domain и собственные абстракции |
| `infrastructure` | ORM mappings, repositories, UoW adapters, HTTP/queue adapters | application/domain ports, технические библиотеки |
| `presentation` | FastAPI routers, Pydantic DTO, error mapping, transport auth extraction | application, транспортные типы |
| `bootstrap` | app factory, wiring, settings, resource ownership | нужные адаптеры и остальные слои |

Направление импортов обращено внутрь: infrastructure реализует ports, application не импортирует infrastructure.
Runtime-вызов handler → repository adapter не меняет направления зависимости исходного кода.
Domain не импортирует FastAPI, SQLAlchemy, Pydantic и Alembic; application не получает ORM session или API DTO.
Настройки/clock/ID generator передавать явно, когда они влияют на воспроизводимость и бизнес-решение.
Не делать асинхронными чистые проверки и методы domain только потому, что transport асинхронный.
Событие — факт состоявшегося перехода; команда — просьба выполнить действие, которое может быть отвергнуто.
HTTP-ошибки принадлежат presentation, драйверные исключения — infrastructure.

Одинаковые поля в API DTO и domain object не делают эти объекты одной моделью.
ORM mapping может сохранять domain representation подходом проекта, но не должен менять его публичный контракт.
Снаружи application возвращать собственный immutable result или read model, пригодный без открытой session.

## 4. Спроектировать ports и UoW

Repository port описывает потребность use case/aggregate: получить, сохранить, проверить нужный факт.
Не добавлять универсальный CRUD API с десятками методов, пока сценарии их не требуют.
Для сложных reads допустим query port с проекцией; не восстанавливать aggregate для отчёта без поведения.
В tenant-системе scope должен быть обязательным параметром либо проверенным контекстом адаптера;
не оставлять неявный fallback «без tenant означает все записи».

UoW владеет одной транзакцией и согласованным набором repositories.
У application handler есть явная операция commit, у repositories её нет.
Выход из UoW закрывает ресурсы и откатывает незавершённую транзакцию, включая исключение и cancellation.
Не полагаться на garbage collection и не делать commit автоматически после `yield` FastAPI dependency.
Flush нужен для получения ID/раннего constraint check, но сам по себе не подтверждает сохранённый результат.
После commit возвращать detached результат; не провоцировать lazy load при сериализации.

Спроектировать семантику UoW заранее:

- Что делает повторный `commit`, завершение без commit и ошибка commit.
- Когда domain events превращаются в outbox records; какой код владеет их записью.
- Как adapter переводит известный constraint conflict в нейтральное application exception.
- Как создаётся новая transaction для повторной попытки и кто ограничивает retry.
- Кто проверяет object policy до mutation и чем дополнительно защищён tenant scope хранения.

## 5. Реализовать вертикальный сценарий

Сначала собрать минимальный полностью работающий путь: DTO → handler → port → adapter → результат.
Подключить его к существующим router, migration/test fixtures и composition root.
Не считать готовыми отдельно созданные классы, которые production entrypoint не вызывает.

Схематический handler; типы ports и exceptions определяются проектом, не FastAPI/SQLAlchemy:

```python
async def execute(command, actor, uow_factory, policy):
    policy.allow_action(actor, "rename")
    async with uow_factory() as uow:
        thing = await uow.things.get(actor.tenant_id, command.thing_id)
        if thing is None:
            raise ThingNotFound(command.thing_id)
        policy.allow_rename(actor, thing)
        thing.rename(command.name)
        await uow.things.save(thing)
        result = RenameResult(thing.id, thing.name)
        await uow.commit()
    return result
```

`rename` здесь — иллюстрация границы; реальные правила имени, доступа и concurrency взять из проекта.
UoW adapter должен обеспечить concurrency strategy сценария; последовательный код сам не предотвращает гонку.
Если результат содержит DB-generated value, получить его до сборки result в живой transaction.
Не выполнять HTTP, публикацию брокеру или длительный streaming внутри открытого UoW.
Если внешний side effect необходим, отделить durable intent и внешнее выполнение состояниями/outbox.
Для simple CRUD сохранить этот порядок без искусственного domain service и множества абстрактных фабрик.

При добавлении изменения состояния явно проверить: повтор команды, запрещённый переход, stale version,
конкурентное действие другого пользователя и retry после неизвестного клиенту результата commit.
Запретить массовое присваивание всех полей DTO в entity: разрешённые поля определяет сценарий.
Для PATCH не позволять обходить специализированное действие вроде подтверждения или выдачи доступа.

## 6. Сохранить границы при интеграции

В context map указать владельца данных и направление влияния; одна таблица не получает двух независимых writers.
Из соседнего контекста получать contract/read model, а не импортировать его ORM model и напрямую менять таблицу.
Anti-corruption layer переводит чужие статусы, идентификаторы и ошибки в собственный смысл.
Не считать терминологию upstream своей: одинаковое слово может иметь разные инварианты.
Сетевые ports должны выражать timeout/failure/unknown outcome, а не только happy-path return type.
При eventual consistency описать задержку и состояние ожидания, доступное клиенту.
Saga/compensation вводить только для подтверждённой распределённой операции; компенсация может сама завершиться ошибкой.
Не обещать общую атомарность двух БД, REST-вызова и broker через один Python context manager.

В multi-tenant продукте подтверждённый principal/tenant передавать до repository, cache и outbox.
Смена архитектурного слоя не должна добавлять незащищённый export, admin alias или worker без scope.
Для generic/shared библиотек отделять техническую общность от общих бизнес-правил.
Не перемещать целиком два bounded contexts в `common`, чтобы убрать циклический import.

## 7. Проверить смысл и поведение

| Проверка | Какое доказательство получить |
| --- | --- |
| Domain invariant | тест разрешённого и нарушающего случая без API/БД для чистого правила |
| State transition | повтор, запрещённое состояние и границы значений |
| Use case | production handler использует ports, проверяет policy, завершает commit до успеха |
| UoW | rollback на ошибке, commit failure, отсутствие partial write |
| Adapter contract | одинаковая семантика fake и реального adapter на существенных сценариях |
| Tenant/access | чужой tenant, object и запрещённое поле, включая list/search/export/worker |
| Concurrency | отдельные DB connections/transactions; DB-backed invariant проверен на целевой СУБД |
| Dependency direction | импорты не создают domain → framework или application → infrastructure |
| End-to-end wiring | настоящий router/consumer вызывает новый handler и отдаёт ожидаемый контракт |

Fake repository полезен для проверки orchestration, но не доказывает транзакции, isolation и locking.
Не писать assertions только о вызове mock; проверить результат, сохранённое состояние и отсутствие запрещённого эффекта.
Не менять production-модель ради удобства единственного теста и не закреплять случайную структуру папок.
Рассмотреть реальные consumer code и backward compatibility после изменения result/error/event.
Если полнота domain-правила неизвестна, назвать источник и владельца решения; не повышать статус по красивой модели.

## Источники

- [Eric Evans, DDD Reference](https://www.domainlanguage.com/wp-content/uploads/2016/05/DDD_Reference_2015-03.pdf): термины и границы модели.
- Microsoft: [domain analysis](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/domain-analysis), [tactical DDD](https://learn.microsoft.com/en-us/azure/architecture/microservices/model/tactical-domain-driven-design).
- [Cosmic Python: Unit of Work](https://www.cosmicpython.com/book/chapter_06_uow.html): прикладной паттерн, не обязательный framework.
- SQLAlchemy: [transaction/session lifecycle](https://docs.sqlalchemy.org/en/20/orm/session_transaction.html).
- Локальный нормативный слой: активный `backend-workflow:ddd-api-standard`; сверять его актуальную политику, не копировать сюда версию.
