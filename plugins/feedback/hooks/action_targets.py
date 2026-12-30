"""Find Feedback scopes for a bounded set of native Codex tool inputs."""
from dataclasses import dataclass
import ntpath
import os
from pathlib import Path
import re
import stat


_INVALID = 'Invalid action target'
_GITHUB_OWNER = r'[A-Za-z0-9][A-Za-z0-9-]*'
_GITHUB_REPOSITORY_NAME = r'(?!\.{1,2}$)[A-Za-z0-9_.-]+'
_REPOSITORY = re.compile(fr'{_GITHUB_OWNER}/{_GITHUB_REPOSITORY_NAME}')
_REMOTE_ACTIONS = {
    'merge_pull_request': 'merge',
    'enable_auto_merge': 'merge',
    'create_commit': 'commit',
    'update_ref': 'push',
    'push_files': 'push',
    'create_pull_request': 'publish',
    'create_repository': 'publish',
    'fork_repository': 'publish',
    'create_release': 'publish',
    'create_issue': 'publish',
    'add_issue_comment': 'publish',
    'create_issue_comment': 'publish',
    'create_pull_request_review': 'publish',
    'submit_pull_request_review': 'publish',
    'create_or_update_file': 'write',
    'create_file': 'write',
    'update_file': 'write',
    'create_blob': 'write',
    'create_tree': 'write',
    'convert_pull_request_to_draft': 'write',
    'mark_pull_request_ready_for_review': 'write',
    'add_comment_to_issue': 'publish',
    'add_review_to_pr': 'publish',
    'reply_to_review_comment': 'publish',
    'update_issue_comment': 'write',
    'update_review_comment': 'write',
    'delete_file': 'write',
    'create_branch': 'write',
    'update_pull_request': 'write',
    'update_pull_request_branch': 'write',
    'update_issue': 'write',
    'add_issue_assignees': 'write',
    'add_issue_labels': 'write',
    'add_reaction_to_issue_comment': 'write',
    'add_reaction_to_pr': 'write',
    'add_reaction_to_pr_review_comment': 'write',
    'dismiss_pull_request_review': 'write',
    'label_pr': 'write',
    'lock_issue_conversation': 'write',
    'remove_issue_assignees': 'write',
    'remove_issue_label': 'write',
    'remove_pull_request_reviewers': 'write',
    'remove_reaction_from_issue_comment': 'write',
    'remove_reaction_from_pr': 'write',
    'remove_reaction_from_pr_review_comment': 'write',
    'request_pull_request_reviewers': 'publish',
    'rerun_failed_workflow_run_jobs': 'write',
    'rerun_workflow_job': 'write',
    'resolve_review_thread': 'write',
    'unlock_issue_conversation': 'write',
    'unresolve_review_thread': 'write',
}
_GITHUB_ID_ONLY = {
    'dismiss_pull_request_review': 'review_id',
    'resolve_review_thread': 'thread_id',
    'unresolve_review_thread': 'thread_id',
}
_GITHUB_SHORT_REPO_FIELD = {
    'add_comment_to_issue', 'add_reaction_to_issue_comment', 'add_reaction_to_pr',
    'add_reaction_to_pr_review_comment', 'add_review_to_pr', 'remove_reaction_from_issue_comment',
    'remove_reaction_from_pr', 'remove_reaction_from_pr_review_comment', 'reply_to_review_comment',
    'rerun_failed_workflow_run_jobs', 'rerun_workflow_job', 'update_issue_comment', 'update_review_comment',
}
_REMOTE_TOOL = re.compile(r'mcp__(?:github__|codex_apps__github_)([a-z_]+)')
_PATCH_HEADER = re.compile(r'\*\*\* (Update|Add|Delete) File: (.+)')
_SHELL_PREFIX = (
    r'''(?P<space>[ \t\r]+)|(?P<comment>\#[^\n]*)'''
    r'''|(?P<here>@'\r?\n[\s\S]*?\r?\n'@|@"\r?\n[\s\S]*?\r?\n"@)'''
    r'''|(?P<merge>[0-9*]?>&[0-9-]+)|(?P<redirect>&>>?|[0-9*]?>>?)'''
    r'''|(?P<separator>\|\||&&|[;\n|&])'''
)
_SHELL_TOKEN = re.compile(
    _SHELL_PREFIX
    + r'''|(?P<word>(?:'[^']*'|"(?:\\.|[^"\\])*"|\\[ \t](?=[^\s;|<>&])|[^\s'";|<>&])+)|(?P<invalid>.)'''
)
_POSIX_SHELL_TOKEN = re.compile(
    _SHELL_PREFIX
    + r'''|(?P<word>(?:'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\(?:\n|.)|[^\s'";|<>&\\])+)|(?P<invalid>.)'''
)
_POSIX_SHELL = os.name != 'nt'
_POSIX_WORD_PART = re.compile(r"""'[^']*'|"(?:\\[\s\S]|[^"\\])*"|\\(?:\n|.)""")
_WINDOWS_QUOTED_OR_ESCAPE = re.compile(r"""'[^']*'|"(?:\\.|[^"\\])*"|(?P<escape>\\[ \t])""")
_WORD_PART = re.compile(r"""'([^']*)'|"([^"]*)" """.rstrip())
_GIT_STAGES = {'add': 'write', 'commit': 'commit', 'push': 'push', 'merge': 'merge'}
_GIT_REPOSITORY_ENV = {
    'GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE', 'GIT_CEILING_DIRECTORIES',
    'GIT_DISCOVERY_ACROSS_FILESYSTEM', 'GIT_INDEX_FILE', 'GIT_OBJECT_DIRECTORY',
}
_PS_LITERAL_PATH = {'-literalpath', '-pspath', '-lp'}
_PS_PATH = {'-path', '-filepath'} | _PS_LITERAL_PATH
_PS_TARGET = {'-destination', '-dest'}
_PS_VALUE = {
    '-value', '-encoding', '-filter', '-include', '-exclude', '-stream',
    '-name', '-newname', '-itemtype', '-type', '-width', '-inputobject',
    '-erroraction', '-warningaction', '-informationaction', '-errorvariable',
    '-outvariable', '-warningvariable', '-pipelinevariable', '-outbuffer',
}
_PS_FLAGS = {
    '-append', '-force', '-noclobber', '-nonewline', '-passthru', '-recurse',
    '-asbytestream', '-confirm', '-whatif', '-verbose', '-debug',
}
_PS_TRANSFER_ALIASES = {'cp': 'copy-item', 'copy': 'copy-item', 'cpi': 'copy-item',
                        'mv': 'move-item', 'move': 'move-item', 'mi': 'move-item',
                        'ren': 'rename-item', 'rni': 'rename-item'}
