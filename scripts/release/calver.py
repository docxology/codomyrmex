"""Check repository versions or print the next UTC CalVer. Never write or tag.

Run ``uv run --locked python scripts/release/calver.py --help`` from the root.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import tomllib
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LEGACY = (1, 3, 1)
_CALVER = re.compile(r"([1-9][0-9]{3})\.([1-9]|1[0-2])\.(0|[1-9][0-9]*)")


def parse_version(value: str) -> tuple[int, int, int]:
    """Accept only canonical, unpadded YYYY.M.N package versions."""
    match = _CALVER.fullmatch(value) if isinstance(value, str) else None
    if not match:
        raise ValueError(f"Expected YYYY.M.N (month 1–12, serial ≥ 0): {value!r}")
    return int(match[1]), int(match[2]), int(match[3])


def next_version(previous: str, today: date) -> str:
    """Advance from the last version using an explicit UTC calendar date."""
    year, month, serial = LEGACY if previous == "1.3.1" else parse_version(previous)
    current = today.year, today.month
    if today.year < 1000 or current < (year, month):
        raise ValueError(f"Release month precedes {previous}")
    return f"{today.year}.{today.month}.{serial + 1 if current == (year, month) else 0}"


def check_project(root: Path) -> str:
    """Check derived metadata and current documentation, not historical mentions."""
    with (root / "pyproject.toml").open("rb") as stream:
        version = tomllib.load(stream)["project"]["version"]
    parse_version(version)
    for name in ("package.json", "skill.json"):
        if json.loads((root / name).read_text(encoding="utf-8"))["version"] != version:
            raise ValueError(f"{name} must match project.version {version}")
    for name in ("AGENTS.md", "SPEC.md", "docs/README.md"):
        text = (root / name).read_text(encoding="utf-8")
        header = re.search(r"^\*\*Version\*\*: v(\S+) \|", text, re.MULTILINE)
        if not header or header[1] != version:
            raise ValueError(f"{name} must advertise v{version}")
    changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
    sections = re.split(r"^## ", changelog, flags=re.MULTILINE)[1:]
    heading = f"[{version}]"
    notes = [
        body.strip()
        for section in sections
        for title, _, body in [section.partition("\n")]
        if title == heading or title.startswith(f"{heading} - ")
    ]
    if len(notes) != 1 or not notes[0]:
        raise ValueError(f"CHANGELOG.md needs one nonempty ## {heading} section")
    return version


def next_from_tags(tags: list[str], today: date, candidate: str | None = None) -> str:
    """Use the latest numeric package tag, excluding a tag being validated."""
    if "v1.3.1" not in tags:
        raise ValueError("Missing legacy release v1.3.1; fetch all tags first")
    releases = set()
    for tag in tags:
        if tag == f"v{candidate}" or not re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", tag):
            continue  # Non-package tags include the archived v1.3.0-paper.
        if tuple(map(int, tag[1:].split("."))) > LEGACY:
            releases.add(parse_version(tag[1:]))
    previous = LEGACY
    for year, month, serial in sorted(releases):
        expected = previous[2] + 1 if previous[:2] == (year, month) else 0
        if serial != expected:
            raise ValueError(
                f"Incomplete release history: expected v{year}.{month}.{expected} "
                f"before v{year}.{month}.{serial}; check tags before proceeding"
            )
        previous = (year, month, serial)
    return next_version(".".join(map(str, previous)), today)


def check_release(version: str, requested: str, tags: list[str], today: date) -> None:
    """Check the candidate against full Git history, excluding its own tag."""
    if requested != version:
        raise ValueError(f"Requested version must equal project.version {version}")
    expected = next_from_tags(tags, today, candidate=version)
    if version != expected:
        raise ValueError(f"Expected next UTC release {expected}, not {version}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--next", action="store_true", help="Print the next UTC version")
    mode.add_argument(
        "--release", metavar="VERSION", help="Require next tagged version"
    )
    args = parser.parse_args()
    try:
        if args.next or args.release is not None:
            tags = subprocess.check_output(
                ["git", "tag", "--list", "v*"], cwd=ROOT, text=True
            ).splitlines()
            today = datetime.now(UTC).date()
            if args.next:
                print(next_from_tags(tags, today))
                return
            check_release(check_project(ROOT), args.release, tags, today)
            print(args.release)
        else:
            print(check_project(ROOT))
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
