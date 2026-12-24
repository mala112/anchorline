"""Anchorline 的本机网页入口。只绑定 127.0.0.1，不联网，也不外发输入。"""
import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from .book import Book, Stale
from .comparison import compare
from .asof import screen

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE/'_web' if (PACKAGE/'_web').is_dir() else PACKAGE.parent/'web'
EXAMPLES = PACKAGE/'_examples' if (PACKAGE/'_examples').is_dir() else PACKAGE.parent/'examples'

class Handler(BaseHTTPRequestHandler):
    server_version = 'Anchorline/0.3'
    def log_message(self, *args):
        return
    def local(self):
        return self.headers.get('Host') == f'127.0.0.1:{self.server.server_port}'
    def send_json(self, code, value):
        raw=json.dumps(value,ensure_ascii=False).encode('utf-8')
        self.send_response(code); self.send_header('Content-Type','application/json; charset=utf-8')
        self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw)
    def do_GET(self):
        if not self.local(): return self.send_json(403,{'error':'仅允许本机访问。'})
        path=unquote(urlsplit(self.path).path); book=self.server.book
        try:
            if path=='/api/state': return self.send_json(200,book.snapshot())
            if path in ('/api/comparison-example','/api/asof-example'):
                name='asof.json' if path=='/api/asof-example' else 'comparison.json'
                return self.send_json(200,json.loads((EXAMPLES/name).read_text(encoding='utf-8')))
            if path=='/api/export': return self.send_json(200,book.export())
            if path.startswith('/api/history/'):
                return self.send_json(200,book.history(path.rsplit('/',1)[-1]))
            if path=='/' or path=='/index.html':
                raw=(ROOT/'index.html').read_bytes(); self.send_response(200); self.send_header('Content-Type','text/html; charset=utf-8'); self.send_header('Content-Length',str(len(raw))); self.end_headers(); self.wfile.write(raw); return
            target=(ROOT/path.lstrip('/')).resolve()
            if target.is_relative_to(ROOT.resolve()) and target.is_file() and target.suffix in {'.css','.js'}:
                raw=target.read_bytes();self.send_response(200);self.send_header('Content-Type',mimetypes.guess_type(str(target))[0]+'; charset=utf-8');self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw);return
        except (ValueError,KeyError,OSError): pass
        return self.send_json(404,{'error':'没有找到页面。'})
    def do_POST(self):
        if not self.local() or self.headers.get('Content-Type','').split(';',1)[0]!='application/json': return self.send_json(403,{'error':'仅接受本机 JSON 请求。'})
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=96*1024: return self.send_json(413,{'error':'请求太大。'})
            data=json.loads(self.rfile.read(length)); book=self.server.book
            if self.path=='/api/compare':return self.send_json(200,compare(data))
            if self.path=='/api/asof':return self.send_json(200,screen(data))
            result=book.trial(data) if self.path=='/api/trial' else book.event(data) if self.path=='/api/event' else None
            if result is None:return self.send_json(404,{'error':'没有找到接口。'})
            return self.send_json(200,result)
        except Stale as exc:return self.send_json(409,{'error':str(exc)})
        except (ValueError,KeyError,TypeError, json.JSONDecodeError) as exc:return self.send_json(400,{'error':str(exc)})

class Server(ThreadingHTTPServer):
    allow_reuse_address=True
    def __init__(self,port,db):
        self.book=Book(db);super().__init__(('127.0.0.1',port),Handler)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--port',type=int,default=18735);p.add_argument('--db',type=Path,default=Path.cwd()/'anchorline.sqlite3');a=p.parse_args()
    with Server(a.port,a.db) as server:
        print(f'http://127.0.0.1:{a.port}/',flush=True);server.serve_forever()
if __name__=='__main__':main()
