#!/usr/bin/env python3
"""Store global and project feedback notes and regenerate their indexes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

NAME = re.compile(r'^[a-z0-9]+(?:[-_][a-z0-9]+)*$')


def profile_home():
    """Some Windows MCP hosts strip both USERPROFILE and HOMEDRIVE/HOMEPATH."""
    try:
        home = Path.home()
    except RuntimeError:
        if os.name != 'nt':
            raise
        import ctypes

        # CSIDL_PROFILE, current process user, no folder creation.
        buffer = ctypes.create_unicode_buffer(260)
        if ctypes.WinDLL('shell32').SHGetFolderPathW(None, 0x0028, None, 0, buffer) != 0:
            raise RuntimeError('Windows profile unavailable. Set an absolute CODEX_HOME.')
        home = Path(buffer.value)
    if not home.is_absolute():
        raise ValueError('User profile must be an absolute path')
    return home


def feedback_root():
    for key in ('CODEX_FEEDBACK_HOME', 'CODEX_HOME'):
        override = os.environ.get(key)
        if override:
            path = Path(override)
            if not path.is_absolute():
                raise ValueError(f'{key} must be an absolute path')
            return path if key == 'CODEX_FEEDBACK_HOME' else path / 'feedback'
    return profile_home() / '.codex' / 'feedback'


def global_dir():
    return feedback_root() / 'global'


def find_git(project):
    cwd = Path.cwd().resolve()
    name = 'git.exe' if os.name == 'nt' else 'git'
    for entry in os.environ.get('PATH', '').split(os.pathsep):
        directory = Path(entry)
        if not entry or not directory.is_absolute():
            continue
        directory = directory.resolve()
        if directory == cwd or directory == project:
            continue
        candidate = directory / name
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise FileNotFoundError('git not found on absolute PATH')


def project_dir(cwd):
    path = Path(cwd).resolve(strict=True)
    if not path.is_dir():
        raise ValueError('cwd must be a directory')
    git_env = {key: value for key, value in os.environ.items() if key.upper() not in {'GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE'}}
    git_env['LC_ALL'] = 'C'
    result = subprocess.run(
        [find_git(path), '-C', str(path), 'rev-parse', '--path-format=absolute', '--git-common-dir'],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding='utf-8', env=git_env, timeout=15,
    )
    if result.returncode != 0 and 'not a git repository' not in result.stderr.lower():
        raise RuntimeError('git could not determine project identity: ' + result.stderr.strip())
    identity = Path(result.stdout.strip()).resolve() if result.returncode == 0 else path
    key = hashlib.sha256(os.path.normcase(str(identity)).encode('utf-8')).hexdigest()
    return feedback_root() / 'projects' / key


def atomic(path, content):
    fd, temporary = tempfile.mkstemp(prefix='.feedback-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def parse(path):
    text = path.read_text(encoding='utf-8')
    header, separator, _ = text.removeprefix('---\n').partition('\n---\n')
    lines = header.split('\n')
    if not text.startswith('---\n') or not separator or len(lines) not in (3, 4):
        raise ValueError(f'Invalid note: {path.name}')
    fields = {}
    for line in lines:
        key, value = line.split(': ', 1)
        fields[key] = json.loads(value)
    if fields.get('name') != path.stem or fields.get('type') != 'feedback' or not isinstance(fields.get('description'), str):
        raise ValueError(f'Invalid metadata: {path.name}')
    if len(lines) == 4:
        rejection = fields.get('rejection')
        if (not isinstance(rejection, dict) or set(rejection) != {'decision', 'when', 'alternative', 'why'}
                or not all(isinstance(rejection[key], str) for key in ('decision', 'when'))
                or not all(rejection[key] is None or isinstance(rejection[key], str) for key in ('alternative', 'why'))):
            raise ValueError(f'Invalid rejection metadata: {path.name}')
    return fields, text


def notes(directory):
    return [(p, *parse(p)) for p in sorted(directory.glob('*.md')) if p.name != 'MEMORY.md']


def index_text(entries):
    lines = ['# Feedback index', '']
    for path, fields, _ in entries:
        description = ' '.join(fields['description'].split()).replace('[', '\\[').replace(']', '\\]')
        lines.append(f'- [{path.stem}]({path.name}) — {description}')
    return '\n'.join(lines) + '\n'


def rebuild(directory):
    entries = notes(directory)
    atomic(directory / 'MEMORY.md', index_text(entries))
    return entries


def required(value):
    if not value.strip() or len(value.splitlines()) != 1 or any(c in value for c in '\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029'):
        raise ValueError('Fields must be nonempty single lines')
    return value.strip()


def note_text(name, description, rule, when, why, rejection=None):
    metadata = {'name': name, 'description': description, 'type': 'feedback'}
    if rejection is not None:
        metadata['rejection'] = rejection
    content = '---\n' + ''.join(f'{key}: {json.dumps(value, ensure_ascii=False)}\n' for key, value in metadata.items()) + '---\n'
    content += rule + '\n'
    if why:
        content += 'Почему: ' + why + '\n'
    return content + 'Когда применять: ' + when + '\n'


def reject(directory, marker, entries, args):
    identity = json.dumps([args.decision, args.when], ensure_ascii=False).encode('utf-8')
    name = 'rejected-' + hashlib.sha256(identity).hexdigest()
    path = directory / (name + '.md')
    rejection = {'decision': args.decision, 'when': args.when,
                 'alternative': args.alternative, 'why': args.why}
    previous = None
    for existing, fields, content in entries:
        if existing != path:
            continue
        recorded = fields.get('rejection')
        if recorded is None or recorded['decision'] != args.decision or recorded['when'] != args.when:
            raise ValueError(f'Rejection name {name} belongs to another note')
        for option in ('alternative', 'why'):
            if rejection[option] is None:
                rejection[option] = recorded[option]
        previous = content
        break
    rule = 'Не предлагать: ' + args.decision
    if rejection['alternative']:
        rule += ' Вместо этого: ' + rejection['alternative']
    description = f'Отклонено: {args.decision} — когда применять: {args.when}'
    content = note_text(name, description, rule, args.when, rejection['why'], rejection)
    if content != previous:
        atomic(marker, 'pending\n')
        atomic(path, content)
        rebuild(directory)
        marker.unlink()
    return {'name': name, 'rule': rule}


def check_pending(marker):
    if marker.exists():
        raise RuntimeError('Interrupted mutation; run a write operation to recover the index')


class _CommandArgumentParser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        kwargs['add_help'] = False
        super().__init__(*args, **kwargs)

    def error(self, message):
        raise ValueError(message)


def _make_parser(parser_type):
    parser = parser_type(description=__doc__)
    subs = parser.add_subparsers(dest='command', required=True)
    for command in ('index', 'read', 'save', 'forget', 'reject'):
        sub = subs.add_parser(command)
        sub.add_argument('--cwd', required=True)
        sub.add_argument('--scope', choices=('global', 'project'), default='project')
        if command in ('read', 'save', 'forget'):
            sub.add_argument('--name', required=True)
        if command == 'save':
            for field in ('description', 'rule', 'when'):
                sub.add_argument('--' + field, required=True)
            sub.add_argument('--why')
        if command == 'reject':
            sub.add_argument('--decision', required=True)
            sub.add_argument('--when', required=True)
            sub.add_argument('--why')
            sub.add_argument('--alternative')
    return parser


def directory_for_scope(cwd, scope):
    return global_dir() if scope == 'global' else project_dir(cwd)


def validate_name(name):
    if not NAME.fullmatch(name) or name.lower() == 'memory':
        raise ValueError('Name must be a lowercase ASCII slug; memory is reserved')


def read_in_scope(cwd, scope, name=None):
    if name is not None:
        validate_name(name)
    directory = directory_for_scope(cwd, scope)
    marker = directory / '.pending'
    check_pending(marker)
    if name is None:
        index = directory / 'MEMORY.md'
        content = index.read_text(encoding='utf-8') if index.exists() else '# Feedback index\n\n'
    else:
        content = parse(directory / (name + '.md'))[1]
    check_pending(marker)
    return directory, content


def _execute(args):
    if args.command in ('index', 'read'):
        _, content = read_in_scope(args.cwd, args.scope, getattr(args, 'name', None))
        return content
    if hasattr(args, 'name'):
        validate_name(args.name)
    if args.command in ('save', 'reject'):
        for field in ('description', 'rule', 'decision', 'when', 'why', 'alternative'):
            value = getattr(args, field, None)
            if value is not None:
                setattr(args, field, required(value))
    directory = directory_for_scope(args.cwd, args.scope)
    path = directory / (getattr(args, 'name', '') + '.md')
    marker = directory / '.pending'
    directory.mkdir(parents=True, exist_ok=True)
    lock = (directory / '.lock').open('a+b')
    deadline = time.monotonic() + 10
    while True:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except OSError:
            if time.monotonic() >= deadline:
                lock.close()
                raise RuntimeError('Feedback lock busy')
            time.sleep(.05)
    try:
        if marker.exists():
            rebuild(directory)
            marker.unlink()
        entries = notes(directory)
        if args.command == 'reject':
            result = reject(directory, marker, entries, args)
            return json.dumps(result, ensure_ascii=False) + '\n'
        if args.command == 'forget' and not path.exists():
            return f'Already absent: {args.name}\n'
        atomic(marker, 'pending\n')
        if args.command == 'forget':
            path.unlink()
            rebuild(directory)
            result = f'Forgot {args.name}\n'
        else:
            for existing, _, content in entries:
                body = content.split('\n---\n', 1)[1]
                if existing != path and body.splitlines()[0].strip().casefold() == args.rule.casefold() and ('Когда применять: ' + args.when).casefold() in body.casefold().splitlines():
                    marker.unlink()
                    if path.exists():
                        raise ValueError(f'Rule already stored as {existing.stem}; resolve the existing topic before updating {args.name}')
                    return f'Already stored as {existing.stem}\n'
            content = note_text(args.name, args.description, args.rule, args.when, args.why)
            atomic(path, content)
            rebuild(directory)
            result = f'Saved {args.name}\n'
        marker.unlink()
        return result
    finally:
        lock.close()


def run_command(argv):
    """Run a feedback command and return its output without writing process streams."""
    return _execute(_make_parser(_CommandArgumentParser).parse_args(argv))


def main():
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
    sys.stdout.write(_execute(_make_parser(argparse.ArgumentParser).parse_args()))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        print(f'feedback: {error}', file=sys.stderr)
        sys.exit(1)
