"""Verificação de atualizações pelas releases do GitHub e autoatualização do AppImage.

Consulta https://api.github.com/repos/<REPO>/releases/latest (rascunhos e pré-lançamentos ficam de fora),
compara com a versão em uso e, quando o TaskScope roda como AppImage, baixa o novo AppImage e o coloca
no lugar do atual (mesmo caminho: atalhos e inicialização automática continuam funcionando).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import ssl
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass

from .. import __version__

REPO = "samgomes-tools/TaskScope"
API_LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"
TIMEOUT = 15


def current_version() -> str:
    """Versão em uso. TASKSCOPE_PRETEND_VERSION=1.0.0 finge uma versão antiga (para testar a atualização)."""
    return os.environ.get("TASKSCOPE_PRETEND_VERSION") or __version__


class UpdateError(Exception):
    """Falha ao verificar ou instalar (mensagem já pronta para o usuário)."""


@dataclass
class Release:
    version: str            # "1.7.0"
    tag: str                # "v1.7.0"
    name: str
    notes: str              # corpo da release (Markdown)
    page: str               # página da release no GitHub
    published: str = ""
    asset_url: str = ""     # AppImage para x86_64 (vazio se a release não tiver)
    asset_name: str = ""
    asset_size: int = 0
    asset_sha256: str = ""  # do campo "digest" da API, quando existir


# ------------------------------------------------------------------ versões
def parse_version(v: str) -> tuple[int, ...]:
    """'v1.10.2' → (1, 10, 2). Sufixos (-beta, +build) são ignorados."""
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", v or "")
    if not m:
        return ()
    parts = [int(x) for x in m.group(1).split(".")]
    while len(parts) > 1 and parts[-1] == 0:   # 1.7 == 1.7.0
        parts.pop()
    return tuple(parts)


def is_newer(remote: str, local: str | None = None) -> bool:
    r, l = parse_version(remote), parse_version(local or current_version())
    return bool(r) and r > l


# ------------------------------------------------------------------ GitHub
# Pacotes de certificados das distros (o OpenSSL embutido no AppImage pode procurar em outra pasta)
_CA_FILES = ("/etc/ssl/certs/ca-certificates.crt",      # Arch, Debian, Ubuntu, Gentoo
             "/etc/pki/tls/certs/ca-bundle.crt",        # Fedora, RHEL
             "/etc/ssl/ca-bundle.pem",                  # openSUSE
             "/etc/ssl/cert.pem",                       # Alpine, Void
             "/etc/pki/ca-trust/extracted/pem/tls-ca-bundle.pem")
_ctx: ssl.SSLContext | None = None


def _ssl_context() -> ssl.SSLContext:
    global _ctx
    if _ctx is None:
        ctx = ssl.create_default_context()
        if not os.environ.get("SSL_CERT_FILE"):
            for path in _CA_FILES:
                if os.path.isfile(path):
                    try:
                        ctx.load_verify_locations(cafile=path)
                        break
                    except (ssl.SSLError, OSError):
                        continue
        _ctx = ctx
    return _ctx


def _request(url: str, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={
        "Accept": accept,
        "User-Agent": f"TaskScope/{__version__}",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    return urllib.request.urlopen(req, timeout=TIMEOUT, context=_ssl_context())


def _arch() -> str:
    m = os.uname().machine.lower()
    return {"amd64": "x86_64", "arm64": "aarch64"}.get(m, m)


def parse_release(data: dict) -> Release:
    tag = str(data.get("tag_name") or "")
    m = re.match(r"\s*[vV]?(\d+(?:\.\d+)*)", tag)
    rel = Release(version=m.group(1) if m else tag, tag=tag,
                  name=str(data.get("name") or tag), notes=str(data.get("body") or ""),
                  page=str(data.get("html_url") or RELEASES_PAGE),
                  published=str(data.get("published_at") or ""))
    arch = _arch()
    images = [a for a in data.get("assets") or [] if str(a.get("name", "")).lower().endswith(".appimage")]
    # prefere o da arquitetura da máquina; aceita um AppImage sem arquitetura no nome
    pick = next((a for a in images if arch in a["name"]), None)
    if pick is None:
        pick = next((a for a in images if not re.search(r"x86_64|aarch64|arm|i[3-6]86", a["name"])), None)
    if pick is not None:
        rel.asset_url = str(pick.get("browser_download_url") or "")
        rel.asset_name = str(pick.get("name") or "")
        rel.asset_size = int(pick.get("size") or 0)
        digest = str(pick.get("digest") or "")
        if digest.startswith("sha256:"):
            rel.asset_sha256 = digest.split(":", 1)[1].lower()
    return rel


def fetch_latest() -> Release:
    """Última release publicada. Levanta UpdateError com uma mensagem legível."""
    try:
        with _request(API_LATEST) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise UpdateError("Nenhuma versão publicada no GitHub ainda.") from e
        if e.code in (403, 429):
            raise UpdateError("O GitHub limitou as consultas por enquanto. Tente de novo mais tarde.") from e
        raise UpdateError(f"O GitHub respondeu com erro {e.code}.") from e
    except urllib.error.URLError as e:
        if isinstance(e.reason, ssl.SSLError):
            raise UpdateError("Falha na conexão segura com o GitHub (certificados do sistema).") from e
        raise UpdateError("Sem conexão com o GitHub. Verifique a internet.") from e
    except (TimeoutError, OSError) as e:
        raise UpdateError("Sem conexão com o GitHub. Verifique a internet.") from e
    except ValueError as e:
        raise UpdateError("Resposta inválida do GitHub.") from e
    return parse_release(data)


def check() -> Release | None:
    """A release mais nova que a versão em uso, ou None se já estiver atualizado."""
    rel = fetch_latest()
    return rel if is_newer(rel.tag) else None


# ------------------------------------------------------------------ AppImage
def appimage_path() -> str:
    """Caminho do AppImage em execução ('' quando não roda como AppImage)."""
    p = os.environ.get("APPIMAGE", "")
    return p if p and os.path.isfile(p) else ""


def can_self_update(rel: Release | None = None) -> bool:
    p = appimage_path()
    if not p or not os.access(os.path.dirname(p) or ".", os.W_OK):
        return False
    return rel is None or bool(rel.asset_url)


def _looks_like_appimage(path: str) -> bool:
    with open(path, "rb") as f:
        head = f.read(11)
    return head[:4] == b"\x7fELF" and head[8:10] == b"AI"


def download_and_install(rel: Release, progress=None, cancelled=None) -> str:
    """Baixa o AppImage da release e substitui o atual. Devolve o caminho instalado.

    progress(baixado, total) é chamado durante o download; cancelled() → True interrompe."""
    target = appimage_path()
    if not target:
        raise UpdateError("A atualização automática só funciona no AppImage.")
    if not rel.asset_url:
        raise UpdateError("Esta versão não tem AppImage para a sua arquitetura.")
    folder = os.path.dirname(target) or "."
    if not os.access(folder, os.W_OK):
        raise UpdateError(f"Sem permissão para gravar em {folder}.")
    fd, tmp = tempfile.mkstemp(prefix=".TaskScope-update-", suffix=".AppImage", dir=folder)
    sha = hashlib.sha256()
    try:
        try:
            with os.fdopen(fd, "wb") as out, _request(rel.asset_url, "application/octet-stream") as r:
                total = int(r.headers.get("Content-Length") or rel.asset_size or 0)
                done = 0
                while True:
                    if cancelled and cancelled():
                        raise UpdateError("Download cancelado.")
                    chunk = r.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    sha.update(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except urllib.error.HTTPError as e:
            raise UpdateError(f"Falha no download (erro {e.code}).") from e
        except (urllib.error.URLError, TimeoutError) as e:
            raise UpdateError("A conexão caiu durante o download.") from e
        if rel.asset_size and done != rel.asset_size:
            raise UpdateError("Download incompleto. Tente de novo.")
        if rel.asset_sha256 and sha.hexdigest() != rel.asset_sha256:
            raise UpdateError("O arquivo baixado está corrompido (SHA-256 não confere).")
        if not _looks_like_appimage(tmp):
            raise UpdateError("O arquivo baixado não é um AppImage válido.")
        mode = os.stat(target).st_mode & 0o777 if os.path.exists(target) else 0o755
        os.chmod(tmp, mode | 0o111)
        os.replace(tmp, target)       # troca atômica: o AppImage em uso continua aberto até sair
        return target
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
