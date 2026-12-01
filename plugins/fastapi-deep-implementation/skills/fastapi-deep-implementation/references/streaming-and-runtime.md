# Стриминг, lifecycle и runtime-сервисы

## Содержание

- [Зафиксировать контракт](#зафиксировать-контракт)
- [Разделить работу и подписку](#разделить-работу-и-подписку)
- [SSE и WebSocket](#sse-и-websocket)
- [Replay и несколько процессов](#replay-и-несколько-процессов)
- [Ресурсы и отмена](#ресурсы-и-отмена)
- [Совместимость AI API](#совместимость-ai-api)
- [Проверки](#проверки)
- [Первоисточники](#первоисточники)

## Зафиксировать контракт

Прочти живых consumers, proxy-конфигурацию, типы событий, generated OpenAPI и версии FastAPI/Starlette/ASGI-сервера. Новые native SSE API из upstream main нельзя считать доступными в lockfile проекта.

До кода запиши: кто создаёт работу, кто владеет её отменой, какие состояния терминальные, какие события обязательны, что происходит при reconnect, перегрузке и потере runner. Отдели «принято», «начато», «получены данные» и «завершено».

| Объект | Время жизни | Источник истины |
| --- | --- | --- |
| HTTP/WS subscription | Одно соединение | Transport task и её cleanup |
| Durable run/job | До терминального результата и retention | Durable state + attempt/lease |
| Runner | Пока доступен и имеет lease | Registry/capabilities/heartbeat |
| Event stream | До истечения согласованного retention | Упорядоченный журнал или явно best-effort transport |

Это разделение применяй только к фактическому продукту. Для одноразового интерактивного запроса допустима привязка работы к соединению, если это и есть принятый контракт.

## Разделить работу и подписку

1. До открытия stream аутентифицируй запрос и проверь право на конкретный run и tenant.
2. Для durable run сохрани команду до подтверждения принятия и назначь независимый worker lifecycle.
3. Открывай подписку только на разрешённый run; stream ID и resume cursor не дают право доступа.
4. Реши, означает ли disconnect отмену работы или только закрытие подписки; одинаково реализуй это в API, worker и UI.
5. Отдельная команда cancel должна быть авторизована и идемпотентна; запиши намерение durable.
6. Worker принимает cancel в допустимых точках, завершает cleanup и фиксирует фактический исход.
7. Если completion уже победил cancel, возвращай фактическое терминальное состояние. Не обещай отменить уже совершённый внешний эффект.

Не связывай обязательную работу с `BackgroundTasks` HTTP-ответа. Наличие фоновой coroutine не доказывает, что другой процесс найдёт run после рестарта.

## SSE и WebSocket

Для SSE используй `text/event-stream`, корректное UTF-8 framing и завершающую пустую строку события. Поля `id`, `event`, `data` и reconnect semantics определены стандартом. Для JSON payload сериализуй данные, не вклеивай произвольные строки в frame. [WHATWG SSE](https://html.spec.whatwg.org/multipage/server-sent-events.html).

Поддержка `Last-Event-ID` клиентом не создаёт серверный replay автоматически. Проверь конкретный клиент: browser EventSource, fetch stream, SDK или desktop transport могут иметь разные auth и reconnect механизмы.

WebSocket тоже требует framing/schema, sequence, auth и backpressure на уровне приложения. Ограничь размер сообщения, входящую частоту и исходящую очередь; проверяй доступ каждого действия, а не только handshake. Для cookie-auth проверь Origin/CSRF-модель согласно существующему проекту.

До отправки response headers заверши возможные проверки доступа и контракта. После начала stream обычная замена HTTP status уже невозможна: используй предусмотренное протоколом error event/close и фиксируй итог работы отдельно.

Согласуй heartbeat, idle timeout, максимальную длительность, proxy buffering/compression и send timeout. Проверяй путь через реальный reverse proxy: прямой вызов ASGI не подтверждает доставку чанков в production-конфигурации.

## Replay и несколько процессов

Обеспечь устойчивую идентичность события и порядок в scope конкретного run/attempt. Назначай последовательность централизованно в журнале или через атомарный протокол; разные workers не должны независимо выдавать одинаковые номера.

Выбери один из честных контрактов:

- **Best-effort:** потеря уведомления допустима, а клиент перечитывает текущий snapshot. Отсутствие replay обозначено явно.
- **Durable replay:** committed события доступны по cursor в заданном retention; клиент дедуплицирует повторную доставку.

Process-local connection manager обслуживает только свой процесс. При `n` API workers и `n` runners нужны общий журнал/шина и mapping владения; sticky routing не восстанавливает данные после потери процесса.

Redis Pub/Sub имеет at-most-once доставку; отключённый подписчик теряет сообщения. Его можно использовать как wake-up, если данные перечитываются из durable журнала. [Redis delivery semantics](https://redis.io/docs/latest/develop/pubsub/#delivery-semantics).

Простой корректный путь replay:

1. Проверь tenant/run и допустимость cursor, включая тип, длину и границы.
2. Прочти bounded batch committed записей `sequence > cursor` в установленном порядке.
3. Закрой DB session/transaction, затем отправляй сериализованный batch клиенту.
4. Продвинь локальный cursor по реально отправленным frames; клиент отслеживает принятые event IDs.
5. При отсутствии данных жди bounded poll/wake-up и снова читай журнал с того же cursor.
6. Заверши после предусмотренного терминального события и отправки всех обязательных предшествующих событий.

Wake-up может потеряться, поэтому bounded periodic read остаётся страховкой. Если выбран протокол «history → live subscription», докажи отсутствие окна между этими фазами; одного последовательного вызова двух API недостаточно.

Sequence должен соответствовать доступному committed порядку. Нельзя пропустить временно неcommitted меньший номер и навсегда перейти за него: сериализуй append внутри run либо выбери cursor, который корректно описывает commit visibility.

Для истёкшего retention или обнаруженного gap верни явный предусмотренный контрактом resync/ошибку; не выдавай неполную историю за полную. Terminal state и terminal event фиксируй согласованно, с защитой от конкурирующих попыток.

## Ресурсы и отмена

- Не держи request-scoped DB transaction на всё время stream; передавай DTO/IDs, открывай короткие отдельные UoW для batch reads/writes.
- Не передавай request session в worker, который живёт дольше запроса.
- Закрывай upstream response/generator и локальную подписку в `finally`; освобождай permits независимо от исхода.
- Обрабатывай disconnect и send failure согласно фактическим версиям сервера. ASGI 2.4 описывает ошибку отправки в закрытое соединение; старые реализации могут вести себя иначе.
- Не создавай конкурирующих readers одного ASGI `receive` без coordination: они могут поглотить body/disconnect друг у друга.
- Ограничивай очередь по количеству и байтам, задержку доставки и максимальное отставание подписчика.
- Для медленного подписчика выбери bounded ожидание, разрыв с replay или snapshot resync. Потеря обязательных событий молча недопустима.
- Отмена подписки не должна отменять независимый durable worker, если контракт этого не требует.
- При падении worker lease/fence предотвращает запись старой попытки; потерянный socket не подтверждает завершение run.

Не рассчитывай на disconnect check после каждого `yield` как на универсальную гарантию: зависший upstream await также должен иметь deadline, cancellation path и закрытие ресурса. [ASGI disconnect/send](https://asgi.readthedocs.io/en/latest/specs/www.html), [Starlette requests](https://www.starlette.io/requests/).

## Совместимость AI API

Требование «OpenAI-compatible» сначала преврати в точную матрицу: endpoint и версия API, используемый SDK, request fields, stream event schemas/order, ошибки, tool calls, usage, IDs, resume/cancel и поддерживаемые опции. Если пользователь требует `/v1/responses`, не заменяй его Chat Completions ради готового примера.

Читай текущие контракты и код адаптера в проекте, затем документацию требуемой версии провайдера. Новое поле/событие из upstream не добавляй в публичный контракт без проверки consumers. Неподдерживаемые опции отвергай явно или документируй согласованную деградацию.

Раздели provider protocol adapter, внутреннюю модель run/events и публичный API adapter. Внутренние runner IDs, диагностические события и raw stderr CLI не должны случайно попасть в совместимый публичный stream.

Для CLI runner отдельно определи framing stdout, stderr diagnostics, process-tree cleanup, exit status, EOF без terminal event, backpressure и дедупликацию повторов. Не считай строку stdout законченным событием без парсера конкретного протокола.

Не фиксируй число runners константами из примера. Назначение учитывает capabilities, protocol version, lease и доступную ёмкость; восстановление не должно зависеть от памяти единственного API worker.

## Проверки

| Сценарий | Проверить |
| --- | --- |
| Разрыв до headers / после первого frame | Разные корректные HTTP/stream ошибки и cleanup |
| Отмена во время ожидания upstream | Нет утечки task, response, permit и DB connection |
| Медленный или прекративший чтение клиент | Ограниченная память и документированный slow-consumer outcome |
| Reconnect в другой API process | Повторяемый replay в scope того же tenant/run |
| Событие между history и live | Ни одной молча потерянной записи |
| Задержанный commit меньшей sequence | Cursor не пропускает будущую видимую запись |
| Дубликат frame / terminal | Клиент дедуплицирует, логический итог согласован |
| Потеря runner после внешнего эффекта | Нет слепого повторения, есть unknown/reconciliation |
| Restart, rolling deploy, смена protocol version | Обещанный durable lifecycle сохраняется |
| Истёкший cursor или чужой run | Явный gap/auth outcome без чужих данных |

Верифицируй реальный incremental read и disconnect через сетевой клиент/сервер. In-process HTTP test может буферизовать весь stream и не доказывает streaming latency или поведение proxy.

## Первоисточники

- [WHATWG: Server-sent events](https://html.spec.whatwg.org/multipage/server-sent-events.html).
- [ASGI: HTTP/WebSocket messages и версии disconnect semantics](https://asgi.readthedocs.io/en/latest/specs/www.html).
- [Starlette: request stream и disconnect](https://www.starlette.io/requests/).
- [Redis: Pub/Sub guarantees](https://redis.io/docs/latest/develop/pubsub/).
