# Асинхронность и управление ёмкостью

## Содержание

- [Выбор исполнения](#выбор-исполнения)
- [Порядок реализации](#порядок-реализации)
- [Ограниченный пул задач](#ограниченный-пул-задач)
- [Отмена и время](#отмена-и-время)
- [Бюджет ресурсов](#бюджет-ресурсов)
- [Проверки](#проверки)
- [Первоисточники](#первоисточники)

## Выбор исполнения

Сначала выпиши фактическую цепочку вызовов и версии Python, ASGI-сервера, драйверов и библиотек. `async def` не превращает синхронный клиент в неблокирующий.

| Нагрузка | Исходный выбор | Что подтвердить |
| --- | --- | --- |
| Сетевой I/O с async-драйвером | `await` внутри async-цепочки | Cancellation, connection/read/write/pool timeouts |
| Блокирующий SDK или файловый I/O | Существующий sync endpoint либо ограниченный thread pool | Потокобезопасность, лимит очереди, остановка операции |
| Тяжёлая Python CPU-работа | Отдельный процесс/worker с бюджетом | Стоимость сериализации, память, поддерживаемая модель запуска |
| CPU-расширение, освобождающее GIL | Измерить thread/process варианты | Реальная параллельность конкретной сборки |
| Маленькая локальная операция | Обычная функция | Отсутствие заметной блокировки event loop |

`asyncio.to_thread()` в обычной GIL-сборке прежде всего помогает блокирующему I/O; перенос CPU-работы в поток сам по себе не доказывает масштабирование. Не переписывай работающий sync-код только ради единообразия. [Python: threads](https://docs.python.org/3.12/library/asyncio-task.html#running-in-threads).

## Порядок реализации

1. Определи владельца операции: запрос, подписка, durable job или lifespan приложения.
2. Зафиксируй пределы одновременно исполняемых операций, ожидающих элементов, размера элемента и суммарного времени.
3. Определи перегрузку: bounded ожидание, отказ, перенос в durable queue или деградация по контракту.
4. Создавай фиксированное число обработчиков; принимай вход постепенно.
5. Создавай HTTP clients, pools и supervisors в lifespan; закрывай после завершения их пользователей.
6. Передавай каждому конкурентному DB use case свою session/UoW; не дели `AsyncSession` между tasks.
7. Передай ограничение времени нижним уровням; retry должен помещаться в оставшийся бюджет.
8. Добавь измерение активных операций, queue age, pool wait, event-loop lag, timeouts и отмен.

`Semaphore` ограничивает участок исполнения, но миллион заранее созданных tasks всё равно занимает память. `gather()` над неограниченным входом и список всех результатов не становятся bounded из-за semaphore внутри worker.

Очередь с `maxsize` ограничивает число элементов, а не их байты. Для больших документов передавай ссылки на сохранённые объекты либо отдельно контролируй размер. Ограничение количества и размера должно сохраняться на каждом переходе producer → queue → worker → output.

## Ограниченный пул задач

Ниже локальная обработка конечного потока для Python 3.11+. Она не переживает рестарт и не заменяет durable jobs. Обработчик обязан сохранять/передавать результат с собственными ограничениями, а не накапливать всё в списке.

```python
import asyncio
from collections.abc import AsyncIterable, Awaitable, Callable


async def consume_bounded(
    source: AsyncIterable[str],
    handle: Callable[[str], Awaitable[None]],
    *,
    workers: int,
    pending: int,
) -> None:
    if workers < 1 or pending < 1:
        raise ValueError("workers and pending must be positive")
    queue: asyncio.Queue[str | None] = asyncio.Queue(maxsize=pending)

    async def produce() -> None:
        async for item in source:
            await queue.put(item)
        for _ in range(workers):
            await queue.put(None)

    async def consume() -> None:
        while True:
            item = await queue.get()
            try:
                if item is None:
                    return
                await handle(item)
            finally:
                queue.task_done()

    async with asyncio.TaskGroup() as group:
        active = {group.create_task(produce())}
        active.update(group.create_task(consume()) for _ in range(workers))
        while active:
            done, active = await asyncio.wait(
                active, return_when=asyncio.FIRST_COMPLETED
            )
            if any(task.cancelled() for task in done):
                # Отмена участника должна прервать весь pipeline.
                raise asyncio.CancelledError("pipeline participant cancelled")
```

Обычная ошибка участника прерывает `TaskGroup`. Самостоятельная отмена child task этого не делает, поэтому supervisor наблюдает завершения и поднимает `CancelledError` из тела группы: остальные участники отменяются и завершаются до выхода. Внешняя отмена также распространяется через группу, не превращаясь в успех или timeout зависшего producer.

Это fail-fast политика единой операции. Если частичные успехи допустимы, перехватывай только ожидаемые ошибки элемента внутри `handle`, сохраняй outcome и продолжай. Не скрывай инфраструктурный отказ или отмену под видом успешного batch.

Владелец async generator закрывает его, когда прекращает чтение; для generator с внешними ресурсами используй явный lifecycle, например `contextlib.aclosing`. Источник не должен скрыто читать весь набор до первого `yield`.

## Отмена и время

- Используй `try/finally` для освобождения ресурсов. Пойманный `CancelledError` после cleanup пробрасывай дальше.
- `TaskGroup` подходит связанным операциям, которые должны завершаться вместе; независимые durable jobs имеют отдельные состояния и supervisor.
- Сохраняй ссылки на созданные фоновые tasks, наблюдай исключения и дожидайся завершения при shutdown.
- Не вызывай `asyncio.run()` внутри уже работающего event loop.
- Считай deadline по монотонным часам процесса; абсолютные monotonic timestamps нельзя передавать другому хосту.
- Различай общий deadline и ограничения отдельных фаз подключения, чтения, записи и ожидания пула.
- Отмена ожидающей coroutine не гарантирует остановку уже выполняющегося thread или удалённого запроса. Для эффектов после timeout нужна идемпотентность/реконсиляция.
- Shield применяй только к обоснованному короткому cleanup с собственным пределом. Нельзя бесконечно защищать всю работу от отмены.
- Новые методы вроде `Queue.shutdown()` или `TaskGroup.cancel()` проверяй по целевой версии; приведённый шаблон их не требует.

Семантика structured concurrency и timeout зависит от распространения отмены; подавление отмены нарушает управление группой. [Python: cancellation](https://docs.python.org/3.12/library/asyncio-task.html#task-cancellation).

## Бюджет ресурсов

Считай верхнюю границу для всех процессов и реплик, включая временное удвоение при rolling deploy. Например, для однородного пула `replicas × processes × (pool_size + max_overflow)` — лишь часть DB connection budget; добавь миграции, jobs, администрирование и резерв восстановления.

| Ресурс | Что ограничить | Что наблюдать |
| --- | --- | --- |
| БД | Pools, overflow, transaction time, query time | Checkout wait, active/idle transactions, locks |
| HTTP upstream | Соединения, in-flight, retry budget | Pool timeout, latency, throttling |
| Threads/processes | Работники и очередь перед ними | Задержка старта, RSS, CPU |
| Задания | Admission, backlog, per-tenant fairness | Возраст самого старого задания, retries |
| Стримы | Число клиентов, buffered bytes, send timeout | Slow consumers, disconnects, backlog |

Per-process semaphore не обеспечивает общий лимит на кластер или tenant. Для общей квоты нужен координируемый механизм и поведение при его недоступности; для защиты отдельного процесса локальные лимиты всё равно полезны.

Не увеличивай pool, threads и replicas независимо: это может перенести перегрузку в БД или provider. Выбирай лимиты по измерению целевой нагрузки и доступному бюджету; неизвестные значения отмечай как гипотезы.

При shutdown перестань принимать новую работу, ограниченно дождись текущей, отмени локальную остаточную работу, затем закрой clients/pools. Durable jobs должны быть доступны для безопасного повторного захвата; `finally` не исполняется гарантированно при kill процесса.

## Проверки

1. Подай вход существенно больше `workers + pending`: одновременно активных вызовов не больше `workers`, память не растёт пропорционально всему входу.
2. Заблокируй sink: producer испытывает backpressure, overload завершается по определённому контракту.
3. Проверь обычный отказ worker, внешнюю отмену, самостоятельный `CancelledError` worker и самостоятельную отмену producer: группа завершается без зависания ожидающих участников и утечки tasks. Отмена остаётся `CancelledError`, а не превращается в успех или срабатывание внешнего guard timeout.
4. Проверь зависший sync SDK отдельно: завершение HTTP ожидания не выдаётся за прекращение фонового эффекта.
5. Выполни конкурентные DB операции с отдельными sessions; тест sharing одной session не должен использоваться как допустимый шаблон.
6. Запусти нагрузку с реальным числом процессов/реплик и имитацией rolling deploy; зафиксируй throughput, p95/p99, ошибки, queue age и ресурсы.
7. Сверь метрики до/после на сопоставимом workload. Статический расчёт лимитов не доказывает производительность.

## Первоисточники

- [Python 3.12: tasks, TaskGroup, timeout, threads](https://docs.python.org/3.12/library/asyncio-task.html).
- [Python: bounded asyncio queues](https://docs.python.org/3/library/asyncio-queue.html) — выбирать документацию целевой версии.
- [SQLAlchemy 2: отдельная AsyncSession для конкурентных tasks](https://docs.sqlalchemy.org/en/20/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks).
- [Starlette: shared thread pool](https://www.starlette.io/threadpool/) — проверять фактический limiter установленного стека.
