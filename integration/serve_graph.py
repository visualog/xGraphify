"""Loopback-only, read-only preview of Graphify's official HTML export."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs
import argparse
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import activity
import live_preview
import workspace

MIRROR = None
SOURCE_ROOT = None
APP_SNAPSHOT = None
SUPERVISION_LINK = None
ASSETS = Path(__file__).resolve().parent

ROOT = Path(__file__).resolve().parents[1]
FILES = {'/': ('graphify-out/graph.html', 'text/html; charset=utf-8'),
         '/graph.html': ('graphify-out/graph.html', 'text/html; charset=utf-8'),
         '/assets/vis-network.min.js': ('runtime/assets/vis-network.min.js', 'application/javascript'),
         '/GRAPH_REPORT.md': ('graphify-out/GRAPH_REPORT.md', 'text/plain; charset=utf-8')}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        authority = '127.0.0.1:' + str(self.server.server_port)
        if self.headers.get('Host') != authority:
            self.send_error(403)
            return
        route = urlsplit(self.path).path
        query = parse_qs(urlsplit(self.path).query)
        if self.headers.get('Origin') not in (None, 'http://' + authority):
            self.send_error(403)
            return
        static = {'/': ('workspace.html', 'text/html; charset=utf-8'),
                  '/workspace.css': ('workspace.css', 'text/css; charset=utf-8'),
                  '/workspace_ui.js': ('workspace_ui.js', 'application/javascript'),
                  '/supervision.js': ('supervision.js', 'application/javascript'),
                  '/workspace_state.js': ('workspace_state.js', 'application/javascript'),
                  '/project_activity.js': ('project_activity.js', 'application/javascript')}
        if route in static:
            path, kind = static[route]
            self.respond((ASSETS / path).read_bytes(), kind)
            return
        if route.startswith('/api/') and route != '/api/activity':
            try:
                root = SOURCE_ROOT or ROOT
                pid = query.get('project', [''])[0]
                if route == '/api/workspace':
                    if MIRROR:
                        MIRROR.refresh()
                    payload = workspace.projection(root, APP_SNAPSHOT, SUPERVISION_LINK)
                    payload['scope'] += ' · 화면 버전 ' + workspace.project_activity.UI_VERSION + ' (활동 영역이 없으면 최신 화면을 새로 여세요)'
                elif route == '/api/project':
                    payload = workspace.project_detail(root, pid)
                elif route == '/api/files':
                    payload = workspace.file_list(root, pid, query.get('folder', [''])[0])
                elif route == '/api/source':
                    payload = workspace.backend.open_source(root, pid, query.get('path', [''])[0], 1, 80)
                elif route == '/api/search':
                    term = query.get('q', [''])[0].strip()
                    if not term or len(term) > 120 or not pid:
                        raise ValueError('Bounded project search required')
                    payload = workspace.backend.search(root, term, project=pid, include_candidates=query.get('candidates') == ['true'], limit=5)
                elif route == '/api/lesson':
                    payload = activity.canonical(root, query.get('id', [''])[0], query.get('sha', [''])[0])
                else:
                    self.send_error(404)
                    return
                self.respond(json.dumps(payload, ensure_ascii=True).encode(), 'application/json')
            except (ValueError, KeyError, TypeError) as error:
                self.send_error(409 if 'SHA' in str(error) or 'changed' in str(error) else 400, 'Invalid or changed local evidence')
            except Exception:
                self.send_error(503, 'Local projection unavailable')
            return
        if urlsplit(self.path).path == '/api/activity':
            if self.headers.get('Origin') not in (None, 'http://' + authority):
                self.send_error(403)
                return
            try:
                after = int(parse_qs(urlsplit(self.path).query).get('after', ['0'])[0])
                if after < 0:
                    raise ValueError('Invalid cursor')
                if MIRROR:
                    MIRROR.refresh()
                payload = activity.view(SOURCE_ROOT or ROOT, after)
                if MIRROR:
                    payload['config'] = {'dataset':'codex-desktop-live', 'notice':'새 프런트 clarity-20261023-v3 사용 가능 · 상단 활동 영역이 없으면 xGraphify를 새로 여세요 · 앱 상태 수신과 화면 버전은 별개 · 원문/규칙/전역 설정 보존'}
                raw = json.dumps(payload, ensure_ascii=True).encode()
            except Exception:
                self.send_error(503, 'Local activity unavailable')
                return
            self.respond(raw, 'application/json')
            return
        item = FILES.get(urlsplit(self.path).path)
        if item is None:
            self.send_error(404)
            return
        path, content_type = item
        if MIRROR and path == 'graphify-out/graph.html':
            try:
                MIRROR.refresh()
            except Exception:
                self.send_error(503, 'Live graph cache unavailable')
                return
        raw = (ROOT / path).read_bytes()
        self.respond(raw, content_type)

    def log_message(self, format, *args):
        # Search text and query parameters never enter access logs.
        sys.stderr.write('local-http ' + self.command + ' ' + urlsplit(self.path).path + '\n')

    def respond(self, raw, content_type):
        self.send_response(200)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8768)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--source-root', type=Path, help='Readonly live graph/journal root; --root is the separate HTML cache')
    parser.add_argument('--app-snapshot', type=Path, help='Dedicated supported-tool metadata snapshot; collection is external to HTTP')
    parser.add_argument('--supervision-project', help='Exact registered Graphify project ID')
    parser.add_argument('--supervision-config', type=Path, help='Explicit Codex automation.toml for the supervisor')
    parser.add_argument('--supervision-receipt', type=Path, help='Optional minimized supervisor run receipt')
    parser.add_argument('--supervision-label', help='Short display label for the supervisor chat')
    args = parser.parse_args()
    if bool(args.supervision_project) != bool(args.supervision_config) or ((args.supervision_receipt or args.supervision_label) and not args.supervision_config):
        parser.error('Supervision requires both --supervision-project and --supervision-config')
    if args.supervision_label and (len(args.supervision_label) > 40 or not args.supervision_label.isprintable()):
        parser.error('Supervision label must be a short printable string')
    if args.supervision_config:
        SUPERVISION_LINK = (args.supervision_project, args.supervision_config, args.supervision_receipt, args.supervision_label)
    ROOT = args.root.resolve()
    APP_SNAPSHOT = args.app_snapshot
    if args.source_root:
        SOURCE_ROOT = args.source_root.resolve()
        MIRROR = live_preview.Mirror(SOURCE_ROOT, ROOT)
        MIRROR.refresh()
    server = ThreadingHTTPServer(('127.0.0.1', args.port), Handler)
    print(f'Official Graphify graph: http://127.0.0.1:{args.port}/', flush=True)
    server.serve_forever()
