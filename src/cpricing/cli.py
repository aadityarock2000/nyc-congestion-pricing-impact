"""Command line: cpricing refresh | analyze | report | all."""

from __future__ import annotations

import argparse
import logging


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="cpricing", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("refresh", help="download new data into data/processed")
    r.add_argument("panels", nargs="*", help="limit to these panels (default: all)")
    a = sub.add_parser("analyze", help="run every estimate and check, write results/")
    a.add_argument("--no-mlflow", action="store_true")
    sub.add_parser("report", help="rebuild figures and the README results table")
    al = sub.add_parser("all", help="refresh, analyze, report")
    al.add_argument("--no-mlflow", action="store_true")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    if args.cmd in ("refresh", "all"):
        from .data.build import refresh

        refresh(getattr(args, "panels", None) or None)
    if args.cmd in ("analyze", "all"):
        from .study import run_all, save

        results = run_all()
        save(results)
        if not args.no_mlflow:
            from .tracking import log_study

            log_study(results)
    if args.cmd in ("report", "all"):
        from .report import report

        report()


if __name__ == "__main__":
    main()
