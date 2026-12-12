"""Serve only bundled map assets on loopback, giving SDKs a browser origin."""
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer


class MapHandler(SimpleHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def list_directory(self, path):
        self.send_error(403)
        return None


class MapAssetServer:
    def __init__(self, directory):
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(MapHandler, directory=str(directory)))
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/live_map.html'

    def close(self):
        self.server.shutdown()
        self.server.server_close()
