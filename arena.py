"""Compare local Ollama models against one shared answer key."""
import argparse
import http.client
import json
import math
import platform
import subprocess
import time
from pathlib import Path

CATALOG = [('qwen2.5:0.5b', 0.5), ('qwen2.5:3b', 3), ('qwen2.5:7b', 7),
           ('qwen2.5:14b', 14), ('qwen2.5:32b', 32)]

def memory():
    if platform.system() == 'Darwin':
        return int(subprocess.check_output(['/usr/sbin/sysctl','-n','hw.memsize'])) / 2**30
    return int(Path('/proc/meminfo').read_text().split()[1]) / 2**20

def fit(ram, context):
    estimates = [(name, round(size * .7 + 1 + context / 4096, 2)) for name,size in CATALOG]
    return [(n,m) for n,m in estimates if m <= ram * .75]

def installed(port=11434):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
    try:
        conn.request('GET','/api/tags')
        reply=conn.getresponse()
        if reply.status!=200:
            raise ValueError(f'Ollama · HTTP {reply.status}')
        items=json.load(reply).get('models',[])
        return {m['name']:m.get('size',0) for m in items
                if isinstance(m.get('name'),str) and not m.get('remote_host')
                and not m.get('remote_model') and 'cloud' not in m['name'].lower()}
    finally:
        conn.close()

def validate_models(models):
    names=installed()
    missing=[m for m in models if m not in names and m+':latest' not in names]
    if missing:
        raise ValueError('Нет среди локальных моделей · '+', '.join(missing))

def generate(model, prompt):
    conn = http.client.HTTPConnection('127.0.0.1',11434,timeout=120)
    try:
        body = dict(model=model, prompt=prompt+chr(10)+'Return just the answer.', stream=False,
                    options=dict(temperature=0, seed=42, num_predict=128))
        conn.request('POST','/api/generate',json.dumps(body),{'Content-Type':'application/json'})
        r = conn.getresponse()
        if r.status != 200:
            raise ValueError(f'HTTP {r.status}')
        return json.load(r)['response']
    finally:
        conn.close()

def demo(model, prompt):
    return {'7 + 8':'15','Capital of Italy':'Rome' if model=='A' else 'Paris'}.get(prompt,'?')

def benchmark(models,tasks,ask,clock=time.perf_counter):
    if not tasks or any(not t['answer'].strip() or not t['prompt'].strip() for t in tasks):
        raise ValueError('Provide nonempty prompts and answers')
    results=[]
    for model in models:
        hits=0
        start=clock()
        for task in tasks:
            answer=ask(model,task['prompt'])
            hits += answer.strip().casefold()==task['answer'].strip().casefold()
        results.append((model,100*hits/len(tasks),(clock()-start)*1000/len(tasks)))
    return sorted(results,key=lambda row:(-row[1],row[2]))

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--models',nargs='+',help='installed Ollama tags, default is offline demo')
    p.add_argument('--tasks',type=Path,default=Path(__file__).with_name('tasks.json'))
    p.add_argument('--ram',type=float)
    p.add_argument('--context',type=int,default=4096)
    a=p.parse_args()
    ram=memory() if a.ram is None else a.ram
    if not math.isfinite(ram) or ram<=0 or a.context<=0:
        p.error('Positive RAM and context required')
    choices=fit(ram,a.context)
    print(platform.machine(),f'{ram:.1f} GiB RAM | context {a.context}')
    for name,size in choices:
        print(f'{name:20} ~{size} GiB')
    print('Largest estimated fit:',choices[-1][0] if choices else 'none')
    if not a.models:
        print('DEMO · synthetic answers and latency')
    try:
        if a.models: validate_models(a.models)
        rows=benchmark(a.models or ['A','B'],json.loads(a.tasks.read_text()),generate if a.models else demo)
    except (OSError,ValueError,KeyError,http.client.HTTPException) as e:
        p.error(str(e))
    for rank,(model,quality,ms) in enumerate(rows,1):
        print(f'#{rank} {model} | {quality:.1f}% | {ms:.4f} ms/task')

if __name__=='__main__':
    main()
