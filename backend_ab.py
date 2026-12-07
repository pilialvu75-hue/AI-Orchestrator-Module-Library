"""Isolated llama-server A/B runner. No model or executable downloads."""
import argparse
import ctypes
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import socket
import statistics
import subprocess
import tempfile
import time
import urllib.error
import urllib.request

GIB = 1024**3
PROMPTS = (
    'Continue the pattern with 20 more lines:\nitem_01 = 1\nitem_02 = 2\nitem_03 = 3\nitem_04 = 4\n',
    'Explain in Italian, in three short sentences, how a cache differs from persistent storage.\nRisposta:',
    'Complete this Python function with a docstring and tests:\ndef sum_even(values):\n',
)


def available_ram():
    if platform.system() == 'Windows':
        class MemoryStatus(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ('total_phys', 'avail_phys',
                'total_page', 'avail_page', 'total_virtual', 'avail_virtual', 'extended')]
        state = MemoryStatus()
        state.length = ctypes.sizeof(state)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(state)):
            raise RuntimeError('cannot query Windows available memory')
        return state.avail_phys
    if platform.system() == 'Linux':
        match = re.search(r'^MemAvailable:\s+(\d+)\s+kB', Path('/proc/meminfo').read_text(), re.M)
        if match:
            return int(match.group(1))*1024
    raise RuntimeError('memory preflight not supported on this OS')


def clean_env():
    return {k:v for k,v in os.environ.items() if not k.upper().startswith('LLAMA_ARG_')}


def preflight(model_bytes, available):
    if not 0 < model_bytes <= 4*GIB:
        raise ValueError('only GGUF files up to 4 GiB for this CPU-only pilot')
    if available < model_bytes + 2*GIB:
        raise MemoryError('available RAM below conservative file-size + 2 GiB floor')


def has_flag(help_text, flag):
    return bool(re.search(r'(?<![\w-])'+re.escape(flag)+r'(?![\w-])',help_text))


def check_help(help_text):
    needed = ('--model','--host','--port','--ctx-size','--parallel','--n-gpu-layers',
              '--api-key','--spec-type')
    missing = [flag for flag in needed if not has_flag(help_text,flag)]
    if missing or not re.search(r'\bngram-simple\b', help_text):
        raise RuntimeError('unsupported backend options: '+', '.join(missing or ['ngram-simple']))


def build_command(binary,model,port,key,variant):
    if variant not in ('none','ngram-simple'):
        raise ValueError('unsupported variant')
    return [str(binary),'--model',str(model),'--host','127.0.0.1','--port',str(port),
            '--ctx-size','1024','--parallel','1','--n-gpu-layers','0','--api-key',key,
            '--spec-type',variant]


def request_json(port, key, path, body=None, timeout=5):
    if path not in ('/health','/completion'):
        raise ValueError('unsupported endpoint')
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f'http://127.0.0.1:{port}{path}',data=data,
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    # Explicitly bypass environment proxy settings for loopback requests.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            raise ValueError('redirect rejected')
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    with opener.open(req,timeout=timeout) as response:
        raw=response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:
        raise ValueError('unexpectedly large response')
    return json.loads(raw)


def summarize_response(result, elapsed):
    if not isinstance(result,dict) or 'error' in result or not isinstance(result.get('content'),str):
        raise ValueError('invalid completion response')
    timings=result.get('timings')
    if not isinstance(timings,dict):
        raise ValueError('missing backend timing evidence')
    count=timings.get('predicted_n')
    rate=timings.get('predicted_per_second')
    if not isinstance(count,int) or isinstance(count,bool) or count<=0:
        raise ValueError('no generated tokens')
    if not isinstance(rate,(int,float)) or isinstance(rate,bool) or not 0<rate<float('inf'):
        raise ValueError('invalid generation rate')
    content=result['content']
    tokens=result.get('tokens')
    return dict(content_sha256=hashlib.sha256(content.encode()).hexdigest(),
                token_ids=tokens if isinstance(tokens,list) and tokens else None,
                predicted_n=count,tokens_per_second=rate,wall_seconds=elapsed,
                prompt_ms=timings.get('prompt_ms'),predicted_ms=timings.get('predicted_ms'))


def one_completion(port,key,prompt,request_timeout):
    start=time.monotonic()
    result=request_json(port,key,'/completion',dict(prompt=prompt,n_predict=64,
        temperature=0,seed=42,cache_prompt=False,stream=False,return_tokens=True),request_timeout)
    return summarize_response(result,time.monotonic()-start)


