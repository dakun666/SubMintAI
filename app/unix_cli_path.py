"""Register the local CLI in the user's interactive shell, independent of the GUI's PATH."""
import os
from pathlib import Path
import re
import sys
import tempfile


_POSIX = b'''# SubMintAI CLI
case "$-" in
  *i*) case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *) export PATH="${PATH:+$PATH:}$HOME/.local/bin" ;;
  esac ;;
esac
'''
_FISH = b'''# SubMintAI CLI
if status is-interactive; and not contains -- "$HOME/.local/bin" $PATH
    set -gx PATH $PATH "$HOME/.local/bin"
end
'''


def _prepare(path, block):
    if not path.is_absolute() or path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f'Expected a regular shell configuration file: {path}')
    exists = path.exists()
    original = path.read_bytes() if exists else b''
    if block in original:
        return None
    # Recognize common existing assignments without sourcing user scripts.
    for line in original.decode('utf8', 'replace').splitlines():
        line = line.partition('#')[0].strip().replace('"', '').replace('${HOME}', '$HOME')
        line = line.replace(str(Path.home()), '$HOME').replace('~/', '$HOME/')
        if (path.name in ('.bash_profile', '.bash_login', '.profile')
                and re.search(r'(?:^|then\s+|&&\s+)(?:source|\.)\s+\$HOME/\.bashrc(?:[\s;]|$)', line)):
            return None
        if (re.match(r'(?:export\s+)?PATH=|path=\(|fish_add_path\s|set\s+.*PATH\s', line)
                and re.search(r'(?:[=:(\s])\$HOME/\.local/bin/?(?:[:)\s]|$)', line)):
            return None
    if exists and (not path.stat().st_mode & 0o222 or not os.access(path, os.W_OK)):
        raise PermissionError(path)
    return path, exists, original


def _append(paths, block):
    # Validate every target and finish all backups before changing either Bash startup file.
    edits = [edit for path in paths if (edit := _prepare(path, block))]
    for path, exists, original in edits:
        path.parent.mkdir(parents=True, exist_ok=True)
        if exists:
            with tempfile.NamedTemporaryFile(dir=path.parent, prefix=path.name + '.submint-', suffix='.bak', delete=False) as backup:
                backup.write(original)
    for path, exists, original in edits:
        with path.open('ab' if exists else 'xb') as stream:
            if original and not original.endswith(b'\n'):
                stream.write(b'\n')
            stream.write(block)
    return bool(edits)


def ensure_user_path(directory: Path) -> bool:
    home = Path.home()
    if directory != home / '.local/bin' or not directory.is_dir() or ':' in str(home)[len(home.drive):]:
        raise ValueError('Expected the current user’s ~/.local/bin directory.')
    shell = Path(os.getenv('SHELL') or ('zsh' if sys.platform == 'darwin' else 'bash')).name
    if shell == 'zsh':
        return _append([Path(os.getenv('ZDOTDIR') or home) / '.zshrc'], _POSIX)
    if shell == 'fish':
        return _append([Path(os.getenv('XDG_CONFIG_HOME') or home / '.config') / 'fish/config.fish'], _FISH)
    if shell == 'bash':
        login = next((p for p in (home / '.bash_profile', home / '.bash_login') if p.exists() or p.is_symlink()), home / '.profile')
        return _append([home / '.bashrc', login], _POSIX)
    raise ValueError(f'Add ~/.local/bin to PATH manually for {shell}.')
