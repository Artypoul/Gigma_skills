# Протоколы, файлы, медиа, Realtime и Gemini tool delivery

Источники: [routing table](https://gproxy.leenhawk.com/ru/reference/routing-table), [providers](https://gproxy.leenhawk.com/ru/guides/providers), [Gemini tool delivery](https://gproxy.leenhawk.com/ru/guides/gemini-tool-delivery), локальная карта [api-contracts.json](api-contracts.json).

## Матрица операций

| Зона | Проверяемая поверхность |
|---|---|
| Chat / Responses / Messages / Gemini | `/v1/chat/completions`, `/v1/responses`, `/v1/messages`, `/v1beta/models/{model}:generateContent`; SSE отдельно |
| Tokenizer / compact | `/v1/messages/count_tokens`, `/v1/responses/input_tokens`, `/v1/responses/compact`, Gemini countTokens |
| Embeddings / rerank / moderation / search | `/v1/embeddings`, `/v1/rerank`, `/v1/moderations`, `/v1/search` |
| Audio / image / video | `/v1/audio/*`, `/v1/images/*`, `/v1/videos` и операции по ID; JSON vs multipart, отдельные цены |
| Files / publications | `/v1/files`, `/v1beta/files`, `/upload/v1beta/files`, `/publications/{id}`; поддержка зависит от диалекта |
| Decisions / Interactions | `/v1/decisions`, `/v1beta/decisions`, `/v1/interactions`, `/v1beta/interactions` |
| Realtime / Live | `/v1/realtime`, `/v1/realtime/calls`, `/v1/live/sessions`, Gemini Bidi WebSocket |
| Responses WebSocket | GET Upgrade на `/v1/responses`, POST на том же пути — другой транспорт |

Это индекс интерфейсов, не универсальная гарантия конверсии или доступности. По каждой задаче проверяйте method/path, content type, native/converted operation, модель, provider/channel support, scope и usage. Общие пути models/files выбирают диалект по клиентским заголовкам: x-goog-api-key → Gemini, anthropic-version/x-api-key → Claude; без них OpenAI. Передавайте один auth header. Mount namespace выигрывает при конфликте имени с provider; проверяйте конфликт до публикации alias. Служебная операция в namespace с несколькими подходящими провайдерами может вернуть 409.

## Stateful resources и изоляция

Успешно созданный file/video привязывается к клиенту и исходному credential. Ключи и console sessions одного пользователя считаются одним клиентом, каждый OAuth grant — отдельным. Чужой/несуществующий ID даёт одинаковый 404. Списки фильтруются после upstream pagination: пустая страница не означает конец. Проверяйте cursor. Нельзя использовать в одном запросе ресурсы, принадлежащие разным credentials (400). URL возобновляемой Gemini upload привязан к caller; при reverse proxy проверяйте public_base_url. Не переносите ресурсные ID между tenants.

Gemini Interactions: native SSE, get/cancel/delete, previous_interaction_id и продолжения привязаны к исходному caller/credential; agent проходит проверку как model. Для background/store/продолжения нужна проверка native поддержки. Конверсия text/function calls не гарантирует весь набор stateful функций. Decisions: OpenAI ↔ Gemini поддерживают частичное преобразование, но не все поля, мультимодальность и refusal. Вероятности принадлежат ответившей модели; не интерпретировать conversion как калибровку.

## Realtime и WS

Realtime admission выполняется до HTTP 101; соединение занимает concurrency slot до закрытия, диалекты не преобразуются между собой. Responses WS — другой контракт: handshake аутентифицирует, затем каждый response.create проходит проверку модели/лимитов; idle socket не считается активной генерацией. Независимые stream_id, cancel, terminal/error events и previous_response_id требуют отдельных тестов. Начатый или неопределённый результат генерации не повторять на другом target. Локальный context warmup WS-bridge не равен upstream cache creation. Прямой upstream client secret позволяет трафику идти мимо GPROXY admission/usage: не выдавать такой секрет клиенту при требовании обязательного учёта. Это особая операция, а не обычный gateway key.

## Gemini magic tool delivery

Отдельное поведение от Claude prompt caching. Флаг провайдера `config.enable_gemini_magic_tool_delivery` применим только к заявленным Gemini channels (aistudio, vertex, vertexexpress, geminicli, antigravity, playground на pinned версии). Существуют три документированные строки-маркера: TOOL_DELIVERY, TOOL_WRAP_BEGIN, TOOL_WRAP_END; точные значения брать из проверенного локального upstream MDX, а не реконструировать. При выключенной функции поддерживаемый канал удаляет маркеры без преобразования; если клиент уже объявил tools, режим не применяется. При включении создаётся специальная функция narrative, результат которой преобразуется обратно в текст. Wrap переносит диапазон текста в описание функции, изменяет контекст и уничтожает стабильный cache prefix; это не оптимизация кэша. Gemini может отдавать аргумент функции целиком, поэтому TTFT/потоковое поведение меняются. Для playground обязательность вызова не гарантирована. Не внедрять markers в пользовательские данные скрытно; проверять семантику и использование инструментов на синтетической нагрузке.

## Приёмка

Тесты на разрешённый ресурс, чужой ID, пустую промежуточную страницу, смешанные credentials, cancellation/reconnect, частичный stream, запрет прямых upstream secrets, model capability mismatch и корректный media billing. Для файлов защищать fetch/publication URL, срок доступа, MIME, объём и право доступа; никакие произвольные внешние URL без разрешения.
