"""AIVEXUS R&D 003: isolated streaming A/B; no downloads or production changes."""
import argparse
import json
import os
import re
import secrets
import socket
import statistics
import subprocess
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from backend_ab import (GIB, PROMPTS, available_ram, clean_env, preflight,
                        has_flag, check_help, request_json, summarize_response, sha256_file)

STRATEGIES = ('ngram-simple', 'ngram-map-k', 'ngram-map-k4v', 'ngram-mod', 'ngram-cache')
LENGTHS = (128, 256, 512)


def cases(full=False):
    return [(i, n) for i in range(3) for n in LENGTHS] if full else list(enumerate(LENGTHS))


def order(modes, round_id):
    return list(modes) if round_id % 2 == 0 else list(reversed(modes))


def supported(help_text, all_modes=False):
    check_help(help_text)
    found = [s for s in STRATEGIES if re.search(r'(?<![\w-])'+s+r'(?![\w-])', help_text)]
    return ['none'] + (found if all_modes else ['ngram-simple'])


def command(binary, model, port, key, mode, device=None):
    if mode not in ('none', *STRATEGIES):
        raise ValueError('unknown strategy')
    cmd = [str(binary), '--model', str(model), '--host', '127.0.0.1', '--port', str(port),
           '--ctx-size', '2048', '--parallel', '1', '--n-gpu-layers', '99' if device else '0',
           '--api-key', key, '--spec-type', mode]
    return cmd + (['--device', device] if device else [])


def stream_result(lines, start, timeout, clock=time.monotonic):
    text, ids, first, final, total = [], [], None, None, 0
    for raw in lines:
        total += len(raw)
        if total > 4*1024*1024 or clock()-start > timeout:
            raise TimeoutError('stream limit or deadline')
        if not raw.startswith(b'data:'):
            continue
        data = raw[5:].strip()
        if data == b'[DONE]':
            break
        item = json.loads(data)
        if 'error' in item:
            raise ValueError('backend stream error')
        part, tokens = item.get('content', ''), item.get('tokens', [])
        if not isinstance(part, str) or not isinstance(tokens, list):
            raise ValueError('invalid stream event')
        if first is None and (part or tokens):
            first = clock()-start
        text.append(part)
        ids.extend(tokens)
        if item.get('stop') is True:
            final = item
            break
    if final is None or first is None or final.get('truncated'):
        raise ValueError('incomplete or truncated stream')
    timings = final.get('timings', {})
    count = timings.get('predicted_n')
    result = summarize_response(dict(content=''.join(text), tokens=ids if len(ids)==count else None,
                                     timings=timings), clock()-start)
    draft, accepted = timings.get('draft_n'), timings.get('draft_n_accepted')
    if type(draft) is not int or draft < 0: draft = None
    if type(accepted) is not int or accepted < 0 or draft is None or accepted > draft: accepted = None
    result.update(ttft_seconds=first, stop_type=final.get('stop_type'),
                  draft_n=draft, draft_n_accepted=accepted)
    return result


def complete(port, key, prompt, n, timeout=240):
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError('redirect rejected')
    req = urllib.request.Request(f'http://127.0.0.1:{port}/completion',
        data=json.dumps(dict(prompt=prompt, n_predict=n, temperature=0, seed=42,
                             cache_prompt=False, stream=True, return_tokens=True)).encode(),
        headers={'Authorization':'Bearer '+key, 'Content-Type':'application/json'})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    start = time.monotonic()
    with opener.open(req, timeout=timeout) as response:
        if 'text/event-stream' not in response.headers.get('Content-Type',''):
            raise ValueError('backend did not provide SSE')
        return stream_result(iter(lambda: response.readline(1024*1024), b''), start, timeout)


