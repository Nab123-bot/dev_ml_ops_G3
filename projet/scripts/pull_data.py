"""Telecharge data/, models/ et mlflow_data/ depuis le dossier Google Drive partage, puis lance dvc pull.

Aucun compte Google n'est necessaire : drive_manifest.json associe chaque empreinte DVC au fichier public du
Drive. Les fichiers sont verifies puis ranges dans .dvc/drive, le stockage que lit `dvc pull`.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "drive_manifest.json"
STORAGE = ROOT.parent / ".dvc" / "drive"
URL = "https://drive.usercontent.google.com/download"
ATTEMPTS = 3


def md5(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, lambda: hashlib.md5(usedforsecurity=False)).hexdigest()


def download(oid: str, file_id: str, storage: Path) -> bool:
    """Range un fichier dans le stockage DVC ; False s'il y est deja intact."""
    expected = oid.removesuffix(".dir")
    target = storage / "files" / "md5" / oid[:2] / oid[2:]
    if target.exists() and md5(target) == expected:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    error = ""
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(2**attempt)
        try:
            params = {"id": file_id, "export": "download", "confirm": "t"}
            with requests.get(URL, params=params, stream=True, timeout=60) as response:
                response.raise_for_status()
                with partial.open("wb") as handle:
                    for chunk in response.iter_content(1 << 20):
                        handle.write(chunk)
            if md5(partial) == expected:
                partial.replace(target)
                return True
            error = "contenu inattendu (partage du dossier retire ou quota Google Drive depasse)"
        except requests.RequestException as problem:
            error = str(problem)
    partial.unlink(missing_ok=True)
    raise RuntimeError(f"{oid} : {error}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--force", action="store_true", help="remplace les fichiers locaux modifies")
    args = parser.parse_args(argv)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for number, (oid, file_id) in enumerate(manifest.items(), start=1):
        try:
            state = "telecharge" if download(oid, file_id, STORAGE) else "deja present"
        except RuntimeError as error:
            print(
                f"Echec du telechargement : {error}\nRelancer la commande : elle reprend ou elle s'est arretee."
            )
            return 1
        print(f"[{number}/{len(manifest)}] {oid[:8]} {state}", flush=True)
    command = [sys.executable, "-m", "dvc", "pull", "-r", "drive"] + (["--force"] if args.force else [])
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
