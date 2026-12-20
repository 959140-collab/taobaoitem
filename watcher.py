#!/usr/bin/env python3
"""taobaoitem 任务监听：盯 jobs/*.job.json，自动调用 main.py CLI 下载。
任务格式: {"url": "...", "only": ["main","sku","detail"], "out": "/path"(可选)}
结果: jobs/<id>.result.json ; 状态/二维码: jobs/<id>.status.json / login_qr.png
"""
import json, os, subprocess, sys, time, glob

BASE = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(BASE, 'jobs')
os.makedirs(JOBS, exist_ok=True)

def pick_python():
    for cand in ['/opt/homebrew/bin/python3', '/usr/local/bin/python3', '/usr/bin/python3', sys.executable]:
        if cand and os.path.exists(cand):
            r = subprocess.run([cand, '-c', 'import playwright, PIL'], capture_output=True)
            if r.returncode == 0:
                return cand
    return sys.executable

PYBIN = pick_python()

def run_job(path):
    job_id = os.path.basename(path)[:-len('.job.json')]
    running = path + '.running'
    os.rename(path, running)
    result_path = os.path.join(JOBS, job_id + '.result.json')
    status_path = os.path.join(JOBS, job_id + '.status.json')
    try:
        with open(running, encoding='utf-8') as f:
            job = json.load(f)
        cmd = [PYBIN, os.path.join(BASE, 'main.py'), '--url', job['url'],
               '--status-file', status_path]
        if job.get('only'):
            cmd += ['--only', ','.join(job['only'])]
        if job.get('out'):
            cmd += ['--out', job['out']]
        r = subprocess.run(cmd, cwd=BASE, capture_output=True, text=True, timeout=1200)
        result = None
        for line in reversed(r.stdout.strip().splitlines()):
            try:
                result = json.loads(line); break
            except Exception:
                continue
        out = {'ok': r.returncode == 0, 'result': result,
               'stdout_tail': r.stdout[-2000:], 'stderr_tail': r.stderr[-2000:]}
    except Exception as e:
        out = {'ok': False, 'error': str(e)}
    with open(result_path, 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    try: os.remove(running)
    except Exception: pass

if __name__ == '__main__':
    while True:
        for path in sorted(glob.glob(os.path.join(JOBS, '*.job.json'))):
            run_job(path)
        time.sleep(3)
