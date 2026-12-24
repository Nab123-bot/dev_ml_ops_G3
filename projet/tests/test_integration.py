"""Coherence de l'infrastructure : Compose, images, dependances, CI et secrets."""

import hashlib
import json
import os
import re
import shutil
import subprocess

import pytest
import yaml

from monprojet import config
from scripts import init_env, smoke_test, validate_project

ROOT = config.ROOT
COMPOSE = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
SERVICES = COMPOSE["services"]
CORE = {"mlflow", "api", "frontend"}
WORKFLOW = ROOT.parent / ".github/workflows/ci.yml"


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def pins(name):
    return dict(re.findall(r"^([A-Za-z0-9_.-]+)==([^\s;\\]+)", read(name), flags=re.M))


def test_core_starts_without_monitoring_nor_training():
    assert {name for name, item in SERVICES.items() if "profiles" not in item} == CORE
    jobs = {name for name, item in SERVICES.items() if item.get("profiles") == ["jobs"]}
    assert {"pipeline", "drift", "retrain"} <= jobs
    assert all(SERVICES[name]["restart"] == "no" for name in jobs)


def test_expected_ports_are_configurable_and_local_only():
    expected = {"api": 8000, "frontend": 8501, "mlflow": 5000, "prometheus": 9090, "grafana": 3000}
    published = {name: item["ports"] for name, item in SERVICES.items() if "ports" in item}
    assert published.keys() == expected.keys()
    for name, port in expected.items():
        assert re.fullmatch(
            rf"\$\{{BIND_ADDRESS:-127\.0\.0\.1\}}:\$\{{\w+_PORT:-{port}\}}:{port}", published[name][0]
        )


def test_containers_never_use_localhost_to_reach_each_other():
    assert SERVICES["api"]["environment"]["MLFLOW_TRACKING_URI"] == "http://mlflow:5000"
    assert SERVICES["frontend"]["environment"]["API_BASE_URL"] == "http://api:8000"
    for name in ("prometheus/prometheus.yml", "grafana/provisioning/datasources/prometheus.yml"):
        text = read(f"monitoring/{name}")
        assert "localhost" not in text and "127.0.0.1" not in text


def test_state_is_persistent():
    assert any(volume.endswith(":/mlflow") for volume in SERVICES["mlflow"]["volumes"])
    assert "prometheus_data:/prometheus" in SERVICES["prometheus"]["volumes"]
    assert "grafana_data:/var/lib/grafana" in SERVICES["grafana"]["volumes"]
    assert "./data:/app/data:ro" in SERVICES["api"]["volumes"]
    assert not re.search(r"[A-Za-z]:\\|/home/|/Users/", read("docker-compose.yml"))


def test_images_are_pinned_non_root_and_checked():
    for name, item in SERVICES.items():
        assert not item["image"].endswith(":latest") and ":" in item["image"], name
        assert item["cap_drop"] == ["ALL"], name
    for name in ("api", "frontend", "mlflow"):
        text = read(f"docker/Dockerfile.{name}")
        assert "USER 1000:1000" in text and "HEALTHCHECK" in text and "--require-hashes" in text
        assert not re.search(r"COPY .*\b(data|models|mlflow_data)\b", text)


def test_16gb_profile_limits_every_service():
    limits = yaml.safe_load(read("docker-compose.16gb.yml"))["services"]
    assert limits.keys() == SERVICES.keys()
    units = {"m": 1 / 1024, "g": 1}
    permanent = [
        item["mem_limit"] for name, item in limits.items() if SERVICES[name].get("profiles") != ["jobs"]
    ]
    assert sum(float(value[:-1]) * units[value[-1]] for value in permanent) <= 4


