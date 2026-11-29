"""Ponto de entrada: `uv run phonedeck` ou `python -m phonedeck`."""

from __future__ import annotations

import argparse
import io
import sys

from .config import LOG_FILE, ensure_data_dir, get_token, load_config


def _setup_output() -> None:
    # pythonw (Windows, sem console) não tem stdout/stderr: grava em arquivo.
    if sys.stdout is None or sys.stderr is None:
        ensure_data_dir()
        log = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or log
        sys.stderr = sys.stderr or log
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
        except (AttributeError, ValueError):
            pass


def main() -> None:
    parser = argparse.ArgumentParser(prog="phonedeck")
    parser.add_argument("--reset-token", action="store_true", help="gera um novo token (o celular precisará parear de novo)")
    parser.add_argument("--port", type=int, help="muda a porta (padrão 8765) e salva no config")
    args = parser.parse_args()
    _setup_output()

    import uvicorn

    from .config import save_config
    from .server import create_app, pair_urls

    token = get_token(reset=args.reset_token)
    cfg = load_config()
    if args.port:
        cfg["port"] = args.port
        save_config(cfg)
    port = cfg["port"]

    print("\n  PhoneDeck rodando")
    print(f"  Configuração e pareamento (abra neste computador): http://127.0.0.1:{port}/setup")
    urls = pair_urls(port, token)
    if urls and sys.stdout.isatty():
        try:
            import qrcode

            qr = qrcode.QRCode(border=1)
            qr.add_data(urls[0])
            buf = io.StringIO()
            qr.print_ascii(out=buf, invert=True)
            print(buf.getvalue())
        except Exception:
            pass
    print()

    uvicorn.run(create_app(), host="0.0.0.0", port=port, log_level="warning", ws_ping_interval=20)


if __name__ == "__main__":
    main()
