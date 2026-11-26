"""Serviços do systemd (do sistema e do usuário)."""
from __future__ import annotations

import json
from dataclasses import dataclass

from .util import RootShell, run


@dataclass
class Service:
    name: str
    description: str
    load: str
    active: str        # active / inactive / failed ...
    sub: str           # running / exited / dead ...
    enabled: str       # enabled / disabled / static / masked ...
    pid: int = 0

    @property
    def status_label(self) -> str:
        return {"running": "Em execução", "exited": "Concluído", "dead": "Parado",
                "failed": "Falhou", "waiting": "Aguardando", "listening": "Escutando",
                "auto-restart": "Reiniciando", "start": "Iniciando",
                "stop": "Parando"}.get(self.sub, self.sub.capitalize() if self.sub else "—")

    @property
    def startup_label(self) -> str:
        return {"enabled": "Automático", "enabled-runtime": "Automático (sessão)",
                "disabled": "Manual", "static": "Estático", "masked": "Desativado",
                "indirect": "Indireto", "generated": "Gerado", "alias": "Alias",
                "linked": "Vinculado"}.get(self.enabled, self.enabled or "—")


def _ctl(user: bool) -> list[str]:
    return ["systemctl", "--user"] if user else ["systemctl"]


def parse_units_json(units_text: str, files_text: str) -> dict[str, Service]:
    out: dict[str, Service] = {}
    try:
        units = json.loads(units_text or "[]")
    except json.JSONDecodeError:
        units = []
    for u in units:
        name = u.get("unit", "")
        if not name.endswith(".service"):
            continue
        out[name] = Service(name=name, description=u.get("description", ""), load=u.get("load", ""),
                            active=u.get("active", ""), sub=u.get("sub", ""), enabled="")
    try:
        files = json.loads(files_text or "[]")
    except json.JSONDecodeError:
        files = []
    for f in files:
        name = f.get("unit_file", "")
        if not name.endswith(".service") or name.endswith("@.service"):
            continue
        s = out.get(name)
        if s is None:
            out[name] = Service(name=name, description="", load="not-loaded", active="inactive",
                                sub="dead", enabled=f.get("state", ""))
        else:
            s.enabled = f.get("state", "")
    return out


def parse_show(text: str) -> dict[str, dict]:
    """Saída de `systemctl show -p Id,MainPID,...` (blocos separados por linha vazia)."""
    blocks, cur = {}, {}
    for line in text.splitlines() + [""]:
        if not line.strip():
            if cur.get("Id"):
                blocks[cur["Id"]] = cur
            cur = {}
            continue
        if "=" in line:
            k, v = line.split("=", 1)
            cur[k] = v
    return blocks


def list_services(user: bool = False) -> tuple[list[Service], str]:
    """(serviços, mensagem de erro)"""
    rc, units = run(_ctl(user) + ["list-units", "--type=service", "--all", "--no-pager",
                                  "--output=json"], timeout=10)
    if rc != 0:
        return [], ("O systemd não está disponível neste sistema." if rc == 127 or
                    "System has not been booted" in units or "Failed to connect" in units
                    else units.strip())
    rc2, files = run(_ctl(user) + ["list-unit-files", "--type=service", "--no-pager",
                                   "--output=json"], timeout=10)
    svcs = parse_units_json(units, files if rc2 == 0 else "[]")
    loaded = [s.name for s in svcs.values() if s.load == "loaded"]
    # MainPID e descrição (em lotes para não estourar a linha de comando)
    for i in range(0, len(loaded), 200):
        chunk = loaded[i:i + 200]
        rc3, show = run(_ctl(user) + ["show", "-p", "Id,MainPID,Description,UnitFileState",
                                      "--"] + chunk, timeout=10)
        if rc3 != 0:
            continue
        for name, kv in parse_show(show).items():
            s = svcs.get(name)
            if not s:
                continue
            try:
                s.pid = int(kv.get("MainPID", "0"))
            except ValueError:
                pass
            s.description = s.description or kv.get("Description", "")
            s.enabled = s.enabled or kv.get("UnitFileState", "")
    return sorted(svcs.values(), key=lambda s: s.name.lower()), ""


def control(name: str, verb: str, user: bool) -> tuple[int, str]:
    """verb: start, stop, restart, enable, disable, mask, unmask."""
    assert verb in ("start", "stop", "restart", "enable", "disable", "mask", "unmask", "reload")
    if not name.endswith(".service"):
        raise ValueError("nome de serviço inválido")
    if user:
        return run(["systemctl", "--user", verb, "--", name], timeout=30)
    # Para o sistema: tenta direto (o polkit pode autorizar), senão o shell root.
    rc, out = run(["systemctl", "--no-ask-password", verb, "--", name], timeout=30)
    if rc == 0:
        return rc, out
    return RootShell.run(["systemctl", verb, "--", name])


def service_status(name: str, user: bool) -> str:
    rc, out = run(_ctl(user) + ["status", "--no-pager", "-n", "30", "--", name], timeout=10)
    return out
