# Design Review — скилл для Claude Code

> Превращает Claude Code в дизайн-ревьюера, который **видит** страницу, а не угадывает её по коду.

Скилл для [Claude Code](https://claude.com/claude-code), который открывает HTML-файл или URL в реальном браузере через [Playwright MCP](https://github.com/microsoft/playwright-mcp), делает скриншоты в desktop / tablet / mobile, анализирует типографику, контраст, ритм, отступы, иерархию, цвет и выравнивание по структурированному чек-листу — и предлагает (или сразу применяет) конкретные правки.

## Зачем это нужно

Обычный AI-фидбек по дизайну — обтекаемый: *«усильте иерархию», «добавьте воздуха»* — потому что модель страницу не *видит*, она читает код и угадывает. Этот скилл навязывает визуальный этап:

1. Открывает страницу в реальном headless-браузере
2. Снимает скриншоты в трёх ширинах
3. **Смотрит на пиксели** через мультимодальное зрение Claude
4. Проходит по структурированному чек-листу
5. Выдаёт конкретные находки с готовыми CSS-фиксами

Итог — фидбек уровня сеньор-дизайнера, а не автокомплита.

## Зависимости

Нужен **Playwright MCP**, установленный и подключённый к Claude Code:

```bash
claude mcp add playwright -- npx -y @playwright/mcp@latest
```

Проверь через `/mcp` внутри Claude Code — должен быть в списке `playwright`.

## Установка

### Вариант 1 — однострочник (рекомендуется)

Русская версия:

```bash
mkdir -p ~/.claude/skills/design-review
curl -fsSL https://raw.githubusercontent.com/AslanMazhidov/design-review-skill/main/SKILL.ru.md \
  -o ~/.claude/skills/design-review/SKILL.md
```

Английская версия:

```bash
mkdir -p ~/.claude/skills/design-review
curl -fsSL https://raw.githubusercontent.com/AslanMazhidov/design-review-skill/main/SKILL.md \
  -o ~/.claude/skills/design-review/SKILL.md
```

### Вариант 2 — вручную

1. Клонируй репо:
   ```bash
   git clone https://github.com/AslanMazhidov/design-review-skill.git
   ```
2. Скопируй `SKILL.ru.md` (или `SKILL.md`) в `~/.claude/skills/design-review/SKILL.md`

### Проверка

Запусти новую сессию Claude Code. Скилл должен появиться в списке активных под именем `design-review`.

## Использование

Внутри Claude Code просто скажи:

> Отревьюй дизайн `./index.html`

или явно:

> /design-review

Claude:

1. Откроет страницу в headless-браузере
2. Сделает скриншоты в 1440 × 900, 768 × 1024, 375 × 812
3. Посмотрит на скриншоты
4. Пройдёт по структурированному ревью — типографика → цвет → ритм → композиция → адаптив → полировка
5. Выдаст отчёт с конкретными находками и готовыми CSS-фиксами
6. Предложит применить их прямо сейчас и перезапустит ревью, чтобы убедиться, что стало лучше

## Что ты получаешь

```
## Design Review: index.html

### Что хорошо
- Сильная иерархия в hero: h1 72 px, lead 22 px, body 18 px.
- Консистентная 8-пиксельная шкала отступов по всем секциям.

### Критические проблемы (исправить)
1. **Карточки тарифов — маленькие тач-таргеты на mobile**
   Почему: CTA-кнопки 36 × 36 px; минимум по accessibility — 44 × 44 px.
   Как фиксить:
   ```css
   .pricing-card__cta { min-height: 48px; padding: 12px 24px; }
   ```

2. **Контраст в футере не проходит WCAG AA**
   Почему: #888 на #fff даёт 3.1:1; нужно ≥ 4.5:1 для body.
   Как фиксить: подними серый до `#595959` (4.6:1) или темнее.

### Желательные улучшения
1. Уменьши line-height в hero с 1.3 до 1.1 — будет крепче читаться.
2. ...

### Скриншоты
- Desktop: .design-review/desktop.png
- Tablet: .design-review/tablet.png
- Mobile: .design-review/mobile.png
```

## Языки

- 🇬🇧 [SKILL.md](SKILL.md) — English
- 🇷🇺 [SKILL.ru.md](SKILL.ru.md) — русский (оригинал)

## Лицензия

[MIT](LICENSE) — свободно используй, меняй, распространяй.

## Автор

Аслан Мажидов · [github.com/AslanMazhidov](https://github.com/AslanMazhidov)

Если скилл оказался полезен — поставь ⭐ на репо, это мотивирует развивать его дальше.
