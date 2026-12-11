# Каталог каналов и специальные сценарии провайдеров

Версия фактов: docs commit из [SOURCES.md](SOURCES.md). Сначала читайте [02-providers.md](02-providers.md). Здесь исключения, а не второй общий процесс настройки.

## Офлайн-каталог

[ channel-index.json ](channel-index.json) содержит 41 встроенный upstream-канал из `generated/channels.json` (внутренняя версия 4.3.2): ID, допустимые credential kinds, login modes/variants, флаги возможностей, имена/типы/обязательность config keys. Хостовые config keys перечислены отдельно. `mcp` — дополнительно документированный тип сервера, а не 42-й элемент этого generated upstream-каталога. Для другой сборки источником истины остаётся `GET /admin/api/channels`. Наличие capability не означает, что аккаунт, модель или тариф действительно её допускают.

Не угадывайте диалект или endpoint по маркетинговому названию. Для совместимого агрегатора без специальной реализации создаётся `custom` с подтверждённым списком `config.dialects`. Если уже есть отдельный канал (например, nvidia, vercel, cloudflare_ai_gateway), предпочтите его, проверив необходимые возможности. Base URL и endpoint конкретной операции — разные поля. `operation_endpoints` хранит полный URL для operation/dialect/transport; `operation_rules` меняет целевой протокол. Reset routing defaults удаляет оба вида переопределений; выполняйте только в согласованной области.

## Необычные различия

| Семейство | Что проверить |
|---|---|
| Claude API / Claude Code / Claude Web | `api_key` / OAuth / cookie — разные продукты и пулы. Не смешивать бюджет и модельную семантику. |
| Codex / OpenAI API | `codex` OAuth, `openai` API key. У них различаются доступные native/служебные операции, а также условия использования. |
| Kiro / Copilot / Gemini CLI | Различные loginModes и loginVariants. В Kiro GitHub/Google device flow и AWS authorization-code; сверить runtime descriptor перед входом. |
| GLM / GLM Coding Plan | `glm` PAYG, `glmcode` отдельный продукт. Оба используют api_key; каталог обнаруживается через ZCode, не доказывает entitlement конкретного ключа. Coding Plan не переключается на PAYG автоматически. |
| MiniMax | Отдельные провайдеры для subscription и PAYG полезны для изоляции расходов; H3 V2 video требует PAYG. Окна/баланс — показания, а не гарантия допуска. |
| Volcengine Ark | `volcengine_agent` и `volcengine_coding` используют выделенные пути продуктов. IAM для разрешённых control-plane запросов, API key для inference; enterprise seat metadata отдельно. Не включать платный перерасход автоматически. |
| AI Studio Playground | Cookie-авторизация имеет собственный жизненный цикл; проверять тип credential и источник. Не собирать чужие cookies и не переносить сессии из браузера без согласия владельца. |
| OrcaTerm | Проверить фактическую поддержку моделей и native tool/result протокола. Usage может быть локальной оценкой; произвольные функции не гарантированы. |

Claude-specific fallback (настройки `fallback_mode`, `fallback_models`) относится к замене upstream модели и отличается от смены route member/credential при сетевой ошибке. По документации режимы off/default/models и максимум три fallback-модели. Anthropic/OpenRouter используют собственное поведение; некоторые облачные каналы делают дополнительные физические попытки на refusal. Не применять это для обхода политики провайдера; отдельно учитывать попытки, разрешение на затраты и побочные эффекты инструментов. Не включать режимы `low_priority`, `extended_usage` или paid usage без проверенных продуктовых условий и явной политики расходов; локальный сброс квоты не меняет квоту поставщика.

## OAuth upstream: конкуренция и наблюдаемость

Pending login хранится в общем кэше с TTL, PKCE и state проверяются шлюзом. Device poll — один шаг, клиент соблюдает интервал/slow_down. Сохранение полученного credential использует тот же путь записи конфигурации. Refresh возвращает полный заменяющий secret; сохранение защищено CAS по version. Окончательный invalid_grant переводит credential в dead, временная ошибка транспорта — нет. Не пытайтесь «вылечить» отозванный токен циклическим принудительным refresh: требуются официальный повторный вход и проверка владельца.

Исходные клиентские auth и hop-by-hop headers не должны передаваться как upstream credentials. Effective allowed_headers — объединение глобального, provider и channel allowlist. Не помещать в статические headers пользовательские секреты/ПДн и не открывать проксирование произвольных адресов.
