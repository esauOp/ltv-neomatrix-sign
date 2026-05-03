from __future__ import annotations

import argparse
import logging
import sys

from neomatrix import config as config_mod
from neomatrix.displayd.matrix import make_surface
from neomatrix.displayd.runner import Runner


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="neomatrix display daemon")
    parser.add_argument(
        "--no-hardware",
        action="store_true",
        help="Use the in-memory stub surface instead of the real RGB matrix.",
    )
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
    surface = make_surface(cfg, hardware=not args.no_hardware)
    Runner(cfg, surface).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
