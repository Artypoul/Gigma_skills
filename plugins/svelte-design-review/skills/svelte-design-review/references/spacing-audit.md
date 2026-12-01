# Spacing audit

1. Найти tokens: CSS custom properties, Tailwind theme/config, design system, variants, reset. Составить таблицу фактических разрешённых размеров и семантических назначений (inset, inline gap, stack, section). Если шкалы нет, сначала собрать распределение, не навязывать кратность 4/8.
2. Измерить computed padding/margin/row-gap/column-gap, размеры и расстояния между sibling bbox, включая реальные container edges. Сохранять единицы, viewport, state, root font-size и tolerance. Auto/percentage/flex distribution, border-box, collapsed margins и subpixel rounding не считать ошибкой сами по себе.
3. Группировать сопоставимые элементы одного варианта/контекста. Проверять вертикальный ритм, отношения близких/далёких блоков, консистентность inset карточек/форм, gap label-input/hint, расстояние до action. Проверять horizontal и vertical отдельно.
4. Найти outlier: expected token или фактический повторяющийся интервал vs observed. Подтвердить глазами, проверить исключения (optical alignment, compact/dense variants, responsive tokens, separators). Статистика не заменяет смысл.
5. Исправлять источник токена или компонентный API, а не добавлять spacer, random margin, translate/scale. Не менять token globally без impact map. Согласовать вариант, если разная плотность намеренна. Перепроверить всех потребителей.

Формат evidence: route/state/width; parent selector; item A/B selector; expected gap (token/source), observed bounding gap, delta/tolerance; screenshot; root cause file:line; fix and check. scripts/spacing-check.mjs с --tokens даёт только кандидаты, вычисленные CSS значения без эталона не имеют статуса дефекта.
