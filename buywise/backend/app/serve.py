"""Start BuyWise and open it in the browser."""

import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from app.api.main import create_app
from app.config import FRONTEND_DIR

HOST = "127.0.0.1"
PORT = 8000
ADDRESS = f"http://{HOST}:{PORT}"


def port_in_use() -> bool:
    with socket.socket() as test:
        test.settimeout(1)
        return test.connect_ex((HOST, PORT)) == 0


def open_when_ready() -> None:
    for _ in range(600):
        if port_in_use():
            webbrowser.open(ADDRESS)
            return
        time.sleep(0.5)


def main() -> None:
    if port_in_use():
        sys.exit(f"Port {PORT} is in use. BuyWise may already be running at {ADDRESS}")
    if not FRONTEND_DIR.exists():
        sys.exit("The interface has not been built. Start BuyWise with start.bat")
    print(f"Starting BuyWise at {ADDRESS}. The first start takes longer. Press Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()
    uvicorn.run(create_app(), host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()
