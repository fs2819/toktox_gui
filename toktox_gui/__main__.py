"""toktox-gui [run.nc] [--browser] [--port N]

Opens the viewer in its own window (pywebview), or with --browser serves it for a browser tab.
"""
import argparse
import socket
import sys
import threading
import time
from pathlib import Path

from . import app as app_module


def main():
    parser = argparse.ArgumentParser(prog="toktox-gui", description="Visualize a TokaMaker+TORAX IMAS .nc run.")
    parser.add_argument("path", nargs="?", help="run to open (an IMAS netCDF file from toktox_imas)")
    parser.add_argument("--browser", action="store_true", help="serve for a browser tab instead of a window")
    parser.add_argument("--port", type=int, default=8050)
    args = parser.parse_args()

    path = str(Path(args.path).expanduser().resolve()) if args.path else None
    if path is not None:
        app_module.get_run(path)  # read it now, so a bad file fails here with a traceback
        app_module.remember(path)
    url = f"http://127.0.0.1:{args.port}"

    if args.browser:
        dash_app = app_module.create_app(path)
        print(f"toktox-gui: open {url}")
        dash_app.run(port=args.port, debug=False)
        return

    # A second window gets its own server: take a free port if the requested one is in use.
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", args.port)) == 0:
            with socket.socket() as free:
                free.bind(("127.0.0.1", 0))
                args.port = free.getsockname()[1]
            url = f"http://127.0.0.1:{args.port}"

    import webview
    title = f"toktox: {Path(path).name}" if path else "toktox"
    window = webview.create_window(title, url, width=1680, height=1000, min_size=(1100, 700))
    app_module.NATIVE["window"] = window
    dash_app = app_module.create_app(path)
    threading.Thread(target=dash_app.run, kwargs=dict(port=args.port, debug=False), daemon=True).start()
    while True:  # the window loads the URL as soon as webview.start() runs
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", args.port)) == 0:
                break
        time.sleep(0.05)
    icon = Path(app_module.__file__).parent / "assets/icon.png"
    if sys.platform == "darwin":  # pywebview's icon= reaches only GTK and Qt; on macOS set the Dock icon directly
        import AppKit
        AppKit.NSApplication.sharedApplication().setApplicationIconImage_(
            AppKit.NSImage.alloc().initWithContentsOfFile_(str(icon)))
    webview.start(icon=str(icon))


if __name__ == "__main__":
    main()