def run_variant(binary,model,variant,repeat,load_timeout,request_timeout,logpath):
    preflight(model.stat().st_size,available_ram())
    with socket.socket() as reservation:
        reservation.bind(('127.0.0.1',0))
        port=reservation.getsockname()[1]
    key=secrets.token_urlsafe(24)
    with Path(logpath).open('wb') as log:
        process=subprocess.Popen(build_command(binary,model,port,key,variant),
            stdout=log,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,env=clean_env())
        try:
            start=time.monotonic()
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f'backend exited: {process.returncode}')
                if time.monotonic()-start>load_timeout:
                    raise TimeoutError('model load timeout')
                try:
                    if request_json(port,key,'/health').get('status')=='ok':
                        break
                except (OSError,ValueError,urllib.error.URLError):
                    pass
                time.sleep(.25)
            # Warm-up excluded from comparison.
            one_completion(port,key,'Complete: 1, 2, 3,',request_timeout)
            rows=[]
            for i,prompt in enumerate(PROMPTS):
                for j in range(repeat):
                    if process.poll() is not None:
                        raise RuntimeError('backend exited before completion')
                    rows.append(dict(prompt_index=i,repeat=j,**one_completion(port,key,prompt,request_timeout)))
            return rows
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)


def compare(baseline,variant):
    if not baseline or len(baseline)!=len(variant):
        raise ValueError('unpaired benchmark')
    pairs=[]
    for a,b in zip(baseline,variant):
        if (a['prompt_index'],a['repeat'])!=(b['prompt_index'],b['repeat']):
            raise ValueError('mismatched benchmark order')
        token_equal=None if a['token_ids'] is None or b['token_ids'] is None else a['token_ids']==b['token_ids']
        pairs.append(dict(prompt_index=a['prompt_index'],repeat=a['repeat'],
            baseline_tps=a['tokens_per_second'],variant_tps=b['tokens_per_second'],
            speed_ratio=b['tokens_per_second']/a['tokens_per_second'],
            text_equal=a['content_sha256']==b['content_sha256'],token_equal=token_equal,
            count_equal=a['predicted_n']==b['predicted_n']))
    return dict(pairs=pairs,median_speed_ratio=statistics.median(p['speed_ratio'] for p in pairs),
                all_text_equal=all(p['text_equal'] for p in pairs),
                all_token_ids_equal=all(p['token_equal'] is True for p in pairs) if all(p['token_equal'] is not None for p in pairs) else None,
                all_counts_equal=all(p['count_equal'] for p in pairs))


def sha256_file(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(1024*1024):
            h.update(chunk)
    return h.hexdigest()


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--server',type=Path,help='trusted local llama-server executable')
    p.add_argument('--model',type=Path,help='existing local GGUF, max 4 GiB')
    p.add_argument('--interactive',action='store_true',help='ask for local file paths')
    p.add_argument('--repeat',type=int,choices=(1,2,3),default=2)
    p.add_argument('--load-timeout',type=int,default=180)
    p.add_argument('--request-timeout',type=int,default=120)
    p.add_argument('--output',type=Path,default=Path('backend-ab-result.json'))
    a=p.parse_args()
    if a.interactive:
        if a.server is None:
            a.server=Path(input('Percorso llama-server.exe (trascina qui il file): ').strip().strip(chr(34)))
        if a.model is None:
            a.model=Path(input('Percorso modello GGUF (trascina qui il file): ').strip().strip(chr(34)))
        if a.output==Path('backend-ab-result.json'):
            a.output=Path('backend-ab-'+time.strftime('%Y%m%d-%H%M%S')+'.json')
    if a.server is None or a.model is None:
        p.error('supply --server and --model or use --interactive')
    binary=a.server.resolve(strict=True)
    model=a.model.resolve(strict=True)
    if not binary.is_file() or not model.is_file() or model.suffix.lower()!='.gguf':
        p.error('supply a local executable and GGUF file')
    if re.search(r'-\d{5}-of-\d{5}\.gguf$', model.name, re.I):
        p.error('split GGUF unsupported by this pilot')
    with model.open('rb') as f:
        if f.read(4)!=b'GGUF':
            p.error('invalid GGUF header')
    if a.load_timeout<=0 or a.request_timeout<=0 or a.output.resolve() in (binary,model):
        p.error('invalid timeout or output path')
    preflight(model.stat().st_size,available_ram())
    info=subprocess.run([str(binary),'--help'],capture_output=True,text=True,errors='replace',timeout=30,env=clean_env())
    if info.returncode!=0:
        raise RuntimeError('backend help failed')
    check_help(info.stdout+'\n'+info.stderr)
    result=dict(scope='CPU-only local backend A/B; not device certification',model_sha256=sha256_file(model),
                backend_sha256=sha256_file(binary),platform=platform.platform(),repeat=a.repeat)
    # New output only: never overwrite existing files.
    with a.output.open('x',encoding='utf-8') as output:
        try:
            with tempfile.TemporaryDirectory() as td:
                result['baseline']=run_variant(binary,model,'none',a.repeat,a.load_timeout,a.request_timeout,Path(td)/'baseline.log')
                result['ngram']=run_variant(binary,model,'ngram-simple',a.repeat,a.load_timeout,a.request_timeout,Path(td)/'ngram.log')
                result['comparison']=compare(result['baseline'],result['ngram'])
                result['status']='MEASURED_NOT_QUALIFIED'
        except (Exception,KeyboardInterrupt) as exc:
            result['status']='FAILED_OR_INTERRUPTED'
            result['error']=type(exc).__name__
            raise
        finally:
            json.dump(result,output,indent=2)
            output.write('\n')
    print(a.output)


if __name__=='__main__':
    main()
