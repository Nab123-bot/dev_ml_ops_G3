"""Promotion controlee : candidate -> champion. Operation toujours manuelle."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys

from monprojet import config
from monprojet.mlops import registry, tracking, validation


def run_tests() -> bool:
    return subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=config.ROOT).returncode == 0


def promote(version: str | int | None = None, test_runner=run_tests) -> dict:
    item = registry.alias_version(registry.CANDIDATE) if version is None else registry.get_version(version)
    if item is None:
        raise LookupError("Aucun modele candidate.")
    champion = registry.alias_version(registry.CHAMPION)
    checks = validation.check_candidate(item)
    # Les tests ne valent que si le code teste est celui qui a produit le modele.
    checks["same_code_as_training"] = item.tags.get("code_sha256") == tracking.code_hash()
    checks["tests_passed"] = bool(test_runner())
    accepted = all(checks.values())
    decision = {"action": "promotion", "candidate": int(item.version),
                "previous_champion": int(champion.version) if champion else None,
                "accepted": accepted, "checks": checks}
    api, name = tracking.client(), tracking.model_name()
    if accepted:
        api.set_model_version_tag(name, item.version, "approved", "true")
        api.set_registered_model_alias(name, registry.CHAMPION, item.version)
    registry.journal(decision)
    return decision


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", help="defaut : alias candidate")
    decision = promote(parser.parse_args(argv).version)
    print(json.dumps(decision, indent=2))
    return 0 if decision["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
