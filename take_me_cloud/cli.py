"""CLI for managing Lightning AI studios."""

from __future__ import annotations

import importlib.metadata
import argparse
import sys
from pathlib import Path
import tomllib

from take_me_cloud.colab import DEFAULT_COLAB_HOST, setup_colab


def get_version() -> str:
    """Return package version. Prefer installed distribution; fall back to pyproject.toml."""
    try:
        return importlib.metadata.version("take-me-cloud")
    except Exception:
        try:
            pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
            with pyproject.open("rb") as f:
                data = tomllib.load(f)
            return data.get("project", {}).get("version", "")
        except Exception:
            return ""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="take-me-cloud",
        description="Manage Lightning AI studio access.",
        epilog="Requires LIGHTNING_API_KEY and LIGHTNING_USER_ID to be set.",
    )
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--list", "-ls", action="store_true", help="List accessible studios")
    group.add_argument(
        "--lock-ssh",
        action="store_true",
        help="Sync Lightning studio SSH entries in ~/.ssh/config while preserving non-Lightning hosts",
    )
    group.add_argument(
        "--create-replace",
        type=str,
        metavar="NAME",
        help="Create or replace a studio with the given name using defaults from config file",
    )
    group.add_argument(
        "--go-studio",
        type=str,
        metavar="NAME",
        help="Create or replace a studio, clone the matching repository, and install editor tooling",
    )
    group.add_argument(
        "--colab",
        type=str,
        nargs="?",
        const=DEFAULT_COLAB_HOST,
        metavar="HOST",
        help="Set up a running Colab VM over SSH: install codex and pixi, add bash history, copy GH_TOKEN and HF_TOKEN (default host: colab)",
    )
    group.add_argument(
        "--version",
        "-v",
        action="store_true",
        help="Show take-me-cloud version and exit",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if getattr(args, "version", False):
        try:
            ver = get_version() or "(unknown)"
            print(ver)
            return 0
        except Exception as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    if args.list:
        try:
            from take_me_cloud import base

            print(base.format_studios(base.list_existing_studios()))
            return 0
        except (ValueError, RuntimeError) as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    if args.lock_ssh:
        try:
            from take_me_cloud import base

            studios = base.list_existing_studios()
            kept_non_lightning, synced_lightning = base.lock_lightning_ssh_config(studios)
            print(
                "SSH config synchronized "
                f"(lightning_hosts={synced_lightning}, non_lightning_hosts_preserved={kept_non_lightning})."
            )
            return 0
        except (ValueError, RuntimeError, OSError) as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    if args.create_replace:
        try:
            from take_me_cloud import base

            base.create_or_replace_studio(args.create_replace)
            return 0
        except (ValueError, RuntimeError, FileNotFoundError) as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    if args.go_studio:
        try:
            from take_me_cloud import base

            base.go_studio(args.go_studio)
            return 0
        except (ValueError, RuntimeError, FileNotFoundError, OSError) as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    if args.colab:
        try:
            setup_colab(args.colab)
            return 0
        except (ValueError, RuntimeError, OSError) as exc:
            print(f"take-me-cloud: {exc}", file=sys.stderr)
            return 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())