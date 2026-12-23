import logging
import sys
from pathlib import Path
from typing import Any, Optional
from api.config import settings

logger = logging.getLogger("energyflow.model_service")

PROJET_DIR = Path(__file__).resolve().parents[2] / "projet"
if PROJET_DIR.exists():
    sys.path = [str(PROJET_DIR)] + [
        p for p in sys.path if p not in ("", str(PROJET_DIR.parent))
    ]
    # Purge éventuelle d'un ancien module 'monprojet' déjà en cache
    for mod in list(sys.modules):
        if mod == "monprojet" or mod.startswith("monprojet."):
            del sys.modules[mod]


class ModelUnavailableError(RuntimeError):
    """Levée lorsque le modèle champion ne peut pas être chargé."""


class ModelService:
    def __init__(self) -> None:
        self._champion: Optional[Any] = None
        self._last_error: Optional[str] = None

    def load_champion(self) -> None:
        try:
            from monprojet.mlops.registry import load_model

            champion = load_model()
            if champion is None:
                raise ModelUnavailableError("load_model() a retourné None.")
            if not hasattr(champion, "forecast_day"):
                raise ModelUnavailableError("Le modèle approuvé ne fournit pas forecast_day().")
            if not getattr(champion, "input_schema", None):
                raise ModelUnavailableError("Le contrat d'entrée du modèle approuvé est absent.")
            if not getattr(champion, "output_schema", None):
                raise ModelUnavailableError("Le contrat de sortie du modèle approuvé est absent.")
            self._champion = champion
            self._last_error = None
            logger.info(
                "Modèle champion chargé: %s (version=%s)",
                settings.mlflow_model_name,
                getattr(champion, "version", "unknown"),
            )
        except LookupError as exc:
            self._champion = None
            self._last_error = f"Aucun champion promu: {exc}"
            logger.error("%s", self._last_error)
        except Exception as exc:
            self._champion = None
            self._last_error = str(exc)
            logger.error("Échec de chargement du modèle champion: %s", exc)

    @property
    def is_ready(self) -> bool:
        return self._champion is not None

    @property
    def last_error(self) -> Optional[str]:
        return self._last_error

    def get_model(self) -> Any:
        if self._champion is None:
            raise ModelUnavailableError(
                self._last_error or "Modèle champion indisponible."
            )
        return self._champion

    def reload(self) -> bool:
        self.load_champion()
        return self.is_ready


model_service = ModelService()
