"""Kubernetes readiness: a complete local index plus core service readiness."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

SCENARIO_ID = re.compile(r"^scenario-[A-Za-z0-9_-]{1,119}$")


def corpus_ready(directory: Path) -> bool:
    """Reject absent, partial, empty, or malformed seeded corpora."""

    try:
        index = json.loads((directory / "index.json").read_text(encoding="utf-8"))
        if not isinstance(index, list) or not index:
            return False
        ids = [item.get("id") for item in index if isinstance(item, dict)]
        if len(ids) != len(index) or len(set(ids)) != len(ids):
            return False
        return all(
            isinstance(scenario_id, str)
            and SCENARIO_ID.fullmatch(scenario_id)
            and (directory / f"{scenario_id}.json").is_file()
            for scenario_id in ids
        )
    except (OSError, ValueError, TypeError):
        return False


def main() -> None:
    directory = Path(os.environ.get("DATA_DIR", "/app/data/generated"))
    if not corpus_ready(directory):
        print("Scenario corpus is absent or incomplete", file=sys.stderr)
        raise SystemExit(1)
    try:
        with urlopen("http://127.0.0.1:8000/ready", timeout=3) as response:
            if response.status != 200:
                raise SystemExit(1)
    except (OSError, URLError):
        print("Core service is not ready", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