_PS_WRITE = {
    'set-content', 'add-content', 'clear-content', 'out-file',
    'remove-item', 'copy-item', 'move-item', 'rename-item', 'new-item',
    'export-csv', 'export-clixml', 'sc', 'ac', 'ni', 'ri', 'del',
    'copy', 'move', 'ren', 'cpi', 'mi', 'rni', 'erase', 'rd',
}
_POSIX_WRITE = {
    'touch', 'mkdir', 'rmdir', 'rm', 'cp', 'mv', 'tee', 'install',
    'truncate', 'chmod', 'chown', 'chgrp', 'ln',
}
_DELETE_COMMANDS = {'rm', 'rmdir', 'remove-item', 'ri', 'del', 'erase', 'rd'}
_PS_NEW_ITEM = {'new-item', 'ni'}
_PS_PATH_LIST_COMMANDS = _PS_NEW_ITEM | _DELETE_COMMANDS | {'set-content', 'add-content', 'clear-content', 'sc', 'ac'}
_PS_PATH_ARRAY = re.compile(r''',(?=(?:[^'"\n]|'[^']*'|"[^"]*")*$)''')


@dataclass(frozen=True)
class _TreeTransfer:
    verb: str
    sources: list[str]
    target: str
    directory_target: bool | None = None
    parents: bool = False
    recursive: bool = True


class RepositoryRequired(ValueError):
    """A recognized GitHub CLI PR write lacks a valid explicit repository."""


def check_git_repository_environment(environment):
    if any(key.upper() in _GIT_REPOSITORY_ENV for key in environment):
        raise ValueError('Git environment overrides repository discovery')


def _literal_path(cwd, raw):
    if not isinstance(raw, str) or not raw or any(ord(char) < 32 for char in raw):
        raise ValueError(_INVALID)
    if os.name == 'nt' and raw.startswith('\\\\?\\'):
        # Strip only the local drive form whose Win32 spelling has identical semantics.
        raw = raw[4:]
        if (not re.match(r'^[A-Za-z]:\\', raw) or '/' in raw or '\\\\' in raw[2:]
                or {'.', '..'}.intersection(raw.split('\\'))):
            raise ValueError(_INVALID)
    if raw.replace('\\', '/').startswith('//') or '://' in raw:
        raise ValueError(_INVALID)
    drive, suffix = ntpath.splitdrive(raw)
    if (drive and (os.name != 'nt' or not suffix.startswith(('/', '\\')))) or (
        os.name == 'nt' and ':' in suffix
    ):
        raise ValueError(_INVALID)
    if os.name == 'nt' and (re.search(r'[?*<>|"]', suffix) or any(
        part.rstrip(' .') != part and part not in {'.', '..'}
        or re.fullmatch(r'(?i:CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])(?:\..*)?', part)
        for part in re.split(r'[/\\]', suffix)
    )):
        raise ValueError(_INVALID)
    path = Path(raw)
    if path.is_absolute():
        return path
    if cwd is None or path.anchor:
        raise ValueError(_INVALID)
    return cwd / path


def _is_link(info):
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _directory(path, *, existing=False):
    """Use metadata only, without following a link or traversing through a file."""
    current = nearest = Path(path.anchor)
    missing = 0
    is_directory = True
    for part in path.parts[1:]:
        if part == '..':
            if not is_directory:
                raise ValueError(_INVALID)
            current = current.parent
            if missing:
                missing -= 1
            else:
                nearest = current
            continue
        if not is_directory:
            raise ValueError(_INVALID)
        current /= part
        try:
            if not missing:
                info = current.lstat()
                if _is_link(info):
                    raise ValueError(_INVALID)
                is_directory = stat.S_ISDIR(info.st_mode)
                if is_directory:
                    nearest = current
                continue
        except FileNotFoundError:
            pass
        except OSError:
            raise ValueError(_INVALID) from None
        missing += 1
    if (existing and (missing or not is_directory)) or not nearest.is_dir():
        raise ValueError(_INVALID)
    return nearest


