"""Local CEMS HTTP server. Run: python backend/server.py --seed"""
import argparse
import json
import logging
import os
from pathlib import Path
import sqlite3
import socket
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from store import Store, ROOT, Invalid, Conflict, identifier


class DashboardServer(ThreadingHTTPServer):
    def server_bind(self):
        # Windows SO_REUSEADDR permits a second server to steal the same port.
        # Reject it before starting a second MQTT client with the shared ID.
        if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
            self.allow_reuse_address = False
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def load_env():
    path = ROOT / '.env'
    if path.exists():
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            if line.strip() and not line.lstrip().startswith('#') and '=' in line:
                key, value = line.split('=', 1)
                os.environ.setdefault(key.strip(), value.strip())


def handler_for(store, influx):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(ROOT.parent / 'frontend'), **kwargs)

        def reply(self, code, data):
            body = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
            self.send_response(code)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            parsed = urlsplit(self.path)
            if not parsed.path.startswith('/api/'):
                if parsed.path == '/':
                    self.path = '/index.html'
                if parsed.path in ('/database.html','/frontend','/frontend/','/frontend/index.html'):
                    self.send_response(302)
                    self.send_header('Location', '/index.html' + ('?' + parsed.query if parsed.query else ''))
                    self.end_headers()
                    return
                return super().do_GET()
            try:
                if parsed.path == '/api/snapshot':
                    result = store.snapshot()
                    result['influx_configured'] = bool(influx.token)
                    return self.reply(200, result)
                if parsed.path == '/api/history':
                    args = parse_qs(parsed.query)
                    sensor_id = identifier(args.get('sensor_id', [''])[0])
                    hours = int(args.get('hours', ['24'])[0])
                    method = args.get('method', ['raw'])[0]
                    if hours not in (1,24,168) or method not in ('raw','60s','300s'):
                        raise Invalid('Invalid history range or aggregation method.')
                    sample = store.sample_history(sensor_id, hours, method)
                    if sample is not None:
                        return self.reply(200, sample)
                    return self.reply(200, {'rows': influx.history(sensor_id, hours, method)})
                self.reply(404, {'error': 'Unknown API route.'})
            except (Invalid, ValueError) as exc:
                self.reply(400, {'error': str(exc)})
            except Exception:
                logging.exception('Read failed')
                self.reply(503, {'error': 'Storage unavailable. Check InfluxDB configuration/service and retry.'})

        def do_POST(self):
            self.mutate()

        def do_PATCH(self):
            self.mutate()

        def mutate(self):
            # Same-origin JSON only, loopback binding. No device secrets in the browser.
            origin = self.headers.get('Origin')
            if origin and origin != 'http://' + self.headers.get('Host', ''):
                return self.reply(403, {'error': 'Cross-origin writes are not allowed.'})
            if self.headers.get_content_type() != 'application/json':
                return self.reply(415, {'error': 'Use application/json.'})
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 65536:
                    return self.reply(413, {'error': 'Body must be 1–65536 bytes.'})
                raw = self.rfile.read(length)
                path = urlsplit(self.path).path.strip('/').split('/')
                if path == ['api','ingest'] and self.command == 'POST':
                    return self.reply(202, store.ingest(raw))
                data = json.loads(raw)
                if len(path) == 5 and path[:2] == ['api','nodes'] and path[3] == 'actuators' and self.command == 'POST':
                    return self.reply(200, store.control_actuator(identifier(path[2]), path[4], data))
                if len(path) == 4 and path[:2] == ['api','sites'] and path[3] == 'settings' and self.command == 'POST':
                    return self.reply(200, store.save_site_settings(path[2], data))
                if len(path) == 4 and path[:2] == ['api','alerts'] and path[3] == 'acknowledge' and self.command == 'POST':
                    return self.reply(200, store.acknowledge(identifier(path[2])))
                if len(path) == 4 and path[:2] == ['api','alerts'] and path[3] == 'clear' and self.command == 'POST':
                    return self.reply(200, store.clear_alert(identifier(path[2]), data))
                if len(path) in (3,4) and path[:2] == ['api','records']:
                    if self.command == 'POST' and len(path) == 3:
                        return self.reply(201, store.metadata(path[2], data))
                    if self.command == 'PATCH' and len(path) == 4:
                        return self.reply(200, store.metadata(path[2], data, identifier(path[3])))
                self.reply(404, {'error': 'Unknown API route.'})
            except Conflict as exc:
                self.reply(409, {'error': str(exc)})
            except sqlite3.IntegrityError:
                self.reply(409, {'error': 'Record conflicts with a required field, unique ID/name, relationship or integrity rule.'})
            except (Invalid, ValueError, TypeError) as exc:
                self.reply(400, {'error': str(exc)})
            except Exception:
                logging.exception('Write failed')
                self.reply(503, {'error': 'Database write failed; no partial message was committed. Retry.'})
    return Handler


def main():
    load_env()
    from influx import Influx
    parser = argparse.ArgumentParser()
    parser.add_argument('--seed', action='store_true', help='Seed two demo inventories, without telemetry')
    parser.add_argument('--seed-samples', action='store_true', help='Add the stored 240-site sample fleet once, preserving edits')
    parser.add_argument('--port', type=int, default=int(os.getenv('PORT', '8765')))
    parser.add_argument('--no-mqtt', action='store_true', help='Run dashboard/HTTP only')
    args = parser.parse_args()
    store, influx = Store(), Influx()
    if args.seed:
        store.seed()
    if args.seed_samples:
        from sample_data import seed_samples
        print(seed_samples(store), flush=True)
    stop = threading.Event()
    def worker():
        while not stop.is_set():
            try:
                influx.flush(store)
            except Exception:
                logging.exception('Outbox worker failed; retained records will retry')
            stop.wait(5)
    try:
        server = DashboardServer(('127.0.0.1', args.port), handler_for(store, influx))
    except OSError as exc:
        parser.exit(1, f'Cannot start dashboard on port {args.port}: {exc}. '
                    'Check whether the server is already running.\n')
    logging.basicConfig(level=logging.INFO)
    threading.Thread(target=worker, daemon=True).start()
    mqtt_worker = None
    if not args.no_mqtt:
        from mqtt_ingest import run
        mqtt_worker = threading.Thread(target=run, args=(stop, store), daemon=True)
        mqtt_worker.start()
        print('MQTT ingestion started (broker must be running separately).', flush=True)
    print(f'CEMS database dashboard: http://127.0.0.1:{args.port}/', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        server.server_close()
        if mqtt_worker is not None:
            mqtt_worker.join(timeout=3)


if __name__ == '__main__':
    main()
