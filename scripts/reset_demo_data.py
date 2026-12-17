"""Reset and re-seed the local Docker Compose demo stack cleanly."""

from __future__ import annotations

import argparse
import subprocess
import sys


def run(cmd: list[str]) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset Docker Compose volumes and re-seed CrimeLensAI demo data.")
    parser.add_argument("--project", default="crimelens", help="Docker Compose project name")
    args = parser.parse_args()

    base = ["docker", "compose", "-p", args.project]
    run([*base, "down", "-v", "--remove-orphans"])
    run([*base, "up", "-d", "--build", "--wait"])
    print("Demo stack reset and seeded cleanly.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
