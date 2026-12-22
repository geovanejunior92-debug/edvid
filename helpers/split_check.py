"""Confere a tela dividida no vídeo PRONTO: linha dura, legenda apagada na dissolução, rosto cortado.

    python helpers/split_check.py final.mp4 --ini 2.6 --fim 58 [--job job.json]   # exit 1 se houver ERRO

Sem --job, a dissolução é tomada como 1950-2334 (4K). Lê o arquivo entregue, não a intenção do job:
foi assim que a linha reta do lote18 passou por revisão de quadros sem ninguém ver.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

import vision_scan

LW, LH = 540, 960


def cinza(video: str, t: float) -> np.ndarray | None:
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", f"{t:.3f}", "-i", video, "-frames:v", "1",
                          "-vf", f"scale={LW}:{LH}:flags=area,format=gray", "-f", "rawvideo", "-"],
                         capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(LH, LW).astype(np.float32) if len(raw) == LW * LH else None


def linha_dura(quadro: np.ndarray, de: float, ate: float) -> tuple[float, float]:
    """(força, posição de 0 a 1) da emenda reta mais forte entre `de` e `ate`.

    Emenda cruza a tela de ponta a ponta: o degrau aparece em quase todas as colunas, inclusive nas
    duas margens, e é muito maior que o das linhas vizinhas. Cartão de aspas, tarja, prateleira e mesa
    não chegam às duas margens.
    """
    d = np.abs(quadro[1:] - quadro[:-1])
    p = np.minimum(np.median(d[:, :int(0.045 * LW)], axis=1), np.median(d[:, int(0.90 * LW):], axis=1))
    a, b = max(14, int(de * LH)), min(LH - 16, int(ate * LH))
    f = np.array([p[k] - 2 * np.median(np.r_[p[k - 14:k - 3], p[k + 4:k + 15]]) for k in range(a, b)])
    k = a + int(f.argmax())
    forca = float(f.max())
    # prateleira toca as duas margens, mas some no meio; o branco do cartão não conta
    livre = np.maximum(quadro[k], quadro[k + 1]) < 235
    if livre.sum() < 0.1 * LW or (d[k][livre] > 0.3 * forca).mean() < 0.6:
        return 0.0, k / LH
    return forca, k / LH


def faixa(moldura: dict, t: float) -> tuple[float, float]:
    """Dissolução (0 a 1) em vigor no instante t do conteúdo."""
    larg = moldura.get("fade_largura", 384)
    if moldura.get("trechos"):
        at = [x for x in moldura["trechos"] if x["t"] <= t + 0.01] or moldura["trechos"][:1]
        f = at[-1]["fade_ini"]
        return f / 3840, (f + larg) / 3840
    return moldura.get("fade_ini", 1748) / 3840, moldura.get("fade_fim", 2132) / 3840


def limpar(s: str) -> str:
    return re.sub(r"\W", "", s).lower()


def conferir(video: str, ini: float, fim: float, moldura: dict | None = None, vel: float = 1.07,
             passo: float = 1.0, pular=()) -> dict:
    """pular: [(a, b)] em segundos do conteúdo já cortado em que não há divisão (tela cheia, insert)."""
    dentro = lambda t: any(a - 0.1 <= (t - ini) * vel <= b + 0.1 for a, b in pular)
    mold = moldura or {"trechos": [{"t": 0, "y": 0, "fade_ini": 1950}]}
    erros, avisos = [], []
    # abertura e meio: a linha pode existir só num deles
    fortes = []
    for t in sorted({0.4, 1.0, max(0.2, ini - 0.4)} | {round(x, 2) for x in np.linspace(ini + 0.5, fim - 0.5, 6)}):
        q = None if dentro(t) else cinza(video, t)
        if q is not None:
            a, b = faixa(mold, max(0.0, (t - ini) * vel))
            f, y = linha_dura(q, a - 0.06, max(b + 0.04, 0.60))
            if f > 8:
                fortes.append((t, y, f))
    for t, y, f in fortes:                       # a mesma altura em dois instantes: emenda, não objeto da cena
        if sum(abs(y - y2) < 0.004 for _, y2, _ in fortes) >= 2:
            erros.append(f"linha reta em {t:.1f}s, a {y:.0%} da altura (força {f:.0f})")
    lidos = [q for q in vision_scan.ler(video, passo, ini + 0.3, fim - 0.2) if not dentro(q["t"])]
    vezes: dict[str, int] = {}
    for q in lidos:
        for s in {limpar(x[4]) for x in q["text"]}:
            vezes[s] = vezes.get(s, 0) + 1
    apagada, boca, cobre = {}, {}, {}      # instante -> exemplo
    for q in lidos:
        a, b = faixa(mold, (q["t"] - ini) * vel)
        for x, y, w, h, s in q["text"]:
            c = limpar(s)
            # texto parado (livro, placa) não é legenda; pequeno demais é ruído do leitor
            if len(c) < 3 or w < 0.10 or vezes[c] > max(3, 0.3 * len(lidos)):
                continue
            if y + h > a + 0.3 * (b - a) and y < b - 0.15 * (b - a):
                apagada[q["t"]] = s
        for x, y, w, h, conf in q["faces"]:
            if conf < 0.4 or w < 0.1:
                continue
            meio, bc = y + h / 2, y + 0.85 * h
            if meio < a and bc > a + 0.35 * (b - a):
                boca[q["t"]] = 1
            elif meio > b and y + 0.1 * h < b - 0.35 * (b - a):
                cobre[q["t"]] = 1
    n = max(1, len(lidos))
    hora = lambda v: ", ".join(f"{t:.0f}s" for t in sorted(v)[:6])
    if len(apagada) >= max(2, 0.05 * n):
        avisos.append(f"legenda do conteúdo apagada na dissolução em {len(apagada)} de {n} quadros "
                      f"({hora(apagada)}; ex.: {apagada[min(apagada)]!r})")
    if len(boca) >= max(2, 0.05 * n):
        avisos.append(f"boca do conteúdo na dissolução em {len(boca)} de {n} quadros ({hora(boca)})")
    if len(cobre) >= max(2, 0.05 * n):
        avisos.append(f"dissolução em cima do rosto de baixo em {len(cobre)} de {n} quadros ({hora(cobre)})")
    return {"erros": erros, "avisos": avisos, "quadros": n}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--ini", type=float, default=2.6, help="fim da abertura, em segundos do vídeo pronto")
    ap.add_argument("--fim", type=float, required=True, help="início da saída em tela cheia")
    ap.add_argument("--job", type=Path)
    a = ap.parse_args()
    m = json.loads(a.job.read_text()).get("moldura") if a.job else None
    r = conferir(a.video, a.ini, a.fim, m)
    for x in r["erros"]:
        print("ERRO", x)
    for x in r["avisos"]:
        print("AVISO", x)
    print("limpo" if not (r["erros"] or r["avisos"]) else f"{len(r['erros'])} erro(s), {len(r['avisos'])} aviso(s)")
    sys.exit(1 if r["erros"] else 0)
