"""generate.py → validate → site/v1 (content-hashed files + manifest).

Idempotent: unchanged content leaves site/ byte-for-byte untouched, which is
what lets CI re-run the build and fail on any diff. manifest.json is written
last, so an interrupted build never points at files that don't exist.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from catalog import stable_ids
from catalog.validate import MAX_FILE_BYTES, validate

SCHEMA_VERSION = 1
KEEP_VERSIONS = 3
REPO = Path(__file__).resolve().parent.parent
RETIRED_FILE = REPO / "retired.json"
HASHED_FILE = re.compile(r"^(taxonomy|recipes)\.[0-9a-f]{8}\.json$")


class BuildError(Exception):
    pass


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_json(path: Path, obj) -> None:
    path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")


def load_retired(path: Path) -> dict:
    try:
        return stable_ids.load_retired(path)
    except (OSError, ValueError) as exc:
        raise BuildError(str(exc)) from exc


def publish(taxonomy_bytes: bytes, recipes_bytes: bytes, site_v1: Path, now: datetime,
            retired: dict | None = None) -> bool:
    for name, data in (("taxonomy", taxonomy_bytes), ("recipes", recipes_bytes)):
        if len(data) > MAX_FILE_BYTES:
            raise BuildError(f"{name}.json is {len(data)} bytes; the limit is {MAX_FILE_BYTES}")
    try:
        taxonomy = json.loads(taxonomy_bytes)
        recipes = json.loads(recipes_bytes)
    except ValueError as exc:
        raise BuildError(f"catalog is not valid JSON: {exc}") from exc
    errors = validate(taxonomy, recipes)
    if errors:
        raise BuildError("validation failed:\n" + "\n".join(errors))
    try:
        lost = stable_ids.check(site_v1, taxonomy, recipes, retired or {})
    except ValueError as exc:
        raise BuildError(str(exc)) from exc
    if lost:
        raise BuildError("published ids must stay:\n" + "\n".join(lost))

    tax_sha, rec_sha = _sha256(taxonomy_bytes), _sha256(recipes_bytes)
    content_version = _sha256((tax_sha + rec_sha).encode("ascii"))[:8]

    # Check manifest.json (source of truth) instead of history.json.
    # If a build is interrupted between writing history.json and manifest.json,
    # manifest.json remains the authoritative record of what's actually published.
    manifest_path = site_v1 / "manifest.json"
    if manifest_path.exists():
        existing_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if existing_manifest["contentVersion"] == content_version:
            return False

    manifest = {
        "schemaVersion": SCHEMA_VERSION,
        "contentVersion": content_version,
        "generatedAt": now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "taxonomy": {"path": f"taxonomy.{tax_sha[:8]}.json", "sha256": tax_sha, "bytes": len(taxonomy_bytes)},
        "recipes": {"path": f"recipes.{rec_sha[:8]}.json", "sha256": rec_sha, "bytes": len(recipes_bytes)},
    }

    site_v1.mkdir(parents=True, exist_ok=True)
    (site_v1 / manifest["taxonomy"]["path"]).write_bytes(taxonomy_bytes)
    (site_v1 / manifest["recipes"]["path"]).write_bytes(recipes_bytes)

    # Load and deduplicate history before prepending new manifest.
    # This ensures interrupted builds don't create duplicate entries.
    history_path = site_v1 / "history.json"
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else []
    history = [m for m in history if m["contentVersion"] != content_version]
    history = [manifest] + history[: KEEP_VERSIONS - 1]
    keep = {m[k]["path"] for m in history for k in ("taxonomy", "recipes")}
    _write_json(history_path, history)
    _write_json(site_v1 / "manifest.json", manifest)
    # Prune last, so an interrupted build never leaves history.json naming a missing file.
    for path in site_v1.iterdir():
        if HASHED_FILE.match(path.name) and path.name not in keep:
            path.unlink()
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python3 -m catalog.build")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true",
                      help="build into a scratch copy of site/; exit 1 if site/ would change (unreleased changes)")
    mode.add_argument("--out", type=Path,
                      help="build into a copy of site/ at OUT (a preview), leaving site/ untouched")
    args = parser.parse_args(argv)
    site = REPO / "site"
    if args.out:
        out, real_site = args.out.resolve(), site.resolve()
        if real_site.is_relative_to(out) or out.is_relative_to(real_site):
            parser.error(f"--out {args.out} overlaps site/; pick a folder outside it, e.g. build/site")

    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, str(REPO / "generate.py"), tmp], check=True)
        taxonomy_bytes = (Path(tmp) / "taxonomy.json").read_bytes()
        recipes_bytes = (Path(tmp) / "recipes.json").read_bytes()

    with tempfile.TemporaryDirectory() as scratch:
        target = site
        if args.check or args.out:
            target = args.out if args.out else Path(scratch) / "site"
            if target.exists():
                shutil.rmtree(target)
            shutil.copytree(site, target)
        try:
            changed = publish(taxonomy_bytes, recipes_bytes, target / "v1", datetime.now(timezone.utc),
                              load_retired(RETIRED_FILE))
        except BuildError as exc:
            print(exc, file=sys.stderr)
            return 1

    if args.check:
        if changed:
            print("generate.py has changes that site/ doesn't have yet: run 'make release' to publish them.")
            return 1
        print("site/ is up to date with generate.py.")
    elif args.out:
        print(f"Built a preview in {args.out}" + ("" if changed else " (same content as site/)") + ".")
    else:
        print("Published a new catalog version." if changed else "Catalog unchanged; site/ untouched.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
