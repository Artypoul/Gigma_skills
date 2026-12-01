# Layout audit

Инвентаризация: app shell (+layout), header/sidebar/nav/main/footer, page container, reusable grids/cards/forms/tables, nested scroll roots, portals. Определить ожидаемое поведение каждого container: intrinsic/flexible/fixed/max-width, layout axis, wrapping, sticky/fixed, safe-area. Найти владеющий стилями компонент и всех его потребителей.

| Проверка | Доказательство | Типичное исправление после подтверждения |
|---|---|---|
| Горизонтальный page overflow | scrollWidth vs clientWidth у root, bbox и clipping ancestors | правильный sizing ancestor, min-width:0 у flex/grid item, wrap длинного текста, корректный max-width; не скрывать root overflow |
| Grid columns | resolved gridTemplateColumns, gaps, track min/max, auto-fit/fill | minmax(0,1fr) или ограничение по контенту, breakpoint по реальной ширине |
| Flex | flexDirection, flexWrap, shrink/grow/basis, min/max, align | исправить shrink/constraints, не компенсировать фиксированной шириной |
| Header/sidebar/main | bbox, scroll roots, sticky offsets, overlay positions | один владелец размеров shell, нормальный scroll container, корректный stacking context |
| Tables and lists | width, visible headers, intentional scroll, empty/long values | ограниченный container, доступный horizontal scrolling, sticky controls по требованиям |
| Modal/menu/popover | bounding rect, viewport and ancestors, focus, z-index | portal/positioning, collision handling, no clipped actionable controls |
| Height | min-height, viewport units, content, keyboard and safe-area | dvh/svh там, где поддерживается, min-height:0 и scroll ownership |

Проверяй layout при отсутствии/избытке данных, разной ширине sidebar, текстовых переносах, вертикальном и горизонтальном scroll, zoom. Overflow внутри carousel/table может быть намеренным. Абсолютное пересечение badge/icon/overlay и отрицательный offset могут быть задуманы. Не выносить verdict без контекста и screenshot. Bbox — border box; padding/margin/gap из computed style, фактическое расстояние измеряется по двум краям, transform учитывается отдельно.
