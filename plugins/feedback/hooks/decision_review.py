"""Short-lived proposal evidence. No command, prompt, or evidence text is persisted."""
from hashlib import sha256
import re
import unicodedata


def normalized(value):
    return unicodedata.normalize("NFKC", value).casefold().replace("ё", "е")


BINDING = re.compile(r'привяз|заши[вт]|хард[ -]?код|фиксир\w*|по умолчанию|hard[ -]?cod|'
                     r'\bdefault\b|\b(?:fixed|mandatory) dependenc')
FIXED = re.compile(r'\bdefault\b|default_|_default\b|\b(?:fallback|fixed|hard[ -]?cod\w*)\b|'
                   r'по умолчанию|привяз\w*|\b(?:обязательн\w*|требовать|потребовать|mandatory|required?)\b|\bотдельн\w* (?:маршрут|обработ\w+)|'
                   r'\b(?:зашить|закрепить|зафиксировать)\b')
REMOVAL = re.compile(r'^(?:удалить|убрать|разобрать|проверить|исследовать|отказаться от|'
                     r'не (?:использовать|делать|сохранять|оставлять)|remove|drop|inspect|review|'
                     r'do not (?:use|keep|retain))\b')
RETAIN = re.compile(r'\b(?:но|затем|сохранить|оставить|добавить|вернуть|but|then|keep|retain|add|restore)\b')


def fixed_names(decision):
    """Match the target of a binding, not its surrounding tool or project names."""
    if not BINDING.search(normalized(decision)):
        return set()
    target = re.split(r'\s+(?:к|ко|to)\s+', decision, flags=re.I)[-1]
    names = set(re.findall(r'\x60([^\x60\s]+)\x60', target))
    for match in re.finditer(r'(?<![\w-])[A-ZА-ЯЁ][\w-]*', target):
        name = match.group()
        if match.start() == 0 and target == decision:
            continue
        if len(name) > 2 and (target != decision or not name.isupper()):
            names.add(name)
    return {normalized(name) for name in names}


LITERAL_FALLBACK = re.compile(
    r'(?:\.get\s*\([^,\n)]+,\s*|\b(?:or|else)\s+|\?\?\s*|\b(?:route|path)\s*\(\s*|'
    r'\bdefault\w*\s*[:=]\s*)(?:["\x27][^"\x27]|[a-z]\w*_[a-z]\w*)')


def statements(lines):
    """Emit only changed expressions. Context can supply a split call's opening or closing lines."""
    group = []
    depth, changed = 0, False
    for item in lines:
        if item is None:  # Hunk boundary.
            if changed:
                yield '\n'.join(group)
            group, depth, changed = [], 0, False
            continue
        raw, added = item if isinstance(item, tuple) else (item, True)
        if not group and not re.search(r'(?:\.get|\broute|\bpath)\s*\(', raw, re.I):
            if added:
                yield raw
            continue
        group.append(raw)
        changed |= added
        depth += raw.count('(') - raw.count(')')
        if depth <= 0:
            if changed:
                yield '\n'.join(group)
            group, depth, changed = [], 0, False
    if changed:
        yield '\n'.join(group)


def statement_id(text):
    return sha256(text.replace('\r\n', '\n').strip().encode()).digest()


def assess_lines(rule, lines, *, proposal):
    """Return None for a direct conflict, or the ambiguous lines requiring a prior assessment."""
    disclosures = set()
    decision = rule['decision']
    rejected = normalized(decision).strip(' .')
    names = fixed_names(decision)
    # A generic prohibition can apply to a new name. Derive the object from
    # the rule itself; do not treat unrelated defaults as a project-wide ban.
    generic = BINDING.search(rejected) or re.search(r'\bобязательн\w*', rejected)
    objects = re.findall(r'\b(?:конкретн|отдельн)\w+\s+([а-я]{4})', rejected) if generic else []
    for raw in statements(lines):
        line = normalized(" ".join(part.strip() for part in raw.splitlines()))
        if not line or (not proposal and line.startswith(('#', '//', '/*', '* '))):
            continue
        if proposal:
            if line.strip(' .') == rejected:
                return None
            if REMOVAL.search(line) and not RETAIN.search(line) and not re.search(r'[;,]|\.\s', line):
                continue
            if FIXED.search(line) and any(re.search(r'\b' + stem, line) for stem in objects):
                return None
        ambiguous = bool(objects and LITERAL_FALLBACK.search(line))
        for name in names:
            if not re.search(r'(?<![^\W_])' + re.escape(name) + r'(?![^\W_])', line):
                continue
            if (FIXED.search(line) or LITERAL_FALLBACK.search(line)
                    or re.search(r'(?:/|\.get\s*\(|\broute\s*\(|\bcase\s+|\breturn\s+|\bor\s+|\?\?)', line)):
                return None
            if re.search(r'[=:]', line):
                ambiguous = True
        if ambiguous:
            # Hash the exact text. Case, quotes and spelling may change its effect.
            disclosures.add(statement_id(raw))
    return frozenset(disclosures)


def evidence_ok(evidence, ids, disclosures):
    if not isinstance(evidence, dict) or set(evidence) != set(ids):
        return False
    facts = set()
    for key, item in evidence.items():
        required = {'finding', 'fact', 'reason'}
        if key in disclosures:
            required.add('targets')
            paths = item.get('targets') if isinstance(item, dict) else None
            if (not isinstance(paths, list) or not paths
                    or any(type(pair) is not dict or set(pair) != {'path', 'statement'}
                           or any(type(x) is not str or not x.strip() for x in pair.values()) for pair in paths)):
                return False
            if {statement_id(pair['statement']) for pair in paths} != disclosures[key][1]:
                return False
        if (type(item) is not dict or set(item) != required
                or item['finding'] not in ('satisfied', 'unrelated')
                or any(type(item[k]) is not str or not item[k].strip() for k in ('fact', 'reason'))):
            return False
        fact, reason = (' '.join(normalized(item[k]).split()) for k in ('fact', 'reason'))
        if fact == reason or (fact, reason) in facts:
            return False
        facts.add((fact, reason))
    return True


def references_ok(refs, expected):
    return (bool(expected) and type(refs) is dict and set(refs) == set(expected)
            and all(type(text) is str and text.strip() for text in refs.values()))
