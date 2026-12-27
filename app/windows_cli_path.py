"""Register the CLI for the current Windows account only."""
import ctypes
import ntpath
from pathlib import Path
import time

try:
    import winreg
except ImportError:
    winreg = None


def _notify_environment():
    send = ctypes.WinDLL('user32').SendMessageTimeoutW
    send.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p,
                     ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
    send.restype = ctypes.c_ssize_t
    # HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG
    send(0xffff, 0x001a, 0, 'Environment', 0x0002, 2000, None)


def ensure_user_path(directory: Path) -> bool:
    if winreg is None:
        raise OSError('User PATH registration requires Windows.')
    folder = str(directory)
    if not directory.is_absolute() or not directory.is_dir() or any(c in folder for c in ';"\r\n'):
        raise ValueError('Expected an absolute CLI directory without PATH separators.')
    access = winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, 'Environment', 0, access) as key:
        try:
            original, kind = winreg.QueryValueEx(key, 'Path')
        except FileNotFoundError:
            original, kind = None, winreg.REG_EXPAND_SZ
        if kind not in (winreg.REG_SZ, winreg.REG_EXPAND_SZ):
            raise ValueError('Unsupported user PATH registry type.')
        old = original or ''
        expanded = old
        if kind == winreg.REG_EXPAND_SZ:
            if winreg.ExpandEnvironmentStrings(folder) != folder:
                raise ValueError('CLI directory contains an expandable environment variable.')
            expanded = winreg.ExpandEnvironmentStrings(old)
        target = ntpath.normcase(ntpath.normpath(folder))
        for entry in expanded.split(';'):
            if entry and ntpath.normcase(ntpath.normpath(entry.strip().strip('"'))) == target:
                return False
        updated = old + ('' if not old or old.endswith(';') else ';') + folder
        if original is not None:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, r'Software\SubMintAI\PathBackups',
                                    0, winreg.KEY_SET_VALUE) as backup:
                winreg.SetValueEx(backup, f'Path-{time.time_ns()}', 0, kind, original)
        winreg.SetValueEx(key, 'Path', 0, kind, updated)
        if winreg.QueryValueEx(key, 'Path') != (updated, kind):
            raise OSError('Windows did not retain the requested user PATH.')
    try:
        _notify_environment()
    except OSError:
        # The verified registry change remains effective on the next sign-in.
        pass
    return True
