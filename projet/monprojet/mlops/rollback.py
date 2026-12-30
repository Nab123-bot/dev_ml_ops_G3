"""Restaure une version anterieure du champion."""
from __future__ import annotations

import argparse
import json

from monprojet.mlops import registry, tracking


def rollback(version: str | int) -> dict:
    target = registry.get_version(version)  # ValueError si absente
    if target.tags.get("approved") != "true":
        raise ValueError(f"La version {version} n'a jamais ete approuvee : utiliser la promotion.")
    champion = registry.alias_version(registry.CHAMPION)
    tracking.client().set_registered_model_alias(
        tracking.model_name(), registry.CHAMPION, target.version)
    decision = {"action": "rollback", "previous_champion": int(champion.version) if champion else None,
                "new_champion": int(target.version)}
    registry.journal(decision)
    return decision


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--version")
    group.add_argument("--list", action="store_true")
    args = parser.parse_args(argv)
    if args.list:
        print(registry.compare().to_string(index=False))
    else:
        print(json.dumps(rollback(args.version), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
