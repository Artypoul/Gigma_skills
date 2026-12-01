# Надёжность и эксплуатация

## Содержание

- [Определить цель и бюджет](#определить-цель-и-бюджет)
- [Настроить деградацию и повторы](#настроить-деградацию-и-повторы)
- [Запуск и владение ресурсами](#запуск-и-владение-ресурсами)
- [Ранний drain и остановка](#ранний-drain-и-остановка)
- [Наблюдаемость](#наблюдаемость)
- [Миграции и выпуск](#миграции-и-выпуск)
- [Проверки готовности](#проверки-готовности)
- [Первоисточники](#первоисточники)

## Определить цель и бюджет

Прочти реальные deploy manifests, systemd/контейнерные настройки, reverse proxy, secrets configuration, health probes и runbooks. Используй существующий способ запуска; не добавляй Kubernetes, новый process manager или второй deployment pipeline без потребности задачи.

Зафиксируй SLI, целевой SLO и окно измерения по решениям проекта. Для API это могут быть доля успешных допустимых операций и latency; для очереди — возраст/срок завершения задания; для stream — время первого события и доставка терминального исхода.

Определи числитель/знаменатель и классификацию client errors, cancellations, provider failures и maintenance. Иначе одинаковая метрика будет означать разное для команды и пользователя. Не объявляй произвольные проценты надёжности и миллисекунды достигнутыми.

Error budget связывает согласованный SLO с наблюдаемыми отказами за окно; правила замедления release или реагирования должны быть решением проекта. Не меняй SLO, исключения из SLI или alert threshold, чтобы новая реализация выглядела успешной.

Разложи request budget на admission wait, DB/HTTP pool wait, исполнение, retries и ответ. HTTPX различает connect/read/write/pool timeouts; read timeout на chunk не заменяет общий deadline всей операции. [HTTPX timeouts](https://www.python-httpx.org/advanced/timeouts/).

Установи предел общего времени и нижележащих фаз. До retry проверь оставшееся время. Для долгого stream отдельно согласуй idle, send, upstream и общий lifetime; keep-alive timeout сервера не равен deadline HTTP use case.

Считай pools, threads, buffers и admission limits на все процессы/реплики, включая surge при rolling deploy. Конкретный расчёт см. в [async and capacity](async-and-capacity.md); увеличение replicas не должно превышать лимит БД или provider.

## Настроить деградацию и повторы

| Отказ | Реакция по контракту | Чего избегать |
| --- | --- | --- |
| Pool/admission исчерпан | Bounded ожидание либо overload response | Неограниченная очередь ожидания |
| Read-only dependency временно недоступна | Ограниченный retry или допустимый cache/fallback | Устаревший результат без согласованной семантики |
| Side effect завершился неопределённо | Сохранение unknown и реконсиляция | Новый ключ и слепое повторение |
| Обязательная зависимость не готова при startup | Явный startup failure | «Готовый» процесс с нерабочими routes |
| Необязательная функция недоступна | Документированная частичная деградация | Успех с незаметно пропущенным обязательным действием |

Retry policy задаёт retryable причины, лимит попыток, backoff/jitter, deadline и ответственность одного слоя. Исключения validation/auth/business conflict не становятся transient только потому, что декоратор ловит `Exception`.

Circuit breaker имеет состояния, threshold, период наблюдения, half-open probes и правила восстановления; retry — попытки отдельной операции. Tenacity является библиотекой повторов: не импортируй выдуманный breaker и не считай retry-декоратор защитой от перегрузки. [Tenacity](https://tenacity.readthedocs.io/en/latest/).

Для per-process breaker учитывай суммарные half-open probes всех реплик. Внутренние retries HTTP SDK, DB driver и worker должны быть видимы в общем бюджете. Для внешних эффектов следуй [durable jobs](distributed-jobs.md).

## Запуск и владение ресурсами

При startup сначала проверь конфигурацию, затем открывай ресурсы в порядке зависимостей. Каждому успешному acquisition сразу сопоставляй cleanup; ошибка следующего шага должна освободить уже открытые ресурсы.

`AsyncExitStack` помогает регистрировать context managers и async cleanup по мере открытия и закрывает их в обратном порядке. Но если `__aenter__` конкретного ресурса сам частично открыл соединение и упал, его собственная реализация обязана убрать эту частичную работу. [Python contextlib](https://docs.python.org/3.12/library/contextlib.html#contextlib.AsyncExitStack).

Порядок владения задавай явно: clients/pools живут дольше supervisors/tasks, которые ими пользуются. Supervisor сначала перестаёт принимать задания и завершается, только затем закрываются его dependencies. Не закрывай pool перед ожидающими commit tasks.

| Состояние | Что разрешено |
| --- | --- |
| Starting | Инициализация, ограниченные dependency probes; нет обычного трафика |
| Ready | Приём работы в рамках ёмкости |
| Degraded | Только согласованные работающие сценарии |
| Draining | Нет новой долгой работы; контролируемое завершение текущей |
| Stopping | Cleanup и ограниченное завершение процесса |

Readiness показывает пригодность обслуживать выбранные операции; liveness — способность процесса продолжать работу. Не привязывай liveness ко всем внешним сервисам: их авария может вызвать бесполезную волну рестартов. Не проверяй readiness тяжёлой записью или безграничным внешним запросом.

Lifespan выполняется на каждом worker отдельно. Не запускай в нём singleton scheduler, миграции или обязательное задание без предусмотренного распределённого владения. [Uvicorn lifespan](https://uvicorn.dev/concepts/lifespan/).

## Ранний drain и остановка

Проверь порядок shutdown именно установленного ASGI server/process manager. Uvicorn сначала прекращает приём и ожидает connections/tasks, затем вызывает lifespan shutdown; долгий stream может удерживать этот этап. Флаг остановки, устанавливаемый только после `yield` lifespan, не годится как единственный ранний drain signal. [Uvicorn server behavior](https://uvicorn.dev/server-behavior/).

1. Через существующий deployment/control механизм переведи каждый нужный worker в draining **до** ожидания его долгих запросов сервером.
2. Убери readiness/маршрутизацию новой работы и учти время распространения изменения в балансировщике.
3. Прекрати новый claim jobs и новые долгие streams; in-flight запросы обрабатывай по принятой политике.
4. Предупреди/заверши подписки по протоколу либо разреши bounded drain с возможностью reconnect/replay.
5. Дождись коротких операций в пределах общего shutdown budget; затем отменяй локальные остаточные tasks.
6. Durable jobs сохраняют проверяемый исход либо становятся доступными для recovery по lease; не записывай ложный success.
7. Закрой tasks, clients/pools и ограниченно flush telemetry; процесс должен уложиться в kill deadline менеджера.

Не добавляй публичный drain endpoint и не перехватывай signals поверх сервера без необходимости. Если существующего раннего механизма нет, реализуй интеграцию с supervisor/pre-stop в рамках задачи и проверь все worker processes, а не только один случайный HTTP handler.

ASGI lifespan shutdown и внешний termination grace — разные временные границы. Согласуй запас времени на drain, отмену и cleanup; принудительное завершение процесса должно оставаться безопасным для durable состояния. [ASGI lifespan](https://asgi.readthedocs.io/en/stable/specs/lifespan.html).

## Наблюдаемость

Используй существующую instrumentation, исключив двойной сбор одних spans/meters. Согласуй версии OTel SDK, exporters и semantic conventions с lockfile. Отказ exporter не должен превращаться в бесконечную блокировку business path.

Минимальный набор сигналов определяется изменением: latency/error rate, pool wait, queue age, active jobs/streams, retry count, cancellation, stale lease, outbox lag, dead letters и resource saturation. Сигнал должен отвечать на вопрос оператора, а не просто увеличивать объём данных.

Для metrics выбирай ограниченные labels: шаблон route, операция, класс результата, известная dependency. Не используй tenant/user/run IDs, raw URL/query, текст ошибки, SQL и произвольный model name как неограниченные labels. OTel views/filtering/cardinality limits — дополнительная защита, не замена правильной схемы. [OTel Metrics SDK](https://opentelemetry.io/docs/specs/otel/metrics/sdk/#cardinality-limits).

Trace/log metadata очищай от tokens, credentials, payload, prompt/completion и персональных данных по [security guide](security-and-tenancy.md). Не копируй `url.full` и request headers автоматически; route template и error code обычно полезнее для диагностики и безопаснее. [HTTP semantic conventions](https://opentelemetry.io/docs/specs/semconv/http/http-spans/).

Alerts связывай с impact, временем нарушения и действием: runbook, dependency, owner/on-call route, способы диагностики/восстановления. Не внедряй самопроизвольное удаление очередей, ключей или данных как «авторемонт».

## Миграции и выпуск

Запускай миграции отдельным контролируемым deployment шагом с предусмотренным ownership/lock. Каждый API worker не должен конкурировать за `alembic upgrade` при старте. Наличие файла миграции не подтверждает применённую схему: прочитай version/state целевой БД разрешённым способом.

При совместном существовании старого и нового кода используй последовательность по риску:

1. **Expand:** совместимая схема/контракт; старый код ещё работает.
2. **Backfill:** bounded, возобновляемая обработка с checkpoints и reconciliation; согласуй concurrent writes.
3. **Cutover:** новый read/write path после проверок данных и consumers, с определённым recovery.
4. **Contract:** удаление старых полей/paths только после исчезновения старых writers/readers и истечения нужного replay окна.

Выбирай технику data migration отдельно от schema migration; крупное преобразование не обязано помещаться в одну DDL transaction. [Alembic cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html#data-migrations-general-techniques).

Rollback кода безопасен лишь при совместимости данных/схемы; destructive downgrade не является универсальным восстановлением. Для необратимого шага подготовь проверенный restore/roll-forward путь, последствия для новых записей и точку остановки. Не выполняй production cutover/deploy без соответствующего разрешения.

## Проверки готовности

- Откажи второму startup resource: первый закрывается, readiness не становится true.
- Запусти несколько workers: нет дублирующих миграций/schedulers, суммарные pools укладываются в бюджет.
- Держи активный stream и job при drain: ранний сигнал достигается до lifespan teardown; shutdown ограничен временем.
- Останови процесс принудительно: durable work восстанавливается без ложного success и повторного незащищённого эффекта.
- Замедли зависимость/исчерпай pool: срабатывают admission/deadline и понятная деградация, retries не растут бесконтрольно.
- Отключи telemetry collector: сервис продолжает работать, exporter buffer ограничен; canary secrets отсутствуют в экспортируемых данных.
- Проверь old/new coexistence, возобновление backfill, сверку данных и выбранный recovery path в изолированном стенде.

Результаты фиксируй по [verification contract](testing-and-verification.md). Описанный runbook и зелёный unit suite не равны подтверждённой эксплуатационной готовности; недоступные проверки остаются явно незапущенными.

## Первоисточники

- [HTTPX: timeout phases](https://www.python-httpx.org/advanced/timeouts/).
- [Python: AsyncExitStack](https://docs.python.org/3.12/library/contextlib.html#contextlib.AsyncExitStack).
- [Uvicorn: lifespan](https://uvicorn.dev/concepts/lifespan/) и [server behavior](https://uvicorn.dev/server-behavior/).
- [ASGI: startup/shutdown protocol](https://asgi.readthedocs.io/en/stable/specs/lifespan.html).
- [OTel: Metrics SDK](https://opentelemetry.io/docs/specs/otel/metrics/sdk/) и [HTTP spans](https://opentelemetry.io/docs/specs/semconv/http/http-spans/).
- [Tenacity: retry library](https://tenacity.readthedocs.io/en/latest/).
- [Alembic: data migration techniques](https://alembic.sqlalchemy.org/en/latest/cookbook.html#data-migrations-general-techniques).
