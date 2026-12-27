"""Atomic durable state and conservative process checks."""
import errno,json,os,stat,tempfile,time
from pathlib import Path

def acquire_lock(path):
    """OS lock prevents concurrent stale-lock recovery; PID supports legacy callers."""
    if os.name == 'nt':
        f = open(path, 'a+b')
    else:
        fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
        f = os.fdopen(fd, 'r+b')
    try:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
            raise OSError(errno.EINVAL, os.strerror(errno.EINVAL), path)
        try:
            f.seek(0)
            if os.name=='nt':
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise RuntimeError('任务仍在运行，不能重复启动') from exc
            raise
        f.seek(0);text=f.read().decode('ascii').strip()
        if text and text!='0' and process_alive(int(text)):
            raise RuntimeError('任务仍在运行，不能重复启动')
        f.seek(0);f.truncate();f.write(str(os.getpid()).encode());f.flush()
        return f
    except BaseException:
        f.close();raise

def release_lock(f):
    # Keep the inode: deleting lock files allows a second concurrent lock owner.
    try:f.seek(0);f.truncate();f.write(b'0');f.flush()
    finally:f.close()

def atomic_json(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=path.parent)
    tmp=Path(name)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(value,f,ensure_ascii=False,indent=2)
            f.flush();os.fsync(f.fileno())
        for attempt in range(7):
            try:tmp.replace(path);return
            except PermissionError:
                if attempt==6:raise
                time.sleep(.025*(attempt+1))
    finally:tmp.unlink(missing_ok=True)

def process_alive(pid):
    if pid<=0:return False
    if os.name=='nt':
        import ctypes
        from ctypes import wintypes
        dll=ctypes.WinDLL('kernel32',use_last_error=True)
        dll.OpenProcess.argtypes=[wintypes.DWORD,wintypes.BOOL,wintypes.DWORD]
        dll.OpenProcess.restype=wintypes.HANDLE
        dll.CloseHandle.argtypes=[wintypes.HANDLE]
        dll.GetExitCodeProcess.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        handle=dll.OpenProcess(0x1000,False,pid)
        if not handle:return ctypes.get_last_error()!=87  # Access denied is not proof of death.
        try:
            code=wintypes.DWORD()
            return not dll.GetExitCodeProcess(handle,ctypes.byref(code)) or code.value==259
        finally:dll.CloseHandle(handle)
    try:os.kill(pid,0);return True
    except ProcessLookupError:return False
    except PermissionError:return True
