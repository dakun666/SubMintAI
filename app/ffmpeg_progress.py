"""Consume FFmpeg's machine-readable timestamps; keep diagnostics off the GUI."""
import subprocess,tempfile,time

def run_progress(command,total,emit,stage,message):
    started=time.monotonic();last=0.0
    command=list(map(str,command));command[1:1]=['-nostats','-progress','pipe:1']
    with tempfile.TemporaryFile(mode='w+b') as errors:
        with subprocess.Popen(command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=errors,
                              text=True,encoding='utf-8',errors='replace',
                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as proc:
            try:
                emit(stage,done=0,total=total,unit='秒',message=message)
                for line in proc.stdout:
                    key,_,value=line.strip().partition('=')
                    if key=='out_time_us':
                        try:done=max(0,min(total,int(value)/1000000))
                        except ValueError:continue
                        now=time.monotonic()
                        if now-last>=1:
                            last=now
                            emit(stage,done=round(done,1),total=total,unit='秒',message=message,
                                 eta_seconds=(now-started)*(total-done)/done if done else None)
                code=proc.wait()
            except BaseException:
                proc.kill()
                raise
        errors.seek(0,2);size=errors.tell();errors.seek(max(0,size-12000))
        detail=errors.read().decode('utf-8',errors='replace')
    if code:raise RuntimeError(f'FFmpeg failed ({code}): {detail}')
    emit(stage,done=total,total=total,unit='秒',message=message)
