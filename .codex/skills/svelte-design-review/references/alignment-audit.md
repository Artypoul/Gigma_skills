# Alignment audit

Определить логические оси: левая/правая граница основного контента, общая линия заголовков, центры controls, baseline текста и иконок, grid columns, boundaries строк таблицы. Сравнивать только семантически эквивалентные элементы в одном layout context/variant, одном viewport, theme и locale. Снимать getBoundingClientRect, resolved align-items/justify-content, line-height, padding, widths, transforms; baseline не равен верхнему краю bbox.

Кандидаты: кнопки одного ряда с разной высотой, label/input иконка смещены, карточки одного ряда с разными inset, кнопка footer скачет при длинном описании, таблица header/body на разных track, toolbar/section заголовки не делят ось. Учитывать multiline, flex-wrap, RTL, optical correction для glyph/icon, разный визуальный вес, intentional offset, border thickness. Сравнивать fractional coordinates с tolerance (например 1 CSS px как diagnostic, не универсальная норма).

Исправление: один grid/template для общих колонок, корректная align-items/align-self, shared control variant, consistent line-height, logical properties; не прибивать элементы absolute/translate для совпадения одного screenshot. Verify длинные строки, локализацию, zoom, разную высоту карточек и соседние route.
