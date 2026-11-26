"""Avvio: python -m aetherguard [-c config.toml]"""
from __future__ import annotations

import argparse
import logging


def main() -> None:
    p = argparse.ArgumentParser(prog="aetherguard")
    p.add_argument("-c", "--config", default="config.toml")
    p.add_argument("--log-level", default="INFO")
    args = p.parse_args()

    logging.basicConfig(level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

    import uvicorn

    from .api import create_app
    from .config import load_config

    cfg = load_config(args.config)
    app = create_app(cfg)
    uvicorn.run(app, host=cfg.server.host, port=cfg.server.port, log_level=args.log_level.lower())


if __name__ == "__main__":
    main()
