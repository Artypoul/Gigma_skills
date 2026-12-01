# Typography audit

Сначала установить approved type scale и font family/fallback, доступность реальных шрифтов (document.fonts.ready, сетевые/console ошибки). Снимать computed font-family, font-size, line-height, font-weight, letter-spacing, width, text wrapping и overflow для roles. Учитывать locale и fallback Cyrillic; не менять текст/смысл для решения layout без разрешения.

Проверки: заголовки и уровни не перепутаны, body/labels/hints различимы, length of line соответствует типу контента, длинные названия/числа/URL не ломают layout; ellipsis только с доступным полным значением, line-clamp не скрывает обязательную информацию; tabular numerals в сравниваемых числовых колонках по необходимости. Проверить zoom 200% и reflow, ОС и системные шрифты; font contrast на фактическом фоне, не на предположении. Проверить текстовые controls и focus.

Исправление: tokens/type scale, consistent font fallbacks, правильный line-height и max inline size, overflow-wrap где нужен, semantic headings. Не уменьшаем font-size, чтобы спрятать нарушение layout. Используем Impeccable typeset/foundations, Vercel Guidelines, UXUI dimensions. Не заявлять WCAG соответствие только по статической проверке.
