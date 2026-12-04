#!/usr/bin/env python3
"""Validate the YAML frontmatter of every SKILL.md under skills/.

Python port of mattpocock/skills `check-frontmatter.mjs`: a skill that
would be skipped on install fails here first. Requires a frontmatter
block with non-empty string `name` and `description`, unique keys, and
Agent-Skills-conformant lengths. Exits 1 listing every error.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

NAME_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")
MAX_NAME = 64
MAX_DESCRIPTION = 1024


def strict_yaml(block: str) -> dict:
    """Parse frontmatter YAML, failing on duplicate keys (like `yaml` strict mode)."""
    try:
        import yaml  # type: ignore
    except ImportError:
        return _flat_fallback(block)

    class StrictLoader(yaml.SafeLoader):
        pass

    def construct_mapping(loader, node, deep=False):
        mapping = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if key in mapping:
                raise yaml.constructor.ConstructorError(
                    None, None, f"duplicate key `{key}`", node.start_mark
                )
            mapping[key] = loader.construct_object(value_node, deep=deep)
        return mapping

    StrictLoader.add_constructor(
        yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping
    )
    data = yaml.load(block, Loader=StrictLoader)
    if not isinstance(data, dict):
        raise ValueError("frontmatter is not a YAML mapping")
    return data


def _flat_fallback(block: str) -> dict:
    """Parse flat `key: value` lines when PyYAML is unavailable."""
    data: dict = {}
    for line in block.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if ":" not in line:
            raise ValueError(f"unparseable frontmatter line: {line!r}")
        key, _, value = line.partition(":")
        if key.strip() in data:
            raise ValueError(f"duplicate key `{key.strip()}`")
        data[key.strip()] = value.strip().strip("'\"")
    return data


def check_skill_file(path: Path, repo_root: Path) -> list[str]:
    """Return the list of frontmatter errors for one SKILL.md."""
    where = path.relative_to(repo_root)
    match = re.match(r"^---\r?\n([\s\S]*?)\r?\n---", path.read_text(encoding="utf-8"))
    if not match:
        return [f"{where}: no frontmatter block"]
    try:
        data = strict_yaml(match.group(1))
    except ValueError as exc:
        return [f"{where}: {exc}"]
    except Exception as exc:  # yaml errors of many shapes
        return [f"{where}: {str(exc).splitlines()[0]}"]

    errors: list[str] = []
    for key in ("name", "description"):
        value = data.get(key)
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{where}: missing `{key}`")
    name = data.get("name", "")
    if isinstance(name, str) and name and not NAME_RE.match(name):
        errors.append(f"{where}: `name` must match {NAME_RE.pattern} (got {name!r})")
    if isinstance(name, str) and len(name) > MAX_NAME:
        errors.append(f"{where}: `name` longer than {MAX_NAME} chars")
    description = data.get("description", "")
    if isinstance(description, str) and len(description) > MAX_DESCRIPTION:
        errors.append(f"{where}: `description` longer than {MAX_DESCRIPTION} chars")
    return errors


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    skill_files = sorted((repo_root / "skills").rglob("SKILL.md"))
    if not skill_files:
        print("error: no SKILL.md found under skills/", file=sys.stderr)
        return 1

    failures: list[str] = []
    for path in skill_files:
        failures.extend(check_skill_file(path, repo_root))

    if failures:
        print("\n".join(failures), file=sys.stderr)
        print(
            f"\n{len(failures)} SKILL.md frontmatter error(s). "
            "Quote any value containing ': ' or starting with a YAML indicator character.",
            file=sys.stderr,
        )
        return 1
    print("All SKILL.md frontmatter parses.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
