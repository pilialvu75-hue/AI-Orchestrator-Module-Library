import json
import unittest
from unittest.mock import patch
from pathlib import Path
from rd3 import cases, order, supported, command, stream_result, compare, select_device

HELP='--model --host --port --ctx-size --parallel --n-gpu-layers --api-key --spec-type none,ngram-simple,ngram-map-k4v --device --list-devices'

def sse(obj):
    return b'data: '+json.dumps(obj).encode()+b'\n'

class RD3Tests(unittest.TestCase):
    def test_matrix_order(self):
        self.assertEqual(cases(),[(0,128),(1,256),(2,512)])
        self.assertEqual(len(cases(True)),9)
        self.assertEqual(order(['none','ngram-simple'],1),['ngram-simple','none'])
    def test_exact_strategy_detection(self):
        self.assertEqual(supported(HELP,True),['none','ngram-simple','ngram-map-k4v'])
        with self.assertRaises(RuntimeError): supported('--model')
    def test_commands(self):
        cpu=command('s','m',123,'secret','none')
        self.assertEqual(cpu[cpu.index('--n-gpu-layers')+1],'0')
        gpu=command('s','m',123,'secret','ngram-simple','CUDA0')
        self.assertEqual(gpu[-2:],['--device','CUDA0'])
        with self.assertRaises(ValueError): command('s','m',123,'secret','draft-mtp')
    def test_stream_and_counters(self):
        rows=[b': ping\n',sse({'content':'a','tokens':[1]}),sse({'content':'b','tokens':[2]}),
              sse({'stop':True,'content':'','tokens':[],'timings':{'predicted_n':2,'predicted_per_second':4,'draft_n':3,'draft_n_accepted':1}})]
        r=stream_result(rows,0,10,clock=lambda:1)
        self.assertEqual(r['token_ids'],[1,2]); self.assertEqual(r['ttft_seconds'],1)
        self.assertEqual(r['draft_n_accepted'],1)
        with self.assertRaises(ValueError): stream_result(rows[:-1],0,10,clock=lambda:1)
        with self.assertRaises(TimeoutError): stream_result(rows,0,1,clock=lambda:2)
    def test_missing_counter_and_token_evidence(self):
        r=stream_result([sse({'content':'a'}),sse({'stop':True,'timings':{'predicted_n':1,'predicted_per_second':2}})],0,5,clock=lambda:1)
        self.assertIsNone(r['token_ids']); self.assertIsNone(r['draft_n'])
    def test_pairing(self):
        row=dict(round=0,prompt_index=0,limit=128,tokens_per_second=2,wall_seconds=1,content_sha256='a',token_ids=[1],predicted_n=1)
        r=compare([row],[dict(row,tokens_per_second=3)])
        self.assertEqual(r['median_speed_ratio'],1.5)
        with self.assertRaises(ValueError): compare([row,row],[row])
    @patch('rd3.gpu_info',return_value=None)
    def test_gpu_fails_closed(self,_):
        self.assertIsNone(select_device('fake',HELP,'cpu',Path('fake')))
        with self.assertRaises(RuntimeError): select_device('fake',HELP,'cuda',Path('fake'))

    def test_streaming_process_lifecycle(self):
        import os, sys, tempfile
        from rd3 import run_session
        if os.name!='posix': self.skipTest('mock executable uses POSIX shebang')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); model=root/'small.gguf'; model.write_bytes(b'GGUF')
            server=root/'fake-server'; pidfile=root/'pid'
            server.write_text('#!'+sys.executable+'\n'+"""import argparse,json,os
from pathlib import Path
from http.server import BaseHTTPRequestHandler,HTTPServer
p=argparse.ArgumentParser()
for key in ('model','host','port','ctx-size','parallel','n-gpu-layers','api-key','spec-type'):
    p.add_argument('--'+key)
a=p.parse_args()
Path(a.model).with_name('pid').write_text(str(os.getpid()))
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(b'{"status":"ok"}')
    def do_POST(self):
        if self.headers.get('Authorization')!='Bearer '+a.api_key:
            self.send_response(401); self.end_headers(); return
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert payload['stream'] and payload['cache_prompt'] is False
        self.send_response(200); self.send_header('Content-Type','text/event-stream'); self.end_headers()
        for item in ({'content':'mock','tokens':[1]}, {'stop':True,'content':'','tokens':[], 'timings':{'predicted_n':1,'predicted_per_second':1.0}}):
            self.wfile.write(('data: '+json.dumps(item)+chr(10)*2).encode()); self.wfile.flush()
HTTPServer((a.host,int(a.port)),Handler).serve_forever()
""")
            server.chmod(0o700)
            result=run_session(server,model,'none',None,[(0,128)],0)
            self.assertEqual(result['rows'][0]['token_ids'],[1])
            self.assertIsNone(result['rows'][0]['draft_n'])
            self.assertGreater(result['metrics']['ram_samples'],0)
            with self.assertRaises(ProcessLookupError): os.kill(int(pidfile.read_text()),0)

if __name__=='__main__': unittest.main()
