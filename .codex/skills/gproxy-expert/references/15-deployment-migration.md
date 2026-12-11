# Варианты поставки, Lite, миграции и восстановление

Источники: [containers](https://gproxy.leenhawk.com/ru/deployment/containers), [lite](https://gproxy.leenhawk.com/ru/deployment/lite), [v2→v3](https://gproxy.leenhawk.com/ru/deployment/v2-to-v3), [v2→v4](https://gproxy.leenhawk.com/ru/deployment/v2-to-v4), [v3→v4](https://gproxy.leenhawk.com/ru/deployment/v3-to-v4), [configuration](https://gproxy.leenhawk.com/ru/reference/configuration). Общая HA-схема — [09-operations.md](09-operations.md).

| Вариант | Назначение и ограничения |
|---|---|
| Native CLI/container | Полный HTTP data/control plane, при наличии console bundle — web UI. Проверить features и версии. |
| Headless | Нативный API без UI bundle; admin API при соответствующей сборке. |
| Application | UI через IPC, HTTP admin endpoints могут отсутствовать; нельзя применять HTTP-инструкцию панели как гарантированный API. |
| Lite | Один оператор, один access key, без multi-tenant identity, model routes, rewrite, budgets, usage/audit, MCP, management API, локального каталога/токенизатора. Для бизнеса с пользователями и подписками выбирается полный шлюз. |

Lite поддерживает upstream HTTP операции, а WebSocket зависит от platform/host (Cloudflare). В Cloudflare, Netlify и Vercel хранение состояния различается; проверять provider/platform docs. По закреплённой версии: Durable Object SQLite, Netlify Blobs, Upstash Redis соответственно. Это одно хранилище состояния на deployment, а не полноценная база бизнес-объектов. Секреты Lite не защищаются master key полного GPROXY; минимизировать доступ к хранилищу. OAuth refresh выполняется в том числе по расписанию и при обращении; manual POST /lite/renew требует access key; Vercel cron GET использует отдельный CRON_SECRET. Не считать расписание гарантией актуальности токенов. Lease/CAS защищают конкурентное обновление, но не превращают его в бесконечно надёжный login.

## Контейнеры и платформы

Использовать проверенный image tag/digest, постоянный data volume, закрытый control plane, защищённый master key. Render/Heroku шаблоны применяют PostgreSQL и platform env; шаблон latest заменить на утверждённую версию в управляемом развертывании. `GPROXY_PLATFORM_ENV=1` включает platform fallback для DSN/PORT; `GPROXY_DSN` приоритетнее. Временный filesystem не подходит для постоянных файлов, токенизаторов и publications — согласовать file_storage и backup. Public HTTPS base URL нужен для callback/публикаций. Proxy headers принимаются только от проверенных доверенных прокси. Общий Redis обязателен для общего admission в нескольких экземплярах.

## Выбор пути обновления

- v3→v4 на существующей БД: остановить все старые процессы, сделать согласованные backup БД, master key и file storage, затем запустить v4 с прежним DSN/data dir и ключом; либо отдельный `gproxy migrate`. `gproxy migrate --status` — read-only, не запускает преобразование.
- v3→v4 в отдельный экземпляр: документированный `gproxy import --from-v3 <PATH>`; предпочесть SQLite snapshot или полный совместимый источник. v3 configuration export даже с секретами не равен БД (в частности, отсутствуют часть прав/лимитов/моделей и password hashes). Проверить admin bootstrap и миграционный отчёт.
- v2→v4: выделенный pinned миграционный скрипт `migrate-v2-to-v4.py` строит v2 snapshot → временную v3 → временную v4 → пустую целевую БД. Проверить точную требуемую v3 версию, исходники/контрольные суммы инструментов и ограничения целевой схемы; не запускать на рабочем DB. DSN через secret env, не аргументы командной строки. Использовать официальный источник и не подменять процедуру простым запуском v4 над v2.
- v2→v3 как отдельная операция: использовать закреплённый v2-to-v3 guide и совместимые инструменты; не смешивать шаги v2/v3/v4. Если оригинал недоступен, остановить миграционный write и продолжить независимое обследование/backup.

Migration evidence: исходная версия, target version, резервная копия и проверка восстановления, число строк, account/key digests (не значения ключей), исторический usage/cost, списки пропущенных объектов и изменённых permissions, live tests обычного ключа. Для v2→v4 дополнительно прочитать snapshot/v3/v4/target verification reports и сравнить целевую БД. Рабочий каталог содержит чувствительные базы и секреты, доступ ограничить и утилизировать по политике хранения. Откат — исходный бинарник с совместимой БД и ключом, восстановление из pre-migration backup. Нельзя запускать две несовместимые версии над одной БД или считать успешный HTTP 200 доказательством сохранности учёта.

## Обновление и служба

`gproxy update --check` проверяет, не устанавливая обновление; `gproxy service status` читает supervisor state. Установка/удаление службы, применение обновления, rollback через panel API — только после разрешения и проверки возможностей host. Не выключайте проверку подписей обновлений. Graceful shutdown может ждать незавершённый stream без собственного таймаута; срок контролирует supervisor. Проверять drain, readiness и сохранность сессий на staging.
