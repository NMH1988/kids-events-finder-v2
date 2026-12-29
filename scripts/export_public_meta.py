"""Write the public texts and the API schema that the web build reads (one source, T6.1).

packages/meta/meta.json holds the AI notice, the answer label, the attributions and the version,
so the prerendered page shows the notice even when the API is down (LEGAL 4.1);
packages/api-client/openapi.json is the schema the TypeScript client is generated from.
With --check, nothing is written and the exit code says whether the committed files are current.

Run: python -m scripts.export_public_meta [--check]
"""

import json
import sys
from pathlib import Path

from api.app.main import create_app
from api.app.services.meta import public_meta
from src import config

META_FILE = config.ROOT / "packages" / "meta" / "meta.json"
OPENAPI_FILE = config.ROOT / "packages" / "api-client" / "openapi.json"


def meta_text() -> str:
    """Return meta.json's content from the API's model."""
    return json.dumps(public_meta().model_dump(), ensure_ascii=False, indent=2) + "\n"


def openapi_text() -> str:
    """Return the API's OpenAPI schema as stable, sorted JSON."""
    return json.dumps(create_app().openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def outdated() -> list[Path]:
    """Return the committed files that differ from what the API produces now."""
    wanted = {META_FILE: meta_text(), OPENAPI_FILE: openapi_text()}
    return [
        path
        for path, text in wanted.items()
        if not path.exists() or path.read_text(encoding="utf-8") != text
    ]


def main(argv: list[str]) -> int:
    """Write both files, or with --check report the ones that are out of date."""
    if "--check" in argv:
        stale = outdated()
        for path in stale:
            print(f"OUT OF DATE {path.relative_to(config.ROOT).as_posix()}")
        if stale:
            print("Run: python -m scripts.export_public_meta")
        return 1 if stale else 0
    META_FILE.write_text(meta_text(), encoding="utf-8", newline="\n")
    OPENAPI_FILE.write_text(openapi_text(), encoding="utf-8", newline="\n")
    print("wrote packages/meta/meta.json and packages/api-client/openapi.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
