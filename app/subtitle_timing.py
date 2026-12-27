"""One clock per step. Parallel timers deliberately overlap."""
import json
import threading
import time


class Timeline:
    def __init__(self, names):
        self.steps = {name: dict(name=name, status='等待中', seconds=0, percent=0, detail='')
                      for name in names}
        self.started = {}
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.start = time.monotonic()
        self.heartbeat = threading.Thread(target=self.tick, daemon=True)

    def tick(self):
        while not self.stop.wait(1):
            self.send()

    def update(self, name, percent=None, detail='', status='进行中'):
        with self.lock:
            step = self.steps[name]
            changed = status != step['status']
            now = time.monotonic()
            if status == '进行中':
                self.started.setdefault(name, now)
            elif name in self.started:
                step['seconds'] = round(now - self.started.pop(name), 3)
            step.update(status=status, percent=percent, detail=detail)
            if changed:
                self.send()

    def finish(self, name, detail='', reused=False):
        self.update(name, 100, detail, '已复用' if reused else '完成')

    def send(self, stage=None, message=None, **extra):
        with self.lock:
            now = time.monotonic()
            active = list(self.started)
            for name in active:
                self.steps[name]['seconds'] = round(now - self.started[name], 3)
            steps = list(self.steps.values())
            weights = {'提取音频': 4, '英文识别': 42, '中文翻译': 50, '英文翻译': 50, '封装 MKV': 15}
            total = sum(weights.get(s['name'], 1) for s in steps)
            percent = sum(weights.get(s['name'], 1)*(s['percent'] or 0) for s in steps)/total
            payload = dict(stage=stage or ' + '.join(active) or '准备',
                           message=message or ' · '.join(self.steps[n]['detail'] for n in active),
                           percent=100 if 'output' in extra else min(99, int(percent)),
                           elapsed=round(now-self.start, 3), steps=steps, **extra)
            print(json.dumps(payload, ensure_ascii=False), flush=True)

    def __enter__(self):
        self.heartbeat.start()
        return self

    def __exit__(self, kind, exc, tb):
        self.stop.set()
        self.heartbeat.join()
        if exc:
            for name in list(self.started):
                s = self.steps[name]
                self.update(name, s['percent'], str(exc), '失败')
            self.send('失败', str(exc))


def clock_text(seconds):
    seconds = max(0, int(seconds))
    return f'{seconds//3600}:{seconds//60%60:02d}:{seconds%60:02d}'
