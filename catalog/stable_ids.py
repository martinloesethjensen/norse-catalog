"""A published id never silently disappears.

The apps file a user's favourites, ratings, notes, photos and cabinet under catalog ids, and they
download catalogs that no app build or app test ever saw, so the check has to be here: every id in
a version site/v1 still holds must be in the new catalog, or be listed in retired.json with the
reason it went. A listed id stays listed after its version is pruned.
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path


def ids_in(taxonomy, recipes) -> dict:
    """{id: "kind 'name'"} for everything a user's data can point at."""
    found = {}

    def add(kind: str, entry) -> None:
        found[entry["id"]] = f"{kind} {entry.get('name')!r}"

    for category in taxonomy:
        add("category", category)
        for family in category["families"]:
            add("family", family)
            for style in family["styles"]:
                add("style", style)
    for recipe in recipes:
        add("recipe", recipe)
    return found


def published_ids(site_v1: Path) -> dict:
    """The ids of every version site/v1 lists. Raises ValueError if one can't be read."""
    found: dict = {}
    try:
        entries = []
        manifest, history = site_v1 / "manifest.json", site_v1 / "history.json"
        if manifest.exists():
            entries.append(json.loads(manifest.read_text(encoding="utf-8")))
        if history.exists():
            entries += json.loads(history.read_text(encoding="utf-8"))
        for entry in entries:  # newest first, so an id gets its latest name
            taxonomy, recipes = (json.loads((site_v1 / entry[kind]["path"]).read_bytes())
                                 for kind in ("taxonomy", "recipes"))
            for key, label in ids_in(taxonomy, recipes).items():
                found.setdefault(key, label)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"cannot check ids against what was published in {site_v1}: {exc!r}") from exc
    return found


def check(site_v1: Path, taxonomy, recipes, retired: dict) -> list:
    """Error strings; empty means no published id is lost."""
    current = ids_in(taxonomy, recipes)
    errors = [
        f"{label} ({key}) was published and is gone. If it was renamed, keep its old id (a recipe: "
        f"KEPT_IDS in generate.py; a style, family or category: keep its slug). If it is meant to "
        f"go, list it in retired.json with a reason."
        for key, label in sorted(published_ids(site_v1).items(), key=lambda item: item[1])
        if key not in current and key not in retired
    ]
    errors += [f"retired.json lists {key}, but the catalog still ships it as {current[key]}."
               for key in retired if key in current]
    return errors


def load_retired(path: Path) -> dict:
    """retired.json, [{"id": ..., "reason": ...}], as {id: reason}. Raises ValueError if malformed."""
    if not path.exists():
        return {}
    entries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(entries, list):
        raise ValueError(f"{path.name}: must be a list")
    retired: dict = {}
    for entry in entries:
        key, reason = (entry.get("id"), entry.get("reason")) if isinstance(entry, dict) else (None, None)
        try:
            canonical = str(uuid.UUID(key)) == key
        except (ValueError, TypeError, AttributeError):
            canonical = False
        if not canonical or not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"{path.name}: each entry needs an id and a reason, got {entry!r}")
        if key in retired:
            raise ValueError(f"{path.name}: {key} is listed twice")
        retired[key] = reason
    return retired
