import unittest, arena

class Tests(unittest.TestCase):
    def test_fit(self):
        self.assertFalse(arena.fit(2,4096))
        self.assertEqual(arena.fit(16,4096)[-1][0],'qwen2.5:14b')
    def test_scores(self):
        tasks=[dict(prompt='Capital of Italy',answer=' rome ')]
        self.assertEqual(arena.benchmark(['B','A'],tasks,arena.demo)[0][:2],('A',100))
    def test_latency(self):
        calls=[]
        def ask(m,p):
            calls.append(p)
            return 'ok'
        rows=arena.benchmark(['a','b'],[dict(prompt='x',answer='ok')],ask,iter([0,2,2,3]).__next__)
        self.assertEqual(calls,['x','x'])
        self.assertEqual(rows[0],('b',100,1000))

    def test_local_response(self):
        from unittest.mock import patch
        import io,json
        with patch.object(arena.http.client,'HTTPConnection') as conn:
            reply=io.BytesIO(b'{"response":"15"}')
            reply.status=200
            conn.return_value.getresponse.return_value=reply
            self.assertEqual(arena.generate('tiny','7 + 8'),'15')
            self.assertEqual(conn.call_args.args,('127.0.0.1',11434))
            self.assertEqual(json.loads(conn.return_value.request.call_args.args[2])['model'],'tiny')

    def test_adapter(self):
        from http.server import BaseHTTPRequestHandler,HTTPServer
        from threading import Thread
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_GET(self):
                self.send_response(200 if self.path=='/api/tags' else 404)
                self.end_headers()
                self.wfile.write(b'{"models":[{"name":"demo","size":12},{"name":"remote","remote_host":"example.invalid"},{"name":"a:cloud"}]}')
        with HTTPServer(('127.0.0.1',0),Handler) as server:
            t=Thread(target=server.handle_request,daemon=True)
            t.start()
            self.assertEqual(arena.installed(server.server_port),{'demo':12})
            t.join(3)

unittest.main()
