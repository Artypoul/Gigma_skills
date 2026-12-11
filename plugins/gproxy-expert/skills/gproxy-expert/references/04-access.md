# Доступ, ключи, tenants и OAuth

Источники: [users and keys](https://gproxy.leenhawk.com/ru/guides/users-and-keys), [permissions](https://gproxy.leenhawk.com/ru/guides/permissions), [CLI clients](https://gproxy.leenhawk.com/ru/guides/cli-clients).

## Сущности и границы

Instance admin, обычный user, org/team member и scoped admin имеют разные возможности. Обычный пользователь может существовать без пароля и работать выданным gateway key. У ключа — собственный userId, опциональные org/team IDs, expiry, enabled, management, retainSecret. Привязка хранится в ключе, не в произвольных клиентских заголовках. Scoped admin ограничен выбранной областью. Для модельного вызова применяй key с management=false. Сохранение полного секрета — opt-in, не включать без необходимости; потерянный несохранённый ключ не восстановить.

Вызовы передают один из заголовков `Authorization: Bearer …`, `x-api-key`, `x-goog-api-key`. Если несколько, Authorization приоритетнее. API управления требует отдельно разрешённого management access, недостаточно принадлежности ключа администратору.

## Permission и доступность credential

Для обычного пользователя deny-by-default. Правила сопоставляются с провайдером, model glob, operation и субъектом user/key. Если оба субъектных поля пусты, правило глобально; если оба заполнены, нужно их совместное совпадение. Больший priority важнее; равенство разрешается ID, поэтому не создавай противоречивые правила с одинаковым приоритетом. Instance admin не подходит для проверки запретов, он обходит model permissions. Видимость credential — дополнительный фильтр: permission не создаёт доступ к чужим аккаунтам. Team может использовать credentials родительской org согласно правилам привязки; это не равнозначно списанию её бюджета.

Для проверки tenant изоляции создай пару независимых тестовых субъектов и тестируй список моделей, генерацию, доступ к административным маршрутам и отрицательные случаи. Удаление membership отключает связанные ключи; проверяй эффект на всех экземплярах.

## Две независимые OAuth-задачи

1. GPROXY как OAuth-клиент upstream: импорт/вход владельца credentials; панель хранит и обслуживает upstream авторизацию.
2. GPROXY как OAuth issuer для клиента: зарегистрированный public client, точные redirect URI, PKCE S256 (plain не допускается), state (клиент проверяет), scopes. Discovery `/v1/.well-known/oauth-authorization-server`, authorize `/v1/oauth/authorize`, token `/v1/oauth/token`, revoke `/v1/oauth/revoke`. Не смешивать с внешним IdP и пользовательским bootstrap.

Authorization code/refresh tokens одноразовые; повторное использование может отозвать семейство. При неоднозначном refresh response не выполнять бесконтрольные повторы; предусмотреть повторный login и сериализацию refresh по сессии. Пользовательский OAuth token имеет scopes `gproxy:<operation>`; обычные разрешения также действуют. `oauth.cli_client_ids` расширяет допустимый набор операций, но не отменяет scope. OAuth-токен не даёт право создавать/ротировать/раскрывать обычные ключи. Для management используйте отдельное серверное полномочие.

## Ротация / отзыв

`POST /admin/api/api-keys/{id}/rotate` немедленно заменяет значение на записавшем экземпляре. Для rolling switch — новый ключ, обновление клиентов, проверка, отключение старого. При multi-instance действует распространение конфигурации: мгновенность в кластере не гарантирована, нужен тест. Не извлекай секреты ради диагностики.
