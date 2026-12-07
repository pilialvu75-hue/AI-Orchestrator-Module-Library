import unittest
from backend_ab import GIB,preflight,build_command,check_help,summarize_response,compare

class BackendABTests(unittest.TestCase):
    def test_preflight(self):
        preflight(2*GIB,5*GIB)
        with self.assertRaises(MemoryError):
            preflight(2*GIB,3*GIB)
        with self.assertRaises(ValueError):
            preflight(5*GIB,12*GIB)
    def test_command_is_cpu_loopback(self):
        c=build_command('server','my model.gguf',1234,'secret','ngram-simple')
        self.assertEqual(c[c.index('--host')+1],'127.0.0.1')
        self.assertEqual(c[c.index('--n-gpu-layers')+1],'0')
        self.assertIn('my model.gguf',c)
        with self.assertRaises(ValueError):
            build_command('server','model',1234,'secret','draft-mtp')
    def test_options(self):
        check_help('--model --host --port --ctx-size --parallel --n-gpu-layers --api-key --spec-type none,ngram-simple')
        with self.assertRaises(RuntimeError):
            check_help('--model --spec-type draft-mtp')
    def test_pairing_and_evidence(self):
        def row(text,tps,ids):
            return dict(prompt_index=0,repeat=0,**summarize_response({'content':text,'tokens':ids,
                'timings':{'predicted_n':2,'predicted_per_second':tps}},1.0))
        a=row('abc',2,[1,2]); b=row('abc',4,[1,2])
        r=compare([a],[b]); self.assertEqual(r['median_speed_ratio'],2); self.assertTrue(r['all_token_ids_equal'])
        self.assertFalse(compare([a],[row('xyz',4,[3,4])])['all_text_equal'])
        self.assertIsNone(compare([a],[row('abc',4,[])])['all_token_ids_equal'])
        with self.assertRaises(ValueError):
            compare([a],[])
        with self.assertRaises(ValueError):
            summarize_response({'content':'x','timings':{'predicted_n':0,'predicted_per_second':1}},1)

    def test_process_lifecycle_with_mock_backend(self):
        import os
        import sys
        import tempfile
        from pathlib import Path
        from backend_ab import run_variant, compare
        if os.name!='posix':
            self.skipTest('mock executable uses POSIX shebang')
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); model=root/'small.gguf'; model.write_bytes(b'GGUF')
            server=root/'fake-server'
            server.write_text('#!'+sys.executable+'\n'+'''import argparse,json,os
from http.server import BaseHTTPRequestHandler,HTTPServer
p=argparse.ArgumentParser()
for key in ('model','host','port','ctx-size','parallel','n-gpu-layers','api-key','spec-type'):
    p.add_argument('--'+key)
a=p.parse_args()
print(os.getpid(),flush=True)
class Handler(BaseHTTPRequestHandler):
    def respond(self, obj, code=200):
        self.send_response(code); self.end_headers(); self.wfile.write(json.dumps(obj).encode())
    def do_GET(self):
        self.respond({'status':'ok'})
    def do_POST(self):
        if self.headers.get('Authorization')!='Bearer '+a.api_key:
            self.respond({'error':'unauthorized'},401); return
        payload=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        assert payload['cache_prompt'] is False and payload['n_predict']==64
        self.respond({'content':'mock','tokens':[1,2], 'timings':{'predicted_n':2,'predicted_per_second':1.0}})
HTTPServer((a.host,int(a.port)),Handler).serve_forever()
''')
            server.chmod(0o700)
            # This exercises the launcher against an explicit mock, not real inference.
            a=run_variant(server,model,'none',1,5,5,root/'a.log')
            b=run_variant(server,model,'ngram-simple',1,5,5,root/'b.log')
            self.assertTrue(compare(a,b)['all_token_ids_equal'])
            for log in ('a.log','b.log'):
                pid=int((root/log).read_text().splitlines()[0])
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid,0)
