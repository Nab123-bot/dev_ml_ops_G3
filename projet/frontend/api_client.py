import os

import httpx

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000")


class EnergyFlowClient:
    def __init__(self, base_url: str = API_BASE_URL, timeout: float = 30.0):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def _get(self, path: str, params: dict | None = None) -> tuple[int, dict]:
        with httpx.Client(timeout=self.timeout) as client:
            r = client.get(f"{self.base_url}{path}", params=params)
            try:
                body = r.json()
            except Exception:
                body = {"detail": r.text}
            return r.status_code, body

    def _post(self, path: str, json_payload: dict) -> tuple[int, dict]:
        with httpx.Client(timeout=self.timeout) as client:
            r = client.post(f"{self.base_url}{path}", json=json_payload)
            try:
                body = r.json()
            except Exception:
                body = {"detail": r.text}
            return r.status_code, body

    def health(self):
        return self._get("/health")

    def ready(self):
        return self._get("/ready")

    def model_info(self):
        return self._get("/model/info")

    def model_metrics(self):
        return self._get("/model/metrics")

    def buildings(self):
        return self._get("/buildings")

    def history(self, building_id: str, start_date=None, end_date=None, limit: int = 500):
        return self._get(
            "/data/history",
            params={
                name: value
                for name, value in {
                    "building_id": building_id,
                    "start_date": start_date,
                    "end_date": end_date,
                    "limit": limit,
                }.items()
                if value is not None
            },
        )

    def predict(self, payload: dict):
        return self._post("/predict", payload)

    def predict_batch(self, payload: dict):
        return self._post("/predict/batch", payload)
