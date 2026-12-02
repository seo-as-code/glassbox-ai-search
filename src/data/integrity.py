"""CLI for dataset hash manifests.

    python -m data.integrity verify data/hospitality/v0.3.2
    python -m data.integrity write  data/financial_services/v0.4.0   # only when freezing a dataset

``verify`` exits 0 when every file is byte-identical to MANIFEST.sha256, 1 otherwise.
``write`` refuses to overwrite an existing MANIFEST.sha256: a frozen dataset's
hashes are never regenerated silently.
"""
from __future__ import annotations

import sys
from pathlib import Path

from data.manifest import HASH_MANIFEST_NAME, verify_hash_manifest, write_hash_manifest


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2 or args[0] not in {"verify", "write"}:
        print(__doc__)
        return 2
    command, directory = args[0], Path(args[1])
    if command == "verify":
        problems = verify_hash_manifest(directory)
        for problem in problems:
            print(problem)
        print("OK: dataset is byte-identical to its hash manifest." if not problems else f"{len(problems)} problem(s).")
        return 0 if not problems else 1
    if (directory / HASH_MANIFEST_NAME).exists():
        print(f"{HASH_MANIFEST_NAME} already exists in {directory}; refusing to overwrite a recorded manifest.")
        return 1
    hashes = write_hash_manifest(directory)
    print(f"Wrote {HASH_MANIFEST_NAME} with {len(hashes)} entries.")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
