from __future__ import annotations

import argparse
import logging
import sys

from werkzeug.serving import make_server

from neomatrix import config as config_mod
from neomatrix.web.app import create_app


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="neomatrix web dashboard")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    cfg = config_mod.load()
    app = create_app(cfg)
    server = make_server(cfg.web_host, cfg.web_port, app, threaded=True)
    logging.getLogger(__name__).info(
        "neomatrix-web listening on http://%s:%s", cfg.web_host, cfg.web_port
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
