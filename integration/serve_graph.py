"""Loopback-only, read-only preview of Graphify's official HTML export."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
import argparse

ROOT = Path(__file__).resolve().parents[1]
FILES = {'/': ('graphify-out/graph.html', 'text/html; charset=utf-8'),
         '/graph.html': ('graphify-out/graph.html', 'text/html; charset=utf-8'),
         '/assets/vis-network.min.js': ('runtime/assets/vis-network.min.js', 'application/javascript'),
         '/GRAPH_REPORT.md': ('graphify-out/GRAPH_REPORT.md', 'text/plain; charset=utf-8')}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        item = FILES.get(urlsplit(self.path).path)
        if item is None:
            self.send_error(404)
            return
        path, content_type = item
        raw = (ROOT / path).read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.end_headers()
        self.wfile.write(raw)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    ROOT = args.root.resolve()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Official Graphify graph: http://127.0.0.1:{args.port}/', flush=True)
    server.serve_forever()