def _existing_path_info(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    except OSError:
        raise ValueError(_INVALID) from None
    if _is_link(info):
        raise ValueError(_INVALID)
    return info


def _recursive_tree_scopes(path, directory, has_path_scope, *, include_parent=False, copy_source=None):
    """Find nested checkout markers without reading file contents."""
    info = _existing_path_info(path)
    if info is None or not stat.S_ISDIR(info.st_mode):
        return
    try:
        # Match project_dir's canonical spelling, including Windows short names.
        directory = _directory(directory.resolve(strict=True), existing=True)
        if include_parent:
            yield _directory(directory.parent, existing=True)
        pending = [(directory, copy_source)]
        while pending:
            current, source = pending.pop()
            info = current.lstat()
            if _is_link(info) or not stat.S_ISDIR(info.st_mode):
                raise ValueError(_INVALID)
            checkout = False
            bare_markers = set()
            with os.scandir(current) as entries:
                for entry in entries:
                    info = entry.stat(follow_symlinks=False)
                    if _is_link(info):
                        raise ValueError(_INVALID)
                    name = os.path.normcase(entry.name)
                    is_directory = stat.S_ISDIR(info.st_mode)
                    is_file = stat.S_ISREG(info.st_mode)
                    if name == '.git':
                        if not (is_directory or is_file):
                            raise ValueError(_INVALID)
                        checkout = True
                    if ((name == os.path.normcase('HEAD') and is_file)
                            or (name in {'objects', 'refs'} and is_directory)):
                        bare_markers.add(name)
                    if is_directory:
                        counterpart = None if source is None else source / entry.name
                        if counterpart is not None:
                            source_info = _existing_path_info(counterpart)
                            if source_info is None or not stat.S_ISDIR(source_info.st_mode):
                                continue
                        pending.append((current / entry.name, counterpart))
            # The enclosing checkout already accounts for its .git directory.
            if checkout or (os.path.normcase(current.name) != '.git' and (
                len(bare_markers) == 3 or (has_path_scope is not None and has_path_scope(current))
            )):
                yield current
    except OSError:
        raise ValueError(_INVALID) from None


def _repository(value):
    if not isinstance(value, str) or not _REPOSITORY.fullmatch(value):
        raise ValueError(_INVALID)
    return value


def _validate_repository_creation(args):
    optional = {'organization': str, 'private': bool, 'autoInit': bool, 'description': str}
    name = args.get('name')
    if not isinstance(name, str) or not re.fullmatch(_GITHUB_REPOSITORY_NAME, name):
        raise ValueError(_INVALID)
    if any(key != 'name' and (key not in optional or not isinstance(value, optional[key]))
           for key, value in args.items()):
        raise ValueError(_INVALID)
    if 'organization' in args and not re.fullmatch(_GITHUB_OWNER, args['organization']):
        raise ValueError(_INVALID)


def _patch_targets(command, additions=None):
    lines = command.splitlines()
    if not lines or lines[0] != '*** Begin Patch' or lines[-1] != '*** End Patch':
        raise ValueError(_INVALID)
    paths = []
    mode = None
    move_allowed = False
    for line in lines[1:-1]:
        header = _PATCH_HEADER.fullmatch(line)
        if header:
            mode, path = header.groups()
            paths.append(path)
            move_allowed = mode == 'Update'
        elif move_allowed and line.startswith('*** Move to: '):
            paths.append(line.removeprefix('*** Move to: '))
            move_allowed = False
        elif (mode == 'Add' and line.startswith('+')) or (
            mode == 'Update' and (line.startswith(('+', '-', ' ', '@@')) or line in {'', '*** End of File'})
        ):
            if additions is not None and line.startswith(('+', ' ', '@@')):
                # Retain surrounding context only for statements touched by the addition.
                entry = None if line.startswith('@@') else (line[1:], line.startswith('+'))
                additions.setdefault(paths[-1], []).append(entry)
            move_allowed = False
        else:
            raise ValueError(_INVALID)
    if not paths:
        raise ValueError(_INVALID)
    return paths


def _posix_word(raw):
    """Keep shell escapes in a single argument through the path checks."""
    def preserve(part):
        atom = part.group()
        if not atom.startswith("\\") or atom[1:] in {"'", '"'}:
            return atom
        return '' if atom.endswith('\n') else "'" + atom[1:] + "'"

    return _POSIX_WORD_PART.sub(preserve, raw)


def _shell_segments(command):
    """Tokenize simple commands, preserving quoted data and redirection operators."""
    segment = []
    previous = None
    tokenizer = _POSIX_SHELL_TOKEN if _POSIX_SHELL else _SHELL_TOKEN
    for match in tokenizer.finditer(command):
        kind, value = match.lastgroup, match.group()
        if kind in {'space', 'comment'}:
            continue
        if kind == 'separator':
            if segment:
                yield previous, segment
                segment = []
            previous = value
        else:
            if _POSIX_SHELL and kind == 'word':
                value = _posix_word(value)
            if value:
                segment.append((kind, value))
    if segment:
        yield previous, segment


def _argument(raw):
    return _WORD_PART.sub(lambda m: m[1] if m[1] is not None else m[2], raw)


def _path_argument(raw):
    expansion = raw[4:] if os.name == 'nt' and raw.startswith('\\\\?\\') else raw
    single_quoted = re.fullmatch(r"'[^']*'", raw)
    if not single_quoted and re.search(r'[\x60$*?{}\[\]()]|^~|%[^%]+%', expansion):
        raise ValueError(_INVALID)
    if _POSIX_SHELL:
        for part in _POSIX_WORD_PART.finditer(raw):
            atom = part.group()
            if atom in {r"\'", r'\"'} or (atom.startswith('"') and re.search(r'\\["\\$\x60\n\r]', atom)):
                raise ValueError(_INVALID)
    elif any(part.lastgroup == 'escape' for part in _WINDOWS_QUOTED_OR_ESCAPE.finditer(raw)):
        raise ValueError(_INVALID)
    return _argument(raw)


def _windows_literal_arguments(args):
    """Keep a directory's trailing backslash when whitespace separates arguments."""
    for raw in args:
        start = 0
        for part in _WINDOWS_QUOTED_OR_ESCAPE.finditer(raw):
            if part.lastgroup == 'escape':
                yield raw[start:part.start() + 1]
                start = part.end()
        if start < len(raw):
            yield raw[start:]


def _basename(raw):
    return ntpath.basename(_argument(raw)).lower().removesuffix('.exe')


def _ps_list_arguments(args):
    """Keep comma-separated PowerShell path expressions together."""
    groups = []
    for raw in args:
        if groups and (groups[-1].endswith(',') or raw.startswith(',')):
            previous = groups[-1]
            if raw.startswith('-') or (previous.startswith('-') and ':' not in previous):
                raise ValueError(_INVALID)
            groups[-1] += raw
        else:
            groups.append(raw)
    return groups


def _ps_ambiguous_path_quotes(raw):
    previous = None
    for part in _WORD_PART.finditer(raw):
        if previous is not None and previous.end() == part.start() and raw[previous.start()] == raw[part.start()]:
            return True
        previous = part
    return False


def _ps_pattern_path(raw):
    value = _argument(raw)
    return any(char in value for char in '*?[]')


def _ps_source_paths(values, *, literal):
    paths = [part for path in values for part in _PS_PATH_ARRAY.split(path)]
    # PowerShell provider wildcards remain active after shell quotes are removed.
    if any(_ps_ambiguous_path_quotes(path) or (not literal and _ps_pattern_path(path)) for path in paths):
        raise ValueError(_INVALID)
    return paths


def _ps_transfer_paths(verb, source, destination, positional, *, recursive, literal):
    if len(source) > 1 or len(destination) > 1:
        raise ValueError(_INVALID)
    if not source:
        source, positional = positional[:1], positional[1:]
    if not source or len(positional) > 1 or (destination and positional):
        raise ValueError(_INVALID)
    sources = _ps_source_paths(source, literal=literal)
    if verb == 'rename-item' and (not (destination or positional) or len(sources) != 1):
        raise ValueError(_INVALID)
    target = _PS_PATH_ARRAY.split((destination or positional or ['.'])[0])
    if len(target) != 1 or any(path.startswith('-') or not _argument(path).strip() for path in sources + target):
        raise ValueError(_INVALID)
    if _ps_ambiguous_path_quotes(target[0]) or (not destination and _ps_pattern_path(target[0])):
        raise ValueError(_INVALID)
    return _TreeTransfer(verb, sources, target[0], recursive=verb != 'copy-item' or recursive)


def _ps_paths(verb, args, *, recursive_delete=False):
    fields = {}
    positional = []
    transfer = verb in {'copy-item', 'move-item', 'rename-item'}
    new_item = verb in _PS_NEW_ITEM
    path_lists = transfer or verb in _PS_PATH_LIST_COMMANDS
    recursive_transfer = False
    if path_lists:
        if not _POSIX_SHELL:
            args = _windows_literal_arguments(args)
        args = _ps_list_arguments(args)
    args = iter(args)
    for raw in args:
        if not raw.startswith('-'):
            positional.append(raw)
            continue
        key = raw.lower().partition(':')[0]
        if key in _PS_FLAGS:
            recursive_transfer |= key == '-recurse'
            continue
        if key not in _PS_PATH | _PS_TARGET | _PS_VALUE:
            raise ValueError(_INVALID)
        _, colon, value = raw.partition(':')
        path_field = key in _PS_PATH | _PS_TARGET or (verb == 'rename-item' and key == '-newname') or (
            new_item and key == '-name'
        )
        if not colon or (not value and path_lists and path_field):
            value = next(args, None)
        if not value or value.startswith('-') or key in fields:
            raise ValueError(_INVALID)
        fields[key] = value
    source = [value for key, value in fields.items() if key in _PS_PATH]
    literal = bool(_PS_LITERAL_PATH.intersection(fields))
    if path_lists and len(source) > 1:
        raise ValueError(_INVALID)
    if transfer:
        destination = [value for key, value in fields.items() if key in _PS_TARGET]
        if verb == 'rename-item':
            if destination:
                raise ValueError(_INVALID)
            destination = [fields['-newname']] if '-newname' in fields else []
        return _ps_transfer_paths(verb, source, destination, positional, recursive=recursive_transfer, literal=literal)
    if (new_item or verb in _DELETE_COMMANDS | {'clear-content'}) and (
        len(positional) > 1 or (source and positional)
    ):
        raise ValueError(_INVALID)
    if recursive_delete and not (source or positional):
        raise ValueError(_INVALID)
    result = _ps_source_paths(source or positional[:1], literal=literal)
    if new_item:
        name = fields.get('-name')
        if _PS_TARGET.intersection(fields) or (not result and name is None):
            raise ValueError(_INVALID)
        if name is not None:
            if len(_PS_PATH_ARRAY.split(name)) != 1 or _ps_ambiguous_path_quotes(name):
                raise ValueError(_INVALID)
            return [(path, name) for path in result or ['.']]
    return result


def _attached_option_value(raw, prefix):
    if raw.startswith(prefix):
        return raw[len(prefix):]
    if raw[0] in {"'", '"'} and raw.count(raw[0]) == 2 and raw.startswith(raw[0] + prefix):
        return raw[0] + raw[len(prefix) + 1:]
    raise ValueError(_INVALID)


def _transfer_receiver(base, transfer):
    target = _literal_path(base, _path_argument(transfer.target))
    _directory(target)
    target_info = _existing_path_info(target)
    is_directory = target_info is not None and stat.S_ISDIR(target_info.st_mode)
    container = transfer.directory_target
    if container is None:
        container = is_directory or len(transfer.sources) > 1
    if container and target_info is not None and not is_directory:
        raise ValueError(_INVALID)
    return target, container


def _tree_transfer_paths(base, transfer):
    copying = transfer.verb in {'cp', 'copy-item'}
    if transfer.verb != 'rename-item':
        target, container = _transfer_receiver(base, transfer)
        if copying and not transfer.recursive and not container:
            yield target, False, False, None
            return
    sources = []
    for raw in transfer.sources:
        spelling = _path_argument(raw)
        path = _literal_path(base, spelling)
        if copying:
            recursive = False
            known_directory = None
            if transfer.recursive:
                source_directory = _directory(path)
                info = _existing_path_info(path)
                if info is not None and stat.S_ISDIR(info.st_mode):
                    known_directory = source_directory
                recursive = info is None or known_directory is not None
            sources.append((spelling, path, recursive, known_directory))
        else:
            yield path, True, True, None
            sources.append((spelling, path, True, None))

    if transfer.verb == 'rename-item':
        raw_target = _path_argument(transfer.target)
        name = Path(raw_target)
        if name.anchor or len(name.parts) != 1 or name.name in {'', '.', '..'}:
            raise ValueError(_INVALID)
        yield _literal_path(sources[0][1].parent, raw_target), True, True, None
        return

    if container:
        yield target, False, False, None
    for spelling, source, recursive, known_directory in sources:
        affected = target
        normalized = spelling.replace('\\', '/') if os.name == 'nt' else spelling
        contents = transfer.verb == 'cp' and (
            normalized.rstrip('/') == '.' or normalized.rstrip('/').endswith('/.')
        )
        if container:
            if transfer.parents:
                relative = Path(spelling)
                if relative.anchor or '..' in relative.parts:
                    raise ValueError(_INVALID)
                affected /= relative
            elif not contents:
                if source.name in {'', '.', '..'}:
                    raise ValueError(_INVALID)
                affected /= source.name
        yield affected, recursive, not copying and not container, known_directory


def _posix_transfers(verb, args, *, windows_alias=False):
    """Parse GNU transfer options without confusing option values with destinations."""
    short_values = 'tS' + ('mog' if verb == 'install' else '')
    short_flags = 'bTv' + {
        'cp': 'adfiHlLnPpRrsuxZ', 'mv': 'finuZ',
        'ln': 'dFfiLnPrs', 'install': 'cCdDpsZ',
    }[verb]
    long_values = {'--target-directory', '--suffix'} | {
        'cp': {'--no-preserve', '--sparse'}, 'mv': set(), 'ln': set(),
        'install': {'--group', '--mode', '--owner', '--strip-program'},
    }[verb]
    long_flags = {'--backup', '--no-target-directory', '--verbose', '--help', '--version'}
    long_flags.update({
        'cp': ('--archive --attributes-only --copy-contents --force --interactive --link --dereference '
               '--no-clobber --no-dereference --preserve --parents --recursive --reflink --remove-destination '
               '--strip-trailing-slashes --symbolic-link --update --one-file-system --context --debug'),
        'mv': ('--force --interactive --no-clobber --strip-trailing-slashes --update --context '
               '--debug --exchange --no-copy'),
        'ln': '--directory --force --interactive --logical --no-dereference --physical --relative --symbolic',
        'install': '--compare --directory --preserve-timestamps --strip --preserve-context --context --debug',
    }[verb].split())
    paths = []
    destination = None
    no_target_directory = False
    install_directories = False
    recursive_copy = parents = False
    windows_implicit_target = windows_alias
    stop_at_first_path = 'POSIXLY_CORRECT' in os.environ
    args = iter(args)
    for raw in args:
        token = _argument(raw)
        if token == '--':
            if windows_alias and raw != '--':
                raise ValueError(_INVALID)
            paths.extend(args)
            break
        if not token.startswith('-') or token == '-':
            paths.append(raw)
            if stop_at_first_path:
                paths.extend(args)
                break
            continue
        windows_implicit_target = False
        if token.startswith('--'):
            flag, equals, _ = token.partition('=')
            if flag in long_flags:
                if flag in {'--help', '--version'}:
                    return []
                no_target_directory |= flag == '--no-target-directory'
                install_directories |= verb == 'install' and flag == '--directory'
                recursive_copy |= verb == 'cp' and flag in {'--recursive', '--archive'}
                parents |= flag == '--parents'
                continue
            if flag not in long_values:
                raise ValueError(_INVALID)
            prefix = flag + equals
            value_attached = bool(equals)
        else:
            for index, letter in enumerate(token[1:], 2):
                if letter in short_values:
                    flag = '-' + letter
                    prefix = token[:index]
                    value_attached = index < len(token)
                    break
                if letter not in short_flags:
                    raise ValueError(_INVALID)
                no_target_directory |= letter == 'T'
                install_directories |= verb == 'install' and letter == 'd'
                recursive_copy |= verb == 'cp' and letter in 'arR'
            else:
                continue
        value = _attached_option_value(raw, prefix) if value_attached else next(args, None)
        if value is None:
            raise ValueError(_INVALID)
        if flag in {'-t', '--target-directory'}:
            if destination is not None or not _argument(value):
                raise ValueError(_INVALID)
            destination = value
    if windows_alias and destination is None and not no_target_directory and any(
        len(_PS_PATH_ARRAY.split(raw)) > 1 for raw in paths
    ):
        # A PowerShell array and GNU operands can refer to different files.
        raise ValueError(_INVALID)
    if windows_implicit_target and len(paths) == 1:
        return _TreeTransfer(_PS_TRANSFER_ALIASES[verb], paths, '.', True, recursive=verb == 'mv')
    if destination is not None:
        if no_target_directory or install_directories or not paths:
            raise ValueError(_INVALID)
        if verb in {'cp', 'mv'}:
            return _TreeTransfer(verb, paths, destination, True, parents, verb == 'mv' or recursive_copy)
        return [destination]
    if install_directories:
        if no_target_directory or not paths:
            raise ValueError(_INVALID)
        return paths
    if verb == 'ln' and len(paths) == 1:
        if no_target_directory:
            raise ValueError(_INVALID)
        return ['.']
    if verb in {'cp', 'mv'} and len(paths) >= 2:
        directory_target = True if len(paths) > 2 or parents else None
        if no_target_directory:
            if directory_target:
                raise ValueError(_INVALID)
            directory_target = False
        return _TreeTransfer(verb, paths[:-1], paths[-1], directory_target, parents,
                             verb == 'mv' or recursive_copy)
    return paths if verb == 'mv' else paths[-1:]


def _posix_permission_paths(verb, args):
    short_flags = 'cfvR'
    long_flags = {'--changes', '--silent', '--quiet', '--verbose', '--recursive',
                  '--no-preserve-root', '--preserve-root', '--help', '--version'}
    if verb != 'chmod':
        short_flags += 'hHLP'
        long_flags.update({'--no-dereference', '--dereference'})
    value_flags = {'--reference', '--from'} if verb == 'chown' else {'--reference'}
    mode_clause = r'(?:[ugoa]*(?:[-+=](?:[rwxXst]*|[ugo]))+|[-+=][0-7]+)'
    paths = []
    reference = negative_mode = False
    recursive = False
    stop_at_first_path = 'POSIXLY_CORRECT' in os.environ
    args = iter(args)
    for raw in args:
        token = _argument(raw)
        if token == '--':
            paths.extend(args)
            break
        if not token.startswith('-') or token == '-':
            paths.append(raw)
            if stop_at_first_path:
                paths.extend(args)
                break
        elif token.startswith('--'):
            flag, equals, attached = token.partition('=')
            if flag in value_flags:
                value = attached if equals else next(args, None)
                if value is None:
                    raise ValueError(_INVALID)
                if flag == '--reference':
                    if not _argument(value):
                        raise ValueError(_INVALID)
                    reference = True
            elif equals or flag not in long_flags:
                raise ValueError(_INVALID)
            elif flag in {'--help', '--version'}:
                return [], False
            else:
                recursive |= flag == '--recursive'
        elif verb == 'chmod' and not paths and re.fullmatch(rf'{mode_clause}(?:,{mode_clause})*', token):
            paths.append(raw)
            negative_mode = True
            if stop_at_first_path:
                paths.extend(args)
                break
        elif any(letter not in short_flags for letter in token[1:]):
            raise ValueError(_INVALID)
        else:
            recursive |= 'R' in token
    if reference and negative_mode:
        raise ValueError(_INVALID)
    return (paths if reference else paths[1:]), recursive


def _posix_removal(args):
    paths = []
    recursive = False
    stop_at_first_path = 'POSIXLY_CORRECT' in os.environ
    flags = {'--force', '--interactive', '--one-file-system', '--no-preserve-root',
             '--preserve-root', '--recursive', '--dir', '--verbose', '--help', '--version'}
    args = iter(args)
    for raw in args:
        token = _argument(raw)
        if token == '--':
            paths.extend(args)
            break
        if token in {'--help', '--version'}:
            return [], False
        if token.startswith('--'):
            name, equals, _ = token.partition('=')
            if name not in flags or (equals and name not in {'--interactive', '--preserve-root'}):
                raise ValueError(_INVALID)
            recursive |= name == '--recursive'
        elif token.startswith('-') and token != '-':
            if any(letter not in 'fiIrRdv' for letter in token[1:]):
                raise ValueError(_INVALID)
            recursive |= 'r' in token or 'R' in token
        else:
            paths.append(raw)
            if stop_at_first_path:
                paths.extend(args)
                break
    return paths, recursive


def _posix_paths(verb, args, *, windows_alias=False):
    if verb in {'cp', 'mv', 'ln', 'install'}:
        return _posix_transfers(verb, args, windows_alias=windows_alias)
    paths = []
    value_flags = {'mkdir': {'-m', '--mode'},
                   'touch': {'-r', '-t', '-d', '--date', '--reference'},
                   'truncate': {'-s', '-r', '--size', '--reference'}}
    args = iter(args)
    for arg in args:
        if arg == '--':
            paths.extend(args)
            break
        if arg in value_flags.get(verb, ()):
            if next(args, None) is None:
                raise ValueError(_INVALID)
        elif not arg.startswith('-'):
            paths.append(arg)
    return paths


def _push_remote(args):
    named = None
    positional = None
    recursion = None
    args = iter(args)
    for raw in args:
        token = _argument(raw)
        if token == '--':
            positional = positional if positional is not None else next(args, None)
            break
        flag, equals, attached = token.partition('=')
        if flag == '--repo':
            named = _attached_option_value(raw, flag + equals) if equals else next(args, '')
        elif flag == '--recurse-submodules':
            recursion = attached if equals else _argument(next(args, ''))
            if recursion not in {'no', 'check', 'on-demand', 'only'}:
                raise ValueError(_INVALID)
        elif flag == '--no-recurse-submodules':
            if equals:
                raise ValueError(_INVALID)
            recursion = 'no'
        elif flag.startswith('--') and any(
            name.startswith(flag) for name in ('--recurse-submodules', '--no-recurse-submodules')
        ):
            raise ValueError(_INVALID)
        elif not equals and (
            flag in {'--receive-pack', '--exec', '--push-option'}
            or re.fullmatch(r'-[vnquf4d6]*o', flag)
        ):
            if next(args, None) is None:
                raise ValueError(_INVALID)
        elif not token.startswith('-') and positional is None:
            positional = raw
    raw = named if positional is None else positional
    if recursion in {'on-demand', 'only'}:
        raise ValueError(_INVALID)
    if raw is None:
        return None, recursion
    remote = _path_argument(raw)
    if not remote or remote.startswith('-'):
        raise ValueError(_INVALID)
    return remote, recursion


def _git_action(args, *, resolving):
    changes = []
    config_override = False
    args = iter(args)
    for raw in args:
        token = _argument(raw)
        if token == '-C':
            changes.append(next(args, ''))
        elif token in {'-c', '--config-env'}:
            config_override = True
            next(args, None)
        elif token.startswith(('-c', '--config-env=')):
            config_override = True
        elif token in {'--git-dir', '--work-tree', '--namespace'}:
            changes.append('')
            next(args, None)
        elif token.startswith(('--git-dir=', '--work-tree=', '--namespace=')):
            changes.append('')
        elif not token.startswith('-'):
            stage = _GIT_STAGES.get(token)
            if stage == 'push':
                if resolving and config_override:
                    raise ValueError(_INVALID)
                return stage, changes, _push_remote(args)
            return stage, changes, None
    return None, changes, None


def _github_url(value, *, pull_request=False):
    if pull_request:
        pattern = r'https://github\.com/([^/]+/[^/]+)/pull/[1-9][0-9]*/?'
    else:
        pattern = r'(?:https://github\.com(?::443)?/|git@github\.com:|ssh://git@github\.com(?::22)?/)([^/]+/[^/]+)/?'
    match = re.fullmatch(pattern, value)
    if not match:
        return None
    return _repository(match[1] if pull_request else match[1].removesuffix('.git'))


def _gh_options(token, operands, value_flags):
    if token.startswith('--'):
        flag, equals, attached = token.partition('=')
        value = attached if equals else None
        if not equals and flag in value_flags:
            value = next(operands, '')
        yield flag, value
        return
    for index, letter in enumerate(token[1:], 2):
        flag = '-' + letter
        remaining = token[index:]
        if flag in value_flags:
            yield flag, remaining.removeprefix('=') if remaining else next(operands, '')
            return
        if remaining.startswith('='):
            yield flag, remaining[1:]
            return
        yield flag, None


def _gh_action(args):
    repo_flags = {'-R', '--repo'}
    operands = iter(map(_argument, args))
    repositories, names = [], []
    for token in operands:
        if token.partition('=')[0] == '--repo' or token.startswith('-R'):
            _, value = next(_gh_options(token, operands, repo_flags))
            repositories.append(value)
        else:
            names.append(token)
            if len(names) == 2:
                break
    if names not in (['pr', 'merge'], ['pr', 'create'], ['pr', 'new']):
        return None, [], False
    is_merge = names[1] == 'merge'
    value_flags = repo_flags | {'-b', '--body', '-F', '--body-file', '-t'}
    if is_merge:
        value_flags.update({'-A', '--author-email', '--subject', '--match-head-commit'})
    else:
        value_flags.update({
            '-a', '--assignee', '--attach', '-B', '--base', '-H', '--head', '-l', '--label',
            '-m', '--milestone', '-p', '--project', '--recover', '-r', '--reviewer',
            '-T', '--template', '--title',
        })
    positionals = []
    help_requested = False
    head = ''
    for token in operands:
        if token == '--':
            positionals.extend(operands)
            break
        if not token.startswith('-') or token == '-':
            positionals.append(token)
            continue
        for flag, value in _gh_options(token, operands, value_flags):
            if flag in repo_flags:
                repositories.append(value)
            elif not is_merge and flag in {'-H', '--head'}:
                head = value
            elif flag in {'-h', '--help'}:
                help_requested = value in {None, '1', 't', 'T', 'true', 'True', 'TRUE'}
    if help_requested:
        return None, [], False
    try:
        repositories = [_repository(value) for value in repositories]
        if is_merge and len(positionals) == 1:
            repository = _github_url(positionals[0], pull_request=True)
            if repository:
                repositories.append(repository)
    except ValueError:
        raise RepositoryRequired('Explicit GitHub repository required') from None
    if not repositories:
        raise RepositoryRequired('Explicit GitHub repository required')
    if is_merge and len(positionals) > 1:
        raise ValueError(_INVALID)
    # An empty head or a shell expansion can leave gh using its implicit push path.
    explicit_head = re.fullmatch(r'(?:(?:[A-Za-z0-9][A-Za-z0-9-]*):)?[^\s:\x60$*?{}\[\]()~%\\]+', head)
    may_push = not is_merge and (not explicit_head or head.rsplit(':', 1)[-1].startswith('-'))
    return ('merge' if is_merge else 'publish'), repositories, may_push


def _without_deletion_operands(tokens, paths):
    protected_operand = False
    for kind, raw in tokens:
        if kind != 'word' or protected_operand:
            yield raw
            protected_operand = kind == 'redirect'
            continue
        flag, colon, attached = raw.partition(':')
        value = attached if colon and flag.lower() in _PS_PATH else raw
        if raw not in paths and not all(item in paths for item in _PS_PATH_ARRAY.split(value) if item):
            yield raw


def _shell_targets(cwd, command, workdir, resolve_push, resolve_push_url, check_push, additions,
                   push_sources, has_path_scope):
    stages, directories, repositories = [], [], []
    changes = []
    pipeline = []
    directory_changed = False
    conditional_directory_change = False
    for previous, tokens in _shell_segments(command):
        if previous == '&&':
            conditional_directory_change |= directory_changed
        else:
            # A command outside the successful chain may still run in the old directory.
            if conditional_directory_change or (directory_changed and previous in {'||', '|', '&'}):
                changes[-1] = ''
            conditional_directory_change = False
        directory_changed = False
        if previous != '|':
            pipeline.clear()
        pipeline.append(' '.join(raw for _, raw in tokens))
        words, redirects = [], []
        cursor = iter(tokens)
        for kind, raw in cursor:
            if kind == 'redirect':
                operand_kind, operand = next(cursor, (None, None))
                if operand_kind != 'word':
                    raise ValueError(_INVALID)
                sink = _argument(operand)
                if (os.name == 'nt' and sink.lower() not in {'$null', 'nul'}) or (
                    os.name != 'nt' and sink != '/dev/null'
                ):
                    redirects.append(operand)
            elif kind in {'word', 'here', 'invalid'}:
                words.append(raw)
        verb, args = (_basename(words[0]), words[1:]) if words else ('', [])
        stage, paths, git_changes = None, [], []
        directory_change = None
        may_push = False
        deleting = verb in _DELETE_COMMANDS
        recursive_delete = False
        recursive_permissions = False
        ps_recurse = deleting and any(raw.partition(':')[0].lower() == '-recurse' for raw in args)
        invalid = any(kind == 'invalid' for kind, _ in tokens)
        if verb in {'cd', 'chdir', 'set-location', 'push-location', 'pop-location', 'pushd', 'popd'}:
            options = args[1:] if args[:1] and args[0].lower() in _PS_PATH | {'--'} else args
            directory_change = options[0] if (
                not invalid and len(options) == 1 and not _argument(options[0]).startswith('-')
                and previous not in {'||', '|', '&'} and verb not in {'popd', 'pop-location'}
            ) else ''
            directory_changed = True
            conditional_directory_change |= previous == '&&' or bool(redirects)
            if redirects and not directory_change:
                raise ValueError(_INVALID)
            if directory_change and verb in {'cd', 'pushd'} and os.environ.get('CDPATH'):
                target = _argument(directory_change)
                if not (Path(target).is_absolute() or target.startswith(('./', '../')) or target in {'.', '..'}):
                    directory_change = ''
            if not redirects:
                changes.append(directory_change)
                continue
        elif verb == 'git':
            if invalid:
                raise ValueError(_INVALID)
            resolving = resolve_push is not None or resolve_push_url is not None
            stage, git_changes, push_args = _git_action(args, resolving=resolving)
            if stage is None and not _POSIX_SHELL:
                # Escaped whitespace must not hide a Windows Git write after -C PATH\.
                stage, git_changes, push_args = _git_action(_windows_literal_arguments(args), resolving=resolving)
            if stage:
                check_git_repository_environment(os.environ)
        elif verb == 'gh':
            stage, explicit_repositories, may_push = _gh_action(args)
            repositories.extend(explicit_repositories)
        elif verb in _PS_WRITE or (verb in {'rm', 'rmdir'} and ps_recurse) or (
            verb in {'rm', 'rmdir', 'cp', 'mv', 'mkdir'} and any(
                raw.partition(':')[0].lower() in _PS_PATH | _PS_TARGET for raw in args
            )
        ):
            stage = 'write'
            recursive_delete = ps_recurse
            paths = _ps_paths(_PS_TRANSFER_ALIASES.get(verb, verb), args, recursive_delete=recursive_delete)
        elif verb == 'rm':
            stage = 'write'
            paths, recursive_delete = _posix_removal(args)
        elif verb in {'chmod', 'chown', 'chgrp'}:
            stage = 'write'
            paths, recursive_permissions = _posix_permission_paths(verb, args)
        elif verb in _POSIX_WRITE:
            windows_alias = os.name == 'nt' and _argument(words[0]).lower() in {'cp', 'mv'}
            stage, paths = 'write', _posix_paths(verb, args, windows_alias=windows_alias)
        if deleting and paths:
            pipeline[-1] = ' '.join(_without_deletion_operands(tokens, set(paths)))

        if not stage and not redirects:
            continue
        if invalid:
            raise ValueError(_INVALID)
        base = _literal_path(None, cwd)
        if workdir is not None:
            base = _directory(_literal_path(base, workdir), existing=True)
        for change in changes:
            base = _directory(_literal_path(base, _path_argument(change)), existing=True)
        def add_path(path, *, observe=True, recursive=False, include_parent=False, copy_source=None,
                     normalize_observation=False):
            directory = _directory(path)
            directories.append(directory)
            if recursive:
                directories.extend(_recursive_tree_scopes(
                    path, directory, has_path_scope, include_parent=include_parent, copy_source=copy_source,
                ))
            if observe and additions is not None:
                observed = Path(os.path.normpath(path)) if normalize_observation else path
                additions.setdefault(directory, []).append((observed, ' | '.join(pipeline).splitlines()))

        def add_target(raw, **kwargs):
            if isinstance(raw, tuple):
                parent, name = map(_path_argument, raw)
                if not name.strip() or name.startswith(('/', '\\')) or ':' in name:
                    raise ValueError(_INVALID)
                add_path(_literal_path(_literal_path(base, parent), name), normalize_observation=True, **kwargs)
                return
            add_path(_literal_path(base, _path_argument(raw)), **kwargs)

        if stage:
            stages.append((stage, verb == 'gh'))
            if git_changes:
                git_base = base
                for change in git_changes:
                    git_base = _directory(_literal_path(git_base, _path_argument(change)), existing=True)
                directories.append(git_base)
            elif isinstance(paths, _TreeTransfer):
                earlier_writes = tuple(directories)
                for path, recursive, include_parent, copy_source in _tree_transfer_paths(base, paths):
                    # A prior write in the same shell command can change the copied tree.
                    if copy_source is not None and any(
                        copy_source.is_relative_to(folder) or folder.is_relative_to(copy_source)
                        for folder in earlier_writes
                    ):
                        copy_source = None
                    add_path(path, recursive=recursive, include_parent=include_parent, copy_source=copy_source)
            elif paths:
                for path in paths:
                    add_target(path, observe=not deleting, recursive=recursive_delete or recursive_permissions,
                               include_parent=recursive_delete)
            else:
                directories.append(_directory(base, existing=True))
            if may_push and push_sources is not None:
                push_sources.add(str(directories[-1]))
            if stage == 'push':
                push_remote, recursion = push_args
                if recursion is None and check_push is not None:
                    check_push(str(directories[-1]))
                named = (
                    push_remote is None or re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9._/-]*', push_remote)
                )
                if not named and resolve_push_url is not None:
                    repository = resolve_push_url(str(directories[-1]), push_remote)
                else:
                    repository = _github_url(push_remote) if push_remote is not None else None
                if repository is None and resolve_push is not None and named:
                    repository = resolve_push(str(directories[-1]), push_remote)
                if isinstance(repository, Path):
                    directories.append(_directory(repository, existing=True))
                elif repository is not None:
                    repositories.append(_repository(repository))
        if redirects:
            stages.append(('write', False))
            for path in redirects:
                add_target(path)
        if directory_change is not None:
            changes.append(directory_change)
    # Keep local and GitHub CLI writes distinct, even when the stage name is the same.
    return [stage for stage, _ in dict.fromkeys(stages)], directories, repositories


