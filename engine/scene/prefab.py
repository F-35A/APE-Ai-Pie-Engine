"""Prefabs: reusable GameObject templates saved to disk.

A prefab is exactly the JSON `GameObject.to_dict()` already produces,
written to a `.prefab` file -- no new serialization format, since a
prefab and a scene object are the same data shape, just addressed
differently (one instance living in a scene vs. a template that can be
stamped out many times).

Scope note -- no live link (v1)
-----------------------------------
Editing a saved prefab does **not** propagate to objects already
instantiated from it, and there is no "Apply to Prefab" workflow. Real
prefab systems (Unity included) track per-instance overrides against a
live-linked source asset, which is a meaningfully bigger feature --
nested prefabs, override diffing, and re-serialization on save. This v1
gives the two operations that cover most of what a prefab is actually
used for in a small project: **save a configured object as a reusable
template, and stamp out new copies of it** -- consistent with the
"extremely minimal but real" scope every other subsystem in this engine
was built to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from engine.components.registry import ComponentRegistry, component_registry
from engine.scene.game_object import GameObject

PREFAB_FILE_EXTENSION: str = ".prefab"


def save_prefab(game_object: GameObject, path: Path | str) -> Path:
    """Save `game_object` (and its full subtree) as a prefab file.

    Args:
        game_object: The object to save. Its current component values and
            children are captured exactly as `to_dict()` would serialize
            them into a scene -- runtime-only state (velocities, animation
            frame position, etc.) is not included, matching how scene
            saves already work.
        path: Where to write the `.prefab` file. If `path` is a directory,
            the file is named after the object.

    Returns:
        The path actually written to.
    """
    target = Path(path)
    if target.is_dir() or target.suffix == "":
        safe_name = "".join(c for c in game_object.name if c.isalnum() or c in " _-").strip()
        target = target / f"{safe_name or 'Prefab'}{PREFAB_FILE_EXTENSION}"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(game_object.to_dict(), indent=4, ensure_ascii=False), encoding="utf-8"
    )
    return target


def load_prefab(
    path: Path | str, registry: Optional[ComponentRegistry] = None
) -> GameObject:
    """Instantiate a new GameObject from a `.prefab` file.

    Each call builds a **fresh** GameObject with a new stable id (never
    the id stored in the file) -- a prefab is a template, and two objects
    stamped from the same template must never collide on identity the way
    two copies of a scene object would if their ids were reused.

    Raises:
        FileNotFoundError: If no file exists at `path`.
        ValueError: If the file is not valid JSON.
    """
    target = Path(path)
    if not target.is_file():
        raise FileNotFoundError(f"No prefab file at {target}")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid prefab file at {target}: {exc}") from exc

    data = dict(data)
    data.pop("id", None)  # force a fresh id; see docstring
    _strip_child_ids(data)

    return GameObject.from_dict(data, registry or component_registry)


def _strip_child_ids(data: dict) -> None:
    """Recursively drop stored ids so every descendant also gets a fresh one."""
    for child in data.get("children", []):
        child.pop("id", None)
        _strip_child_ids(child)


def list_prefabs(prefabs_directory: Path | str) -> list[str]:
    """Names (without extension) of every `.prefab` file in a directory.

    Returns an empty list if the directory doesn't exist yet, rather than
    raising -- a brand-new project simply has no prefabs saved.
    """
    directory = Path(prefabs_directory)
    if not directory.is_dir():
        return []
    return sorted(path.stem for path in directory.glob(f"*{PREFAB_FILE_EXTENSION}"))
