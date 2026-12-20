import os
import socket
import threading
import webbrowser

import uvicorn

from .api import app

if __name__ == "__main__":
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", int(os.environ.get("MERIDIAN_PORT", "0"))))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        print("Meridian", url, flush=True)
        if not os.getenv("MERIDIAN_HEADLESS"):
            threading.Timer(1.5, webbrowser.open, args=[url]).start()
        uvicorn.Server(uvicorn.Config(app, access_log=False)).run(sockets=[sock])
