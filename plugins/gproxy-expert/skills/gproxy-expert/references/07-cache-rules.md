# Prompt cache, session affinity и rewrite

Источники: [prompt caching](https://gproxy.leenhawk.com/ru/guides/claude-caching), [rewrite](https://gproxy.leenhawk.com/ru/guides/rules), [CLI](https://gproxy.leenhawk.com/ru/guides/cli-clients). Документированные строки и exact JSON — в оригинале `ru/guides/claude-caching.mdx` в verified docs cache.

## Разделение кэшей

Prompt/KV cache хранит upstream, если это поддержано моделью/протоколом; экономит повторный расчёт стабильной части. Redis/Memory GPROXY хранит рабочее состояние шлюза (лимиты, leases, affinity и т.п.); включение Redis не доказывает prompt caching. Прогрев = первый разрешённый запрос со стабильным префиксом, который может создать cache. Keepalive — отдельный расходный сценарий, не гарантия cache persistence. Не запускать фоновые платные прогревы без согласованной экономики и разрешения поставщика.

## Настройка

1. Выяснить target dialect, не только клиентский API. Для Claude — `cache_control`, для OpenAI поддержка зависит от модели/формата, в GPROXY есть `prompt_cache_breakpoint`; для Gemini нет такого breakpoint. Browser Claude не предоставляет такого же контроля.
2. Providers → Rules: `cache_breakpoint` либо нативные поля клиента. Magic-cache switches: `enable_claude_magic_cache` и `enable_openai_magic_cache` (если канал предлагает). В v4 обработка относится к target dialect; строки-маркеры удаляются на поддерживаемых каналах даже при выключении magic-cache. Три точных magic strings (синтаксические константы, не секреты):

```text
GPROXY_MAGIC_STRING_TRIGGER_CACHING_CREATE_7D9ASD7A98SD7A9S8D79ASC98A7FNKJBVV80SCMSHDSIUCH
GPROXY_MAGIC_STRING_TRIGGER_CACHING_CREATE_49VA1S5V19GR4G89W2V695G9W9GV52W95V198WV5W2FC9DF
GPROXY_MAGIC_STRING_TRIGGER_CACHING_CREATE_1FAS5GV9R5H29T5Y2J9584K6O95M2NBVW52C95CX984FRJY
```

Первая — default, вторая — Claude 5m / OpenAI 30m, третья — Claude 1h / OpenAI 12h (по закреплённой документации; проверить реальную поддержку). До 4 breakpoints вместе с клиентскими. TTL не гарантирует хранение или цену. В Responses преобразование инструкций может поменять размещение prefix; проверять семантику запроса. Не внедрять markers в пользовательские данные без согласованной архитектуры.
3. Стабильные system/tools/history prefix — в начале; динамические timestamps/request IDs — после границы, не в кэшируемой части. Для multi-turn используй стабильный `x-gproxy-session-id` на разговор, уникальный в рамках клиента/тенанта, включи route `sessionAffinity`. `prompt_cache_key` и `previous_response_id` не являются идентификаторами сессии GPROXY.
4. Сравнить два запроса с одинаковым длинным префиксом и минимальной динамической частью в рамках поддерживаемого окна; подтвердить model/provider/credential, реальные cache_creation/read usage и цену. Для контрольной группы поменять prefix; не экстраполировать из одного запроса.

## Rewrite: безопасная инженерная работа

Запрос: convert to upstream dialect → rules → отправка. Ответ: rules → convert to client. Поэтому JSON paths — на стороне провайдера. `action`: `system_text`, `cache_breakpoint`, `set`, `delete`, `merge`, `replace`, `header_set`, `header_merge`. `phase`: request/response/both; `target`: body/header/query; фильтры по операции, модели, заголовку, событию, телу. Включённые привязки и правила сортируются по `sortOrder`, затем ID; каждое правило видит результат предыдущего. Для условий есть фильтры по операции, модели, event, header/body, в том числе JMESPath. Проверяй конкретный JSON selector и формат target. Не используй широкий regex для модификации всех потоков: можно сломать tools, usage или prefix. `PUT /admin/api/rule-sets/{id}/rules` заменяет целый набор; применение preset также заменяет его. Backup и diff обязательны.

Проверять отдельные события SSE/WS, terminal events, валидность JSON, reasoning, tool-call arguments и usage. Размер событий ограничен настройкой `maxStreamEventBytes`. Не отключать защиту для скрытия ошибок: воспроизводить на тестовом провайдере.
