"""命令行入口：python -m redapi [--port 8787]"""
from __future__ import annotations

import argparse


def main() -> None:
    ap = argparse.ArgumentParser(prog="redapi", description="RedAPI 服务")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--reload", action="store_true")
    a = ap.parse_args()
    import uvicorn

    uvicorn.run("redapi.server:app", host=a.host, port=a.port, reload=a.reload)


if __name__ == "__main__":
    main()
