#!/usr/bin/env python3
"""Install the package versions that the installed Home Assistant pins.

Home Assistant pins its integrations' requirements in their manifests, not in its own package
metadata, so ``uv sync`` picks the newest release of packages such as HAP-python and
habluetooth, also when Home Assistant doesn't work with it yet. Run this after ``uv sync``:

    uv sync --extra dev
    uv run --no-sync python tools/pin_ha_requirements.py

Only packages that are already installed are changed; ``--check`` only reports.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Iterator
from importlib import metadata
from importlib.util import find_spec
from pathlib import Path

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name


def ha_requirements(ha_dir: Path) -> Iterator[str]:
    """All requirement lines of Home Assistant: its constraints and every manifest."""
    yield from (ha_dir / "package_constraints.txt").read_text(encoding="utf-8").splitlines()
    for manifest in sorted(ha_dir.glob("components/*/manifest.json")):
        yield from json.loads(manifest.read_text(encoding="utf-8")).get("requirements", [])


def exact_pins(lines: Iterator[str]) -> dict[str, str]:
    """Package name -> version, for the lines that pin one exact version."""
    pins: dict[str, str] = {}
    for line in lines:
        try:
            requirement = Requirement(line.split("#")[0].strip())
        except InvalidRequirement:
            continue  # empty line or comment
        specifiers = list(requirement.specifier)
        if requirement.marker is not None and not requirement.marker.evaluate():
            continue
        if len(specifiers) == 1 and specifiers[0].operator == "==":
            pins[canonicalize_name(requirement.name)] = specifiers[0].version
    return pins


def main() -> int:
    """Bring the installed packages in line with Home Assistant."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report only, install nothing")
    args = parser.parse_args()

    spec = find_spec("homeassistant")
    if spec is None or spec.origin is None:
        print("Home Assistant is not installed; run: uv sync --extra dev", file=sys.stderr)
        return 2
    pins = exact_pins(ha_requirements(Path(spec.origin).parent))
    installed = {canonicalize_name(d.name): d.version for d in metadata.distributions()}
    wrong = {n: v for n, v in sorted(pins.items()) if n in installed and installed[n] != v}

    print(f"Home Assistant {installed['homeassistant']}: {len(wrong)} package(s) differ")
    for name, version in wrong.items():
        print(f"  {name}: {installed[name]} -> {version}")
    if args.check:
        return 1 if wrong else 0
    if wrong:
        packages = [f"{name}=={version}" for name, version in wrong.items()]
        subprocess.run(["uv", "pip", "install", "--python", sys.executable, *packages], check=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
