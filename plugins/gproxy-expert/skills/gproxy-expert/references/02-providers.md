# Провайдеры и credentials

Источники: [providers](https://gproxy.leenhawk.com/ru/guides/providers), [channel catalog](https://gproxy.leenhawk.com/ru/reference/channel-catalog). Офлайн: `channel-index.json`, 41 generated channel. Полный каталог — `generated/channels.json` в проверенном docs cache. Подробнее: [13-channel-specialization.md](13-channel-specialization.md).

## Выбор адаптера

| Upstream | Channel | Тип авторизации (проверить по runtime-каталогу) |
|---|---|---|
| OpenAI API | `openai` | API key |
| ChatGPT/Codex | `codex` | OAuth |
| Anthropic API | `claudeapi` | API key |
| Claude Code | `claudecode` | OAuth |
| Claude Web | `claudeweb` | разрешённая сессия |
| Kiro | `kiro` | OAuth |
| Google Gemini | `aistudio` / `geminicli` | ключ / OAuth |
| Vertex AI / Express | `vertex` / `vertexexpress` | сервисный аккаунт / ключ |
| OpenRouter | `openrouter` | ключ |
| DeepSeek | `deepseek` | ключ |
| AWS Bedrock / Azure | `aws_bedrock` / `azure` | зависит от канала |
| Совместимый сторонний сервис | `custom` | API key |
| MCP server | `mcp` | собственный разрешённый login, secret или no auth |

Перечень не исчерпывающий; `GET /admin/api/channels` (включает также тип `mcp`) важнее справочника для урезанной сборки. Для агрегатора сначала проверить native API/действительный base URL, каталог и формат ответа. Для `custom` указывать подходящие `dialects` (например `openai_chat`, `openai` для Responses) только если upstream реально поддерживает их. Названия моделей и URL не угадывать по бренду. Для подписочных каналов проверить условия использования и возможность авторизованного доступа до подключения.

## Порядок настройки

Provider → Credentials → Add / Add via login → тест → Models → route. Provider имеет отдельный JSON `config`, который зависит от канала. Один channel может иметь несколько provider. Разные ключи одного provider — пул, а не отдельные route members. Для диагностируемости маркируй аккаунты несекретными label.

Браузерный upstream OAuth: начать login в консоли, пройти официальный вход, завершить через предусмотренный callback. Device flow: авторизация владельцем, опрос по указаниям сервера. Не сохранять callback, code, cookies или refresh token в журнале. `authcode/start`, `authcode/complete`, `device/start`, `device/poll` принадлежат `/admin/api/credential-login/`. Варианты входа описывает сам channel. Не перепутать с OAuth, где сам GPROXY — issuer.

## Состояние / квота

`GET /admin/api/credentials/{id}/quota` — сохранённые данные; `POST .../quota-probe` — запрос актуальной информации upstream; `POST .../health-reset` — сброс локального состояния; `GET .../limits` — локальные ограничения. `quota-reset` — отдельная потенциально платная операция, не обычное обнуление лимита. Dead/disabled credential исключается; временно блокированный обычно уступает здоровым. Не сбрасывать здоровье многократно, не обходить throttling. `models/discover` и `models/test` под credential проверяют возможности, последнее может расходовать токены.

## Владение и сети

Credential без владельца может быть доступен глобально при наличии permission. Credential с владельцем ограничен соответствующим user/org/team, определяется привязкой вызывающего ключа. Connection profile наследуется от credential → provider → channel → instance. Меняй сетевые профили только для разрешённой связности, не для обхода политики upstream. Проверяй TLS, DNS, таймаут и доступность; секреты не передавай в base URL или общих правилах.
