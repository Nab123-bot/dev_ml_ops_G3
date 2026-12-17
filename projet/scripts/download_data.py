"""Telecharge les trois fichiers officiels BDG2."""
import logging
import sys
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from monprojet import config
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
LOGGER = logging.getLogger(__name__)

def download(url, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 1024:
        LOGGER.info("Deja present: %s", destination)
        return destination
    temporary = destination.with_suffix(destination.suffix + ".part")
    with requests.get(url, stream=True, timeout=(15, 120)) as response:
        response.raise_for_status()
        with temporary.open("wb") as output:
            for block in response.iter_content(1024 * 1024):
                if block:
                    output.write(block)
    temporary.replace(destination)
    LOGGER.info("Telecharge: %s (%d octets)", destination, destination.stat().st_size)
    return destination

def main():
    for filename, remote_path in config.BDG2_FILES.items():
        download(f"{config.BDG2_BASE_URL}/{remote_path}", config.RAW_DATA_DIR / filename)

if __name__ == "__main__":
    main()
