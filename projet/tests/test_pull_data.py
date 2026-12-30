"""Telechargement depuis Google Drive, avec des reponses HTTP simulees."""

import hashlib
import json

import pytest
import yaml

from monprojet import config
from scripts import pull_data

CONTENT = b"mesures"
OID = hashlib.md5(CONTENT, usedforsecurity=False).hexdigest()


class Response:
    def __init__(self, content):
        self.content = content

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def raise_for_status(self):
        pass

    def iter_content(self, _size):
        yield self.content


@pytest.fixture
def drive(monkeypatch):
    calls = []
    replies = []

    def get(_url, **kwargs):
        calls.append(kwargs["params"]["id"])
        return Response(replies.pop(0))

    monkeypatch.setattr(pull_data.requests, "get", get)
    monkeypatch.setattr(pull_data.time, "sleep", lambda _: None)
    return calls, replies


def test_download_is_verified_and_not_repeated(tmp_path, drive):
    calls, replies = drive
    replies += [b"<html>quota</html>", CONTENT]
    assert pull_data.download(OID, "abc", tmp_path) is True
    assert (tmp_path / "files/md5" / OID[:2] / OID[2:]).read_bytes() == CONTENT
    assert pull_data.download(OID, "abc", tmp_path) is False
    assert calls == ["abc", "abc"]


def test_bad_content_is_never_kept(tmp_path, drive):
    drive[1].extend([b"<html>"] * pull_data.ATTEMPTS)
    with pytest.raises(RuntimeError, match="contenu inattendu"):
        pull_data.download(OID, "abc", tmp_path)
    assert not [path for path in tmp_path.rglob("*") if path.is_file()]


def test_manifest_covers_every_tracked_file():
    manifest = json.loads(pull_data.MANIFEST.read_text(encoding="utf-8"))
    pipeline = yaml.safe_load((config.ROOT / "dvc.yaml").read_text(encoding="utf-8"))["stages"]
    uncached = {
        path
        for stage in pipeline.values()
        for item in stage.get("outs", []) + stage.get("metrics", [])
        if isinstance(item, dict)
        for path, options in item.items()
        if options.get("cache") is False
    }
    lock = yaml.safe_load((config.ROOT / "dvc.lock").read_text(encoding="utf-8"))["stages"]
    outs = [out for stage in lock.values() for out in stage.get("outs", []) if out["path"] not in uncached]
    outs += yaml.safe_load((config.ROOT / "mlflow_data.dvc").read_text(encoding="utf-8"))["outs"]
    assert {out["md5"] for out in outs} <= set(manifest)
