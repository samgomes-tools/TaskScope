"""Verificação de atualizações (sem rede: as respostas do GitHub são simuladas)."""
import hashlib
import io
import json
import os
import stat
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from taskscope.core import updater as U


class _Resp(io.BytesIO):
    def __init__(self, data: bytes):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def _release(tag="v9.9.0", data=b"", digest=True):
    asset = {"name": f"TaskScope-{tag[1:]}-x86_64.AppImage", "size": len(data),
             "browser_download_url": "https://example.invalid/TaskScope.AppImage"}
    if digest:
        asset["digest"] = "sha256:" + hashlib.sha256(data).hexdigest()
    return {"tag_name": tag, "name": f"TaskScope {tag}", "body": "- Novidade",
            "html_url": "https://github.com/samgomes-tools/TaskScope/releases/tag/" + tag,
            "assets": [{"name": "TaskScope-src.tar.gz", "size": 1, "browser_download_url": "x"}, asset]}


def test_versions():
    assert U.parse_version("v1.10.2") == (1, 10, 2)
    assert U.parse_version("1.7") == U.parse_version("1.7.0")
    assert U.parse_version("lixo") == ()
    assert U.is_newer("v1.7.0", "1.6.0")
    assert U.is_newer("1.10.0", "1.9.9")
    assert not U.is_newer("v1.6.0", "1.6.0")
    assert not U.is_newer("v1.5.9", "1.6.0")
    assert not U.is_newer("", "1.6.0")


def test_parse_release_picks_appimage(monkeypatch):
    monkeypatch.setattr(U, "_arch", lambda: "x86_64")
    rel = U.parse_release(_release(data=b"abc"))
    assert rel.version == "9.9.0" and rel.tag == "v9.9.0"
    assert rel.asset_name.endswith("x86_64.AppImage")
    assert rel.asset_sha256 == hashlib.sha256(b"abc").hexdigest()
    assert rel.notes == "- Novidade"


def test_parse_release_real_github_format(monkeypatch):
    """Formato da release publicada: tag sem "v" e extensão .appimage minúscula."""
    monkeypatch.setattr(U, "_arch", lambda: "x86_64")
    rel = U.parse_release({"tag_name": "1.6.0", "name": "TaskScope-1.6.0-x86_64", "assets": [
        {"name": "TaskScope-1.6.0-x86_64.appimage", "size": 59718136,
         "digest": "sha256:" + "ab" * 32, "browser_download_url": "https://example.invalid/a"}]})
    assert rel.version == "1.6.0" and rel.asset_size == 59718136 and rel.asset_sha256 == "ab" * 32
    assert not U.is_newer(rel.tag, "1.6.0") and U.is_newer(rel.tag, "1.5.2")


def test_check_newer_and_current(monkeypatch):
    monkeypatch.setattr(U, "_request", lambda url, accept="": _Resp(json.dumps(_release("v99.0.0")).encode()))
    assert U.check() is not None
    monkeypatch.setattr(U, "_request", lambda url, accept="": _Resp(json.dumps(_release("v0.1.0")).encode()))
    assert U.check() is None


def test_offline_message(monkeypatch):
    import urllib.error

    def boom(url, accept=""):
        raise urllib.error.URLError("sem rede")
    monkeypatch.setattr(U, "_request", boom)
    with pytest.raises(U.UpdateError, match="conexão"):
        U.fetch_latest()


def _fake_appimage(extra=b""):
    return b"\x7fELF\x02\x01\x01\x00AI\x02" + b"\x00" * 100 + extra


def test_download_and_install(tmp_path, monkeypatch):
    old = tmp_path / "TaskScope-1.6.0-x86_64.AppImage"
    old.write_bytes(_fake_appimage(b"velho"))
    old.chmod(0o755)
    new = _fake_appimage(b"novo")
    monkeypatch.setenv("APPIMAGE", str(old))
    monkeypatch.setattr(U, "_arch", lambda: "x86_64")
    monkeypatch.setattr(U, "_request", lambda url, accept="": _Resp(new))
    rel = U.parse_release(_release(data=new))
    assert U.can_self_update(rel)
    seen = []
    path = U.download_and_install(rel, progress=lambda d, t: seen.append((d, t)))
    assert path == str(old)
    assert old.read_bytes() == new
    assert old.stat().st_mode & stat.S_IXUSR
    assert seen and seen[-1] == (len(new), len(new))
    assert [p.name for p in tmp_path.iterdir()] == [old.name]      # sem arquivo temporário sobrando


def test_download_rejects_bad_checksum(tmp_path, monkeypatch):
    old = tmp_path / "TaskScope.AppImage"
    old.write_bytes(_fake_appimage(b"velho"))
    monkeypatch.setenv("APPIMAGE", str(old))
    monkeypatch.setattr(U, "_arch", lambda: "x86_64")
    rel = U.parse_release(_release(data=_fake_appimage(b"certo")))
    monkeypatch.setattr(U, "_request", lambda url, accept="": _Resp(_fake_appimage(b"errad")))
    with pytest.raises(U.UpdateError, match="SHA-256"):
        U.download_and_install(rel)
    assert old.read_bytes() == _fake_appimage(b"velho")
    assert [p.name for p in tmp_path.iterdir()] == [old.name]


def test_download_rejects_non_appimage(tmp_path, monkeypatch):
    old = tmp_path / "TaskScope.AppImage"
    old.write_bytes(_fake_appimage())
    monkeypatch.setenv("APPIMAGE", str(old))
    monkeypatch.setattr(U, "_arch", lambda: "x86_64")
    html = b"<html>not found</html>"
    rel = U.parse_release(_release(data=html))
    monkeypatch.setattr(U, "_request", lambda url, accept="": _Resp(html))
    with pytest.raises(U.UpdateError, match="AppImage"):
        U.download_and_install(rel)


def test_not_appimage(monkeypatch):
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert not U.can_self_update()
    with pytest.raises(U.UpdateError):
        U.download_and_install(U.Release("9", "v9", "", "", "", asset_url="x"))
