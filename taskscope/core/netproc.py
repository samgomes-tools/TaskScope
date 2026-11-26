"""Rede por processo: contadores de bytes das conexões TCP (ss -tinp)."""
from __future__ import annotations

import re
import shutil
import time

from .util import run

_users_re = re.compile(r'pid=(\d+)')
_sent_re = re.compile(r'bytes_(?:sent|acked):(\d+)')
_recv_re = re.compile(r'bytes_received:(\d+)')


def parse_ss(text: str) -> dict[str, tuple[list[int], int, int]]:
    """{chave_socket: ([pids], bytes_enviados, bytes_recebidos)}"""
    out: dict[str, tuple[list[int], int, int]] = {}
    key = None
    pids: list[int] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if not line[0].isspace():
            cols = line.split()
            key = " ".join(cols[3:5]) if len(cols) >= 5 else line
            pids = [int(p) for p in _users_re.findall(line)]
            if key and pids:
                out[key] = (pids, 0, 0)
            continue
        if key in out:
            sent = [int(x) for x in _sent_re.findall(line)]
            recv = _recv_re.search(line)
            out[key] = (out[key][0], max(sent) if sent else 0, int(recv.group(1)) if recv else 0)
    return out


class NetPerProcess:
    def __init__(self) -> None:
        self.ok = shutil.which("ss") is not None
        self.prev: dict[str, tuple[int, int]] = {}
        self.prev_t = 0.0

    def sample(self) -> dict[int, float]:
        """Bytes/s (enviado + recebido) por PID."""
        if not self.ok:
            return {}
        rc, text = run(["ss", "-tinpH"], timeout=3)
        if rc != 0:
            if rc == 127:
                self.ok = False
            return {}
        now = time.monotonic()
        socks = parse_ss(text)
        dt = now - self.prev_t if self.prev_t else 0
        rates: dict[int, float] = {}
        cur = {}
        for key, (pids, s, r) in socks.items():
            cur[key] = (s, r)
            if dt <= 0:
                continue
            ps, pr = self.prev.get(key, (s, r))
            delta = max(0, s - ps) + max(0, r - pr)
            if delta:
                pid = pids[0]
                rates[pid] = rates.get(pid, 0.0) + delta / dt
        self.prev, self.prev_t = cur, now
        return rates
