"""Cache only the most recently resolved project scope in the MCP process."""
import os
from pathlib import Path
import stat


GIT_DIRECTORY_OVERRIDES = {'GIT_DIR', 'GIT_COMMON_DIR', 'GIT_WORK_TREE'}
GIT_HOME_VARIABLES = {'PATH', 'HOME', 'USERPROFILE', 'HOMEDRIVE', 'HOMEPATH', 'XDG_CONFIG_HOME'}


def path_stamp(path):
    try:
        info = path.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    if getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError('Git must resolve Windows reparse points')
    basic = (info.st_mode, info.st_dev, info.st_ino, info.st_uid, info.st_gid)
    if stat.S_ISDIR(info.st_mode):
        return basic
    return (*basic, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def pointer_target(path, prefix=b''):
    with path.open('rb') as source:
        value = source.read(65536)
    if len(value) == 65536 or not value.startswith(prefix):
        raise ValueError('unrecognized Git directory pointer')
    value = value[len(prefix):].rstrip(b'\r\n')
    if not value:
        raise ValueError('empty Git directory pointer')
    target = path.parent / os.fsdecode(value)
    if os.name == 'nt':
        target = Path(os.path.abspath(target))
        if target.drive.startswith('\\\\'):
            raise ValueError('Git must resolve non-local paths')
        # Leave repository-supplied reparse points and UNC targets to Git.
        for component in (*reversed(target.parents), target):
            path_stamp(component)
    return target.resolve(strict=True)


def has_head(git_dir):
    head = path_stamp(git_dir / 'HEAD')
    return head is not None and (stat.S_ISREG(head[0]) or stat.S_ISLNK(head[0]))


def git_structure_stamp(git_dir):
    pointer = git_dir / 'commondir'
    link = path_stamp(pointer)
    if link is not None and not stat.S_ISREG(link[0]):
        raise ValueError('unrecognized Git common directory pointer')
    common = pointer_target(pointer) if link is not None else git_dir
    return (
        has_head(git_dir), link, common, path_stamp(common),
        tuple(path_stamp(common / marker) for marker in ('objects', 'refs', 'config')),
    )


def discovery_stamp(path):
    environment = tuple(sorted(
        (name, value) for name, value in os.environ.items()
        if name.upper() not in GIT_DIRECTORY_OVERRIDES
        and (name.upper().startswith('GIT_') or name.upper() in GIT_HOME_VARIABLES)
    ))
    home = Path(os.environ.get('HOME') or Path.home())
    xdg = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config')
    configs = [home / '.gitconfig', xdg / 'git' / 'config']
    for name in ('GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM'):
        config = os.environ.get(name)
        if config:
            configs.append(Path(config))

    markers = []
    for parent in (path, *path.parents):
        dot_git = parent / '.git'
        stamp = path_stamp(dot_git)
        markers.append(stamp)
        if stamp is not None:
            if stat.S_ISREG(stamp[0]) or stat.S_ISLNK(stamp[0]) and dot_git.is_file():
                git_dir = pointer_target(dot_git, b'gitdir: ')
            else:
                git_dir = dot_git.resolve(strict=True)
            markers.append((git_dir, path_stamp(git_dir), git_structure_stamp(git_dir)))
        elif has_head(parent):
            markers.append(git_structure_stamp(parent))
        else:
            markers.append(False)
    return path, path_stamp(path), environment, tuple(path_stamp(item) for item in configs), tuple(markers)


class ProjectReadDirectory:
    def __init__(self, resolve, feedback_root):
        self.resolve = resolve
        self.feedback_root = feedback_root
        self.entry = None

    def __call__(self, cwd):
        path = Path(cwd).resolve(strict=True)
        self.entry, cached = None, self.entry
        try:
            context = discovery_stamp(path)
        except (OSError, ValueError, RuntimeError):
            return self.resolve(path)

        if cached is not None and cached[0] == context:
            directory = self.feedback_root() / 'projects' / cached[1]
            self.entry = cached
            return directory

        directory = self.resolve(path)
        try:
            if context == discovery_stamp(path):
                self.entry = context, directory.name
        except (OSError, ValueError, RuntimeError):
            pass  # Git resolved the current read. Missing markers prevent reuse.
        return directory
