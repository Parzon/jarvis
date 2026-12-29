"""Command line entry point."""

import argparse
import sys
from collections.abc import Sequence

from jarvis import __version__


def main(argv: Sequence[str] | None = None) -> int:
    """Parse the arguments, run the command, return the exit code."""
    parser = argparse.ArgumentParser(
        prog="jarvis",
        description="Control a house by typed sentences: fixed phrases first, a local language model for the rest, and code that checks every action",
    )
    parser.add_argument("--version", action="version", version=__version__)
    parser.parse_args(argv)
    parser.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
