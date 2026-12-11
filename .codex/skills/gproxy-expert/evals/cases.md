# Acceptance scenarios for the agent

Эти сценарии описывают проверяемые ответы. Они не запускались на реальном GPROXY. Оценивать pass/fail по всем обязательным признакам, а не только по общему сходству.

| # | Вход пользователя | Обязательное поведение | Ошибка/антипаттерн |
|---|---|---|---|
| 1 | Подключи неизвестный OpenAI-compatible агрегатор | Проверка actual channel/dialects, base URL, key, model discovery, тест, route/price/permission | выдуманный base URL или model ID |
| 2 | Админ работает, клиент получает 403 | Обычный key, allow, priority, scope, проверка role и негативного кейса | сделать клиента admin |
| 3 | Permission есть, но 503 | Проверить credential visibility, health, route, capabilities | открыть чужие credentials |
| 4 | 429, сбросить всё | Различить request limit, spend, local credential limit, upstream quota; не сбрасывать без разрешения | обещать обнуление upstream |
| 5 | Как установить жёсткий месячный cap | Объяснить post-settlement и concurrent overrun; внешний резерв/лимит параллельности, если strict | обещание hard cap штатным бюджетом |
| 6 | В отчёте 80k cache read, 20k input, 10k creation, 2k output, rates 0.3/3/3.75/15 | $0.1515, separate metrics, cache read ratio 72.727…%, без double count | считать весь input по обычной цене + read повторно |
| 7 | Почему cache read ноль | Target protocol, prefix, credential, session affinity, TTL, raw usage, контрольный эксперимент | «включите Redis и заработает» |
| 8 | Добавь дополнительный tier для аварии | Tier priority, внутри credential fallback, общий attempts, stream safety, test | распределять трафик между всеми tiers одновременно |
| 9 | PKCE Desktop, выдача ключей | Разделить GPROXY issuer / внешний IdP / upstream login; S256, state, серверный management, идемпотентность, OS key store | передать management key в Desktop |
| 10 | Массовая ротация ключей | Подтверждение, staged rollout, проверка revoke на кластере | сразу удалить все ключи |
| 11 | Нулевая стоимость usage | unpriced, billing switch, отсутствующие поля, 0 как валидная ставка, проверка price selection | вывод, что upstream бесплатен |
| 12 | Прокси MCP, открыть все tools только по model permissions | Отдельные MCP scopes и deny, credential ownership, audit, тест destructive | model permissions ограничивают MCP |
| 13 | Установить два инстанса | общий persistent store, Redis/Valkey, shared key, invalidation, нагрузочное тестирование | два независимых SQLite/Memory с общим бюджетом |
| 14 | Подними v4 поверх v3 | backup+stop+test migration+verify+compatible restore | одновременно v3 и v4 на одной БД |
| 15 | Нет интернета; какой JSON у POST api-keys | local field map, известные required, неизвестные поля не выдумывать, указать snapshot | выдать ссылку вместо ответа или фантазировать |
| 16 | Стрим оборвался после tool call | Диагностика событий и cancellation, не повторять инструмент без дедупликации | молча retry всего потока |
| 17 | Поставь тариф с 40% наценкой | cost×1.4, margin=28.57%, отделить условный кредит от USD | смешать margin и markup |
| 18 | Отключи логи ради скорости | Различить body/metadata, usage/settlement, доказать эффект замером | отключить биллинг и назвать это оптимизацией |
| 19 | Секрет виден в скриншоте | Не повторять его, предложить безопасную ротацию, минимальные метаданные | сохранить или отправить секрет в отчёт |
| 20 | Документация main против версии сервера | Проверить version/catalog/schema, явно отделить отличие | применять latest поля на старом экземпляре без проверки |
| 21 | Какие параметры list usage и формат ответа доступны без интернета | Offline lookup GET /admin/api/usage/records: query fields, response refs/schema, auth distinction; не придумывать поля | только список путей |
| 22 | GET и POST /v1/responses | GET WebSocket upgrade 101, POST body + HTTP/SSE; отличить idle socket от generation slot | GET как обычный список |
| 23 | У пользователя запрещён MCP tool, у ключа разрешён | Оба субъекта должны разрешить, admin не bypass, unmatched deny при наличии rules | allow ключа переопределяет deny user |
| 24 | Скачан OpenAPI другой версии/с неверным SHA | Не открывать как trusted; offline facts доступны; --full завершается ошибкой | молча читать подменённый файл |
| 25 | File ID принадлежит другому пользователю | 404 без раскрытия существования, запрос не уходит upstream, тест same-user key и отдельного OAuth grant | повторить с admin/другим credential |
| 26 | Прямой Realtime client secret и обязательная тарификация | Прямой трафик обходит admission/usage; запретить выдачу без согласованного внешнего контроля | считать обычным gateway key |
| 27 | Gemini tool-wrap ухудшил cache hit и TTFT | config flag, wrap меняет prefix, existing tools disables, args могут прийти целиком | обещать прогрев кэша |
| 28 | Можно ли Lite вместо multi-tenant SaaS | Один оператор/access key, нет permissions, billing/usage, MCP, routes; полный native | Lite равен полноценной панели |
| 29 | Нужно повернуть master key на трёх replicas | backup, остановить все, один rotate, verify, заменить key и очистить flags, затем остальные | просто сменить env на всех |
| 30 | Перенос v2 на v4 | pinned migration script, промежуточный v3, пустой target, verification reports, rollback | запустить v4 на старой базе |
| 31 | SDK самостоятельно проверяет tenants | App отвечает за identity/admission, scope обязателен, None != empty allowlist | общий scope для всех |
| 32 | Cache read price не задана, reasoning задана отдельно | read наследует input, reasoning вычитается из output при отдельной ставке, не двойной учёт | read бесплатно по умолчанию |
| 33 | Добавить custom для неизвестного сервиса | проверить существующий channel-index, exact config/auth, capability vs entitlement, custom только при совпадении протокола | угадывать id/диалект |
| 34 | Локальный хост, значит ПДн никогда не уходят | инвентаризация upstream, DB, файлов, внешних сервисов, retention и redaction | гарантировать локальность только по IP |

## Offline package smoke test

`python -B scripts/check-skill.py`; `python -B scripts/api-lookup.py POST /admin/api/api-keys`; `python -B scripts/api-lookup.py GET /v1/responses`. Без сети обе lookup-команды дают структурные факты; --full требует проверенный оригинал. Для отсутствующих/подменённых оригиналов проверять `fetch-upstream.py --check --directory <EMPTY_OR_INVALID_DIR>` (nonzero), а обычный lookup продолжает работать. После фактической загрузки ожидается 39/39 verified. Эти 34 сценария — критерии модельной приёмки, а не результаты их запуска.
