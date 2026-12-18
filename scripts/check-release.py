"""Check the release inputs or compare a finished archive with the current source."""
from argparse import ArgumentParser
from pathlib import Path

from package import snapshot, verify


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", type=Path, help="optional path to an existing zip")
    args = parser.parse_args()
    source = snapshot()
    if args.archive:
        verify(args.archive, source)
    print(f"Release scan passed: {len(source)} files")


if __name__ == "__main__":
    main()