def test_api_image_uses_the_libraries_that_trained_the_model():
    reference = pins("requirements.txt")
    for source in (
        "docker/requirements-api.in",
        "docker/requirements-api.txt",
        "docker/requirements-frontend.txt",
    ):
        for name, version in pins(source).items():
            assert reference.get(name, version) == version, f"{source} : {name}"
    assert pins("docker/requirements-mlflow.in")["mlflow"] == reference["mlflow"]
    assert pins("docker/requirements-api.in")["mlflow-skinny"] == reference["mlflow"]
    application = pins("requirements-app.txt")
    for name in ("fastapi", "uvicorn", "pydantic-settings", "prometheus-client"):
        assert pins("docker/requirements-api.in")[name] == application[name]


def test_env_example_has_no_secret_and_covers_compose():
    text = read(".env.example")
    assert re.search(r"^API_ADMIN_TOKEN=$", text, re.M) and re.search(
        r"^GRAFANA_ADMIN_PASSWORD=$", text, re.M
    )
    documented = set(re.findall(r"^#? ?([A-Z][A-Z0-9_]+)=", text, re.M))
    assert set(re.findall(r"\$\{([A-Z0-9_]+)", read("docker-compose.yml"))) <= documented


def test_init_env_generates_secrets_once(tmp_path, capsys):
    shutil.copy(ROOT / ".env.example", tmp_path)
    assert init_env.main(tmp_path) == 0
    values = smoke_test.read_env(tmp_path / ".env")
    assert (
        len(values["API_ADMIN_TOKEN"]) >= 32 and values["GRAFANA_ADMIN_PASSWORD"] != values["API_ADMIN_TOKEN"]
    )
    assert (tmp_path / "mlflow_data/artifacts").is_dir()
    before = (tmp_path / ".env").read_text()
    init_env.main(tmp_path)
    assert (tmp_path / ".env").read_text() == before and values[
        "API_ADMIN_TOKEN"
    ] not in capsys.readouterr().out


def test_ci_covers_the_required_steps_without_deploying():
    if not WORKFLOW.exists():
        pytest.skip("workflow hors de l'image Docker")
    text = WORKFLOW.read_text(encoding="utf-8")
    for step in ("ruff format --check", "ruff check", "mypy", "--cov", "docker compose", "smoke_test.py",
                 "upload-artifact", "promtool", "pip-audit"):  # fmt: skip
        assert step in text, step
    workflow = yaml.safe_load(text)
    assert workflow["permissions"] == {"contents": "read"}
    assert "docker push" not in text and "secrets." not in text


@pytest.mark.skipif(not shutil.which("docker"), reason="Docker absent")
def test_compose_files_are_valid_for_docker():
    command = ["docker", "compose", "-f", "docker-compose.yml", "-f", "docker-compose.16gb.yml",
               "--profile", "monitoring", "--profile", "jobs", "config", "--format", "json"]  # fmt: skip
    done = subprocess.run(command, cwd=ROOT, capture_output=True, text=True,
                          env={**os.environ, "GRAFANA_ADMIN_PASSWORD": "factice"})  # fmt: skip
    if "is not a docker command" in done.stderr or "unknown" in done.stderr[:40]:
        pytest.skip("greffon Compose absent")
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["services"].keys() == SERVICES.keys()


def test_files_are_compared_to_dvc_lock_without_cache(tmp_path, monkeypatch):
    """Sous Windows, DVC annonce data\\a.csv alors que dvc.lock contient data/a.csv."""
    source = tmp_path / "data" / "a.csv"
    source.parent.mkdir()
    source.write_text("x")
    lock = {"stages": {"prepare": {"outs": [{"path": "data/a.csv", "md5": hashlib.md5(b"x").hexdigest()}]}}}  # noqa: S324
    (tmp_path / "dvc.lock").write_text(yaml.safe_dump(lock), encoding="utf-8")
    native = str(source.relative_to(tmp_path))
    status = json.dumps({"prepare": [{"changed outs": {native: "not in cache"}}]})
    monkeypatch.setattr(validate_project, "ROOT", tmp_path)
    monkeypatch.setattr(validate_project, "run", lambda *_: status)
    assert "1 fichiers identiques" in validate_project.pipeline()
    source.write_text("modifie")
    with pytest.raises(RuntimeError, match="differents de dvc.lock"):
        validate_project.pipeline()
