"""Rosto e texto queimado por quadro, pelo Vision do macOS. Local, sem rede e sem dependência.

`ler(video, passo, ini, fim)` devolve [{"t", "faces": [[x,y,w,h,conf]], "text": [[x,y,w,h,str]]}],
de 0 a 1, origem no alto à esquerda. Compila `vision_scan.swift` uma vez em ~/Library/Caches/edvid.
A primeira leitura do dia pode levar ~1 min (o macOS carrega o modelo); depois, ~0,16 s por quadro.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

FONTE = Path(__file__).with_suffix(".swift")
CACHE = Path.home() / "Library/Caches/edvid"


def binario() -> Path:
    marca = hashlib.sha256(FONTE.read_bytes()).hexdigest()[:12]
    b = CACHE / f"vision_scan-{marca}"
    if b.exists():
        return b
    if not shutil.which("swiftc"):
        raise RuntimeError("swiftc não encontrado: instale as Command Line Tools (xcode-select --install).")
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = b.with_suffix(".tmp")
    subprocess.run(["swiftc", "-O", str(FONTE), "-o", str(tmp)], check=True, capture_output=True, text=True)
    tmp.replace(b)
    return b


def ler(video: str, passo: float = 0.5, ini: float = 0.0, fim: float | None = None) -> list[dict]:
    cmd = [str(binario()), str(video), str(passo), str(ini)] + ([str(fim)] if fim is not None else [])
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip() or f"vision_scan saiu com {r.returncode}")
    return [json.loads(l) for l in r.stdout.splitlines() if l.strip()]


def texto_no_rosto(quadros: list[dict]) -> list[tuple[float, str]]:
    """Texto por cima dos olhos, do nariz ou da boca. Placa e livro ficam atrás da pessoa, então
    texto lido dentro do rosto é sempre coisa que a edição pôs em cima."""
    achou = []
    for q in quadros:
        for x, y, w, h, c in q["faces"]:
            if c < 0.5 or w < 0.1:
                continue
            fx0, fx1, fy0, fy1 = x + 0.12 * w, x + 0.88 * w, y + 0.18 * h, y + 0.92 * h
            for tx, ty, tw, th, s in q["text"]:
                larg = min(fx1, tx + tw) - max(fx0, tx)
                alt = min(fy1, ty + th) - max(fy0, ty)
                if len(s.strip()) >= 2 and larg > 0.25 * (fx1 - fx0) and alt > 0.5 * th:
                    achou.append((q["t"], s))
                    break
    return achou