def gpu_info():
    try:
        r = subprocess.run(['nvidia-smi','--query-gpu=name,memory.free,memory.used,temperature.gpu',
            '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5, check=True)
        rows = [x.split(',') for x in r.stdout.strip().splitlines() if x.strip()]
        if len(rows) == 1:
            name, free, used, temp = rows[0]
            return dict(name=name.strip(), free_mib=int(free), used_mib=int(used), temperature_c=int(temp))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return None


class Monitor:
    """System-wide sampled RAM and single NVIDIA device usage, not process RSS/VRAM."""
    def __init__(self, gpu):
        self.gpu, self.stop = gpu, threading.Event()
        self.ram, self.vram, self.temp = [], [], []
    def sample(self):
        while not self.stop.is_set():
            try:
                self.ram.append(available_ram())
            except (OSError, RuntimeError):
                pass
            g = gpu_info() if self.gpu else None
            if g:
                self.vram.append(g['used_mib'])
                self.temp.append(g['temperature_c'])
            self.stop.wait(1)
    def __enter__(self):
        self.worker = threading.Thread(target=self.sample, daemon=True)
        self.worker.start()
        return self
    def __exit__(self, *_):
        self.stop.set()
        self.worker.join(8)
    def result(self):
        return dict(ram_samples=len(self.ram), first_system_available_ram_bytes=self.ram[0] if self.ram else None,
            min_system_available_ram_bytes=min(self.ram,default=None), gpu_samples=len(self.vram),
            first_device_used_vram_mib=self.vram[0] if self.vram else None,
            peak_device_used_vram_mib=max(self.vram,default=None),
            peak_gpu_temperature_c=max(self.temp,default=None))


def inspect(binary):
    r = subprocess.run([str(binary),'--help'], capture_output=True, text=True, errors='replace',
                       timeout=30, check=True, env=clean_env())
    return r.stdout+'\n'+r.stderr


def select_device(binary, help_text, backend, model):
    if backend == 'cpu':
        return None
    if not all(has_flag(help_text, x) for x in ('--device','--list-devices')):
        raise RuntimeError('device selection unavailable')
    g = gpu_info()
    if not g or g['free_mib']*1024**2 < model.stat().st_size+2*GIB:
        raise RuntimeError('single NVIDIA device with sufficient free VRAM not verified')
    r = subprocess.run([str(binary),'--list-devices'], capture_output=True, text=True,
                       errors='replace', timeout=30, check=True, env=clean_env())
    # Match the actual named NVIDIA GPU, not a filename or requested backend alone.
    candidates = [m.group(1) for line in (r.stdout+'\n'+r.stderr).splitlines()
                  if g['name'].lower() in line.lower()
                  for m in [re.match(r'^\s*('+backend+r'\d+)\s*:',line,re.I)] if m]
    if len(set(candidates)) != 1:
        raise RuntimeError('requested NVIDIA backend/device not uniquely identified')
    return candidates[0]


def run_session(binary, model, mode, device, work, round_id):
    preflight(model.stat().st_size,available_ram())
    if device:
        g = gpu_info()
        if not g or g['free_mib']*1024**2 < model.stat().st_size+2*GIB:
            raise RuntimeError('GPU memory preflight failed')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port=sock.getsockname()[1]
    key=secrets.token_urlsafe(24)
    rows=[]
    with tempfile.TemporaryDirectory() as td, Monitor(bool(device)) as monitor:
        path=Path(td)/'server.log'
        with path.open('wb') as log:
            p=subprocess.Popen(command(binary,model,port,key,mode,device), stdout=log,
                               stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=clean_env())
            try:
                start=time.monotonic()
                while True:
                    if p.poll() is not None or time.monotonic()-start>180:
                        raise RuntimeError('backend startup failed')
                    try:
                        if request_json(port,key,'/health').get('status')=='ok': break
                    except (OSError,ValueError): pass
                    time.sleep(.25)
                complete(port,key,'Complete: 1, 2, 3,',16)
                for i,n in work:
                    if p.poll() is not None or available_ram()<512*1024**2:
                        raise RuntimeError('backend exited or critically low available RAM')
                    print(f'  {mode} / round {round_id+1}: prompt {i+1}, max {n}',flush=True)
                    rows.append(dict(prompt_index=i,limit=n,round=round_id,**complete(port,key,PROMPTS[i],n)))
            finally:
                if p.poll() is None:
                    if os.name=='nt':
                        try: subprocess.run(['taskkill','/PID',str(p.pid),'/T','/F'],capture_output=True,timeout=10)
                        except (OSError,subprocess.SubprocessError): pass
                    if p.poll() is None: p.terminate()
                    try: p.wait(timeout=10)
                    except subprocess.TimeoutExpired: p.kill(); p.wait(timeout=10)
        with path.open('rb') as log:
            evidence=log.read(2*1024*1024).decode(errors='replace')
        offloads=[int(x) for x in re.findall(r'offloaded\s+(\d+)/\d+\s+layers to GPU',evidence,re.I)]
    return dict(rows=rows,metrics=monitor.result(),offloaded_layers=max(offloads,default=None),
                gpu_offload_verified=bool(device and any(offloads)) if device else None)


def compare(a,b):
    index=lambda rows:{(r['round'],r['prompt_index'],r['limit']):r for r in rows}
    aa,bb=index(a),index(b)
    if not aa or aa.keys()!=bb.keys() or len(aa)!=len(a) or len(bb)!=len(b):
        raise ValueError('unpaired or duplicate results')
    pairs=[]
    for key,x in aa.items():
        y=bb[key]
        pairs.append(dict(case=key,speed_ratio=y['tokens_per_second']/x['tokens_per_second'],
            wall_ratio=y['wall_seconds']/x['wall_seconds'],text_equal=x['content_sha256']==y['content_sha256'],
            tokens_equal=x['token_ids']==y['token_ids'] if x['token_ids'] is not None and y['token_ids'] is not None else None,
            count_equal=x['predicted_n']==y['predicted_n']))
    return dict(pairs=pairs,median_speed_ratio=statistics.median(p['speed_ratio'] for p in pairs))


def discover_models():
    home=Path.home(); roots=[home/'OneDrive'/'Documenti'/'models',home/'OneDrive'/'Documents'/'models',
                           home/'Documents'/'models',home/'Documenti'/'models']
    found=[]
    for root in roots:
        try:
            for p in root.glob('*.gguf'):
                if p.is_file() and 0<p.stat().st_size<=4*GIB and p not in found: found.append(p)
        except OSError: pass
    return sorted(found,key=lambda p:('qwen2.5-3b-instruct-q4_k_m' not in p.name.lower(),p.name.lower()))


def choose_model():
    found=discover_models()
    for i,p in enumerate(found,1): print(i,p.name)
    answer=input('Modello [Invio = primo; numero o percorso]: ').strip().strip('"')
    if found and not answer: return found[0]
    if answer.isdigit() and 1<=int(answer)<=len(found): return found[int(answer)-1]
    return Path(answer)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',type=Path); p.add_argument('--server',type=Path)
    p.add_argument('--backend',choices=('cpu','cuda','vulkan'),default='cpu')
    p.add_argument('--all-strategies',action='store_true'); p.add_argument('--full',action='store_true')
    a=p.parse_args(); model=(a.model or choose_model()).resolve(strict=True)
    if model.suffix.lower()!='.gguf' or re.search(r'-\d{5}-of-\d{5}\.gguf$',model.name,re.I):
        p.error('GGUF singolo richiesto')
    with model.open('rb') as f:
        if f.read(4)!=b'GGUF': p.error('invalid GGUF header')
    preflight(model.stat().st_size,available_ram())
    default=Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'AI Orchestrator'/('runtime-modern' if a.backend=='cpu' else 'runtime-'+a.backend)/'llama-server.exe'
    binary=a.server or default
    if not binary.is_file(): binary=Path(input('Percorso llama-server fidato: ').strip().strip('"'))
    binary=binary.resolve(strict=True)
    print('Motore:',binary,'\nModello:',model)
    if input('Confermi file locali fidati? [s/N] ').lower()!='s': return
    output=Path('rd003-'+a.backend+'-'+time.strftime('%Y%m%d-%H%M%S')+'.json')
    result=dict(version='003',scope='isolated streaming pilot; not qualification',backend=a.backend,
                model_sha256=sha256_file(model),backend_sha256=sha256_file(binary),sessions=[],comparison={})
    with output.open('x',encoding='utf-8') as f:
        try:
            help_text=inspect(binary); modes=supported(help_text,a.all_strategies)
            device=select_device(binary,help_text,a.backend,model)
            result.update(device=device,modes=modes,cases=cases(a.full))
            for r in range(2):
                for mode in order(modes,r):
                    result['sessions'].append(dict(mode=mode,round=r,**run_session(binary,model,mode,device,cases(a.full),r)))
            rows=lambda mode:[row for s in result['sessions'] if s['mode']==mode for row in s['rows']]
            result['comparison']={m:compare(rows('none'),rows(m)) for m in modes[1:]}
            result['status']='MEASURED_NOT_QUALIFIED'
        except (Exception,KeyboardInterrupt) as exc:
            result['status']='FAILED_OR_SKIPPED'; result['error']=type(exc).__name__+': '+str(exc)[:300]
            print('Test interrotto:',result['error'])
        finally:
            json.dump(result,f,indent=2); f.write('\n'); print('Risultato:',output)


if __name__=='__main__': main()