def action_targets(
    cwd: str, tool_name: str, tool_input: dict, *,
    resolve_push=None, resolve_push_url=None, check_push=None, additions=None, push_sources=None, has_path_scope=None,
) -> tuple[str, tuple[str, ...], str | None] | None:
    """Return the stage, directories and GitHub repository or '?' for an opaque ID.

    Collect working directories of CLI PR creations that may push in push_sources.
    """
    remote = _REMOTE_TOOL.fullmatch(tool_name)
    stage = _REMOTE_ACTIONS.get(remote[1]) if remote else None
    if not stage and tool_name not in {'Bash', 'apply_patch'}:
        return None
    if not isinstance(tool_input, dict):
        raise ValueError(_INVALID)
    if stage:
        cwd = _literal_path(None, cwd)
        if tool_name == 'mcp__github__create_repository':
            _validate_repository_creation(tool_input)
            # There is no existing checkout to bind, and the personal owner may be implicit.
            repositories = []
        elif tool_name.startswith('mcp__codex_apps__'):
            operation = remote[1]
            id_field = _GITHUB_ID_ONLY.get(operation)
            if id_field:
                identifier = tool_input.get(id_field)
                if not isinstance(identifier, str) or not identifier.strip():
                    raise ValueError(_INVALID)
                repositories = ['?']
            else:
                field = 'repo_full_name' if operation in _GITHUB_SHORT_REPO_FIELD else 'repository_full_name'
                repositories = [_repository(tool_input.get(field))]
        else:
            owner, repo = tool_input.get('owner'), tool_input.get('repo')
            if not isinstance(owner, str) or not isinstance(repo, str):
                raise ValueError(_INVALID)
            repositories = [_repository(f'{owner}/{repo}')]
        stages, directories = [stage], [_directory(cwd, existing=True)]
    else:
        if tool_name == 'apply_patch':
            fields = tool_input.keys() & {'patch', 'input', 'command'}
            if len(fields) != 1:
                raise ValueError(_INVALID)
            command = tool_input[fields.pop()]
        else:
            command = tool_input.get('command')
        if not isinstance(command, str) or not command.strip():
            raise ValueError(_INVALID)
        workdir = tool_input.get('workdir', tool_input.get('cwd'))
        if tool_name == 'apply_patch':
            base = _literal_path(None, cwd)
            if workdir is not None:
                base = _directory(_literal_path(base, workdir), existing=True)
            stages, repositories = ['write'], []
            rows = {}
            directories = []
            for raw in dict.fromkeys(_patch_targets(command, rows)):
                path = _literal_path(base, raw)
                directory = _directory(path)
                directories.append(directory)
                if additions is not None:
                    additions.setdefault(directory, []).append((path, rows.get(raw, ())))
        else:
            stages, directories, repositories = _shell_targets(
                cwd, command, workdir, resolve_push, resolve_push_url, check_push, additions, push_sources,
                has_path_scope,
            )
    if not stages:
        return None
    if len({repo.casefold() for repo in repositories}) > 1:
        raise ValueError(_INVALID)
    locations = {os.path.normcase(str(path)): str(path) for path in directories}
    return '+'.join(stages), tuple(locations.values()), (repositories or [None])[0]
