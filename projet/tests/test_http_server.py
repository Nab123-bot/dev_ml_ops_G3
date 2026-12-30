"""Contrat verifie a travers un vrai serveur HTTP MLflow, comme en production, puis apres redemarrage."""
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from test_promotion import GOOD, document_evaluation

from monprojet.mlops import pipeline, promotion, registry, rollback, tracking


@pytest.fixture
def server(tmp_path, monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    running = []

    def start():
        # Groupe de processus propre : mlflow lance des processus fils.
        options = {} if os.name == "nt" else {"start_new_session": True}
        running.append(subprocess.Popen(
            [sys.executable, "-m", "mlflow", "server", "--host", "127.0.0.1", "--port", str(port),
             "--workers", "1", "--backend-store-uri", f"sqlite:///{(tmp_path / 'server.db').as_posix()}",
             "--artifacts-destination", (tmp_path / "store").as_uri()],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options))
        for _ in range(120):
            try:
                urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"{url}/health", timeout=2)
                return
            except OSError:
                time.sleep(0.5)
        pytest.fail("Serveur MLflow non demarre")

    def stop():
        process = running.pop()
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], capture_output=True)
        else:
            os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=30)

    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1")
    monkeypatch.setenv("MLFLOW_TRACKING_URI", url)
    monkeypatch.setenv("MLFLOW_EXPERIMENT_NAME", "tests-http")
    monkeypatch.setenv("MLFLOW_MODEL_NAME", "Test-Http")
    monkeypatch.delenv("MLFLOW_ARTIFACT_ROOT", raising=False)
    start()
    yield lambda: (stop(), start())
    if running:
        stop()


def test_promotion_rollback_and_restart_over_http(server, trained_dir, tmp_path):
    for _ in range(2):
        run_id = tracking.log_training(pipeline.training_sample(), trained_dir)
        document_evaluation(run_id, GOOD)
        registry.register(run_id)
        assert promotion.promote(test_runner=lambda: True)["accepted"]
    champion = registry.load_model(cache_dir=tmp_path / "a")
    assert champion.version == 2 and isinstance(champion.version, int)
    assert rollback.rollback(1)["new_champion"] == 1

    server()  # redemarrage : base et artefacts conserves
    restored = registry.load_model(cache_dir=tmp_path / "b")
    assert restored.version == 1
    assert (restored.directory / "quantiles.joblib").read_bytes() == (trained_dir / "quantiles.joblib").read_bytes()
