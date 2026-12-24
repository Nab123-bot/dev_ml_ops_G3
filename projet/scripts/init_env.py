"""Cree .env depuis .env.example avec des secrets aleatoires, et les dossiers montes par Docker.

Ne remplace jamais un .env existant. Fonctionne sous Windows, Linux et macOS.
"""

import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRETS = ("API_ADMIN_TOKEN", "GRAFANA_ADMIN_PASSWORD")
DIRECTORIES = ("data", "mlflow_data/artifacts", "monitoring_data/reports", "monitoring_data/predictions")


def render(template: str) -> str:
    lines = []
    for line in template.splitlines():
        name = line.partition("=")[0]
        if name in SECRETS and line == f"{name}=":
            line += secrets.token_urlsafe(24)
        elif hasattr(os, "getuid") and os.getuid() and name in ("APP_UID", "APP_GID"):
            line = f"{name}={os.getuid() if name == 'APP_UID' else os.getgid()}"
        lines.append(line)
    return "\n".join(lines) + "\n"


def main(root: Path = ROOT) -> int:
    for name in DIRECTORIES:
        (root / name).mkdir(parents=True, exist_ok=True)
    target = root / ".env"
    if target.exists():
        print(".env existe deja : inchange.")
        return 0
    target.write_text(
        render((root / ".env.example").read_text(encoding="utf-8")), encoding="utf-8", newline="\n"
    )
    if os.name != "nt":
        target.chmod(0o600)
    print(".env cree avec un jeton d'API et un mot de passe Grafana aleatoires.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
