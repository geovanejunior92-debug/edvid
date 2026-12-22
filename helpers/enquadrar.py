"""Enquadramento automático da tela dividida (Formato 3): calcula `moldura.trechos` de um job.

Para cada cena do conteúdo procura a posição em que o rosto fica inteiro e a legenda queimada NÃO cai
na dissolução (ou aparece inteira acima dela, ou some inteira abaixo). Sem zoom: só desliza o recorte
e, quando não cabe, desce a divisão naquela cena. A posição só muda em corte de cena.

    python helpers/enquadrar.py job.json            # mostra o que faria
    python helpers/enquadrar.py job.json --gravar   # escreve job["moldura"] (guarda a anterior)
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np

import vision_scan

BASE, TETO = 1950, 2230        # início da dissolução em 4K: normal e o mais baixo permitido
LARGURA, FOLGA = 384, 132      # dissolução e quanto a cabeça de baixo entra nela
PASSO = 0.5


def dimensoes(arq: str) -> tuple[int, int]:
    s = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                 "stream=width,height", "-of", "csv=p=0:s=x", arq], text=True)
    w, h = s.strip().split("x")[:2]
    return int(w), int(h)


def cortes_de_cena(arq: str, ini: float, fim: float) -> list[float]:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-ss", str(ini), "-to", str(fim), "-i", arq, "-an",
                        "-vf", "scale=180:-2,select='gt(scene,0.22)',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True).stderr
    return [ini + float(x) for x in re.findall(r"pts_time:([0-9.]+)", r)]


def rosto_principal(faces, antes=None):
    """O maior rosto; entre parecidos, o mais perto do anterior."""
    f = [x for x in faces if x[4] >= 0.4 and x[2] >= 0.08]
    if not f:
        return None
    maior = max(x[2] * x[3] for x in f)
    f = [x for x in f if x[2] * x[3] >= 0.6 * maior]
    return min(f, key=lambda x: abs(x[1] - antes[1])) if antes else max(f, key=lambda x: x[2] * x[3])


def obstaculos(quadro: dict, h720: float, antes=None) -> dict:
    """Tudo em pixels da fonte a 720 de largura."""
    r = rosto_principal(quadro["faces"], antes)
    d = {"rosto": None, "bruto": r, "texto": []}
    if r:
        y, a = r[1] * h720, r[3] * h720
        fim = h720 - 6                                            # o que a fonte já cortou não conta
        d["rosto"] = (y - 0.35 * a, y + 0.15 * a, min(y + 0.85 * a, fim), min(y + 1.04 * a, fim))  # alto, testa, boca, queixo
    for x, y, w, a, s in quadro["text"]:
        if len(re.sub(r"\W", "", s)) >= 2 and a * h720 < 130 and w > a * h720 / 720:   # fora texto em pé e ruído
            d["texto"].append((y * h720, (y + a) * h720))
    return d


def custo(obs: list[dict], y: float, f: float, largura: float = LARGURA) -> float:
    """Quanto a posição (y, início da dissolução f) estraga a cena. Zero é perfeito."""
    fundo, sumiu = y + f / 3, y + (f + 0.8 * largura) / 3
    c = 0.0
    for o in obs:
        if o["rosto"]:
            alto, testa, boca, queixo = o["rosto"]
            c += max(0, y - alto) / 40 + 6 * max(0, y - testa) / 40
            c += 5 * max(0, boca - fundo) / 40 + 1.5 * max(0, queixo - fundo) / 40
        for a, b in o["texto"]:
            if b > fundo + 0.2 * largura / 3 and a < sumiu:       # apagado pela dissolução (até 20% dela ainda se lê bem)
                c += 4.0
            elif a < y < b:                       # cortado pela borda de cima
                c += 1.0
    c /= max(1, len(obs))
    return c + 0.0006 * y + 0.0012 * abs(f - BASE)


def outro_reator(quadros: list[dict], h720: float) -> float | None:
    """Conteúdo que já é uma reação: há outra pessoa parada na metade de baixo quase o vídeo todo.
    Devolve o alto da cabeça dela (a dissolução precisa terminar antes) ou None."""
    if h720 < 1000:                                      # conteúdo curto: não há metade de baixo
        return None
    topos = []
    for q in quadros:
        f = [x for x in q["faces"] if x[4] >= 0.4 and x[1] + x[3] / 2 > 0.6]
        if f:
            x = max(f, key=lambda k: k[2] * k[3])
            topos.append((x[1] - 0.5 * x[3]) * h720)
    if len(quadros) < 6 or len(topos) < 0.7 * len(quadros):
        return None
    if np.percentile(topos, 90) - np.percentile(topos, 10) > 0.08 * h720:
        return None
    t = float(np.percentile(topos, 10))
    return t if t > 0.5 * h720 else None                 # rosto que já começa em cima é a pessoa do conteúdo


def emenda_gravada(arq: str, ini: float, fim: float, h720: float) -> float | None:
    """Linha reta que já vem no conteúdo (recorte de outra montagem): a dissolução termina antes dela."""
    from split_check import cinza, linha_dura
    pos = []
    for t in np.linspace(ini + 0.5, fim - 0.5, 7):
        q = cinza(arq, float(t))
        if q is not None:
            f, y = linha_dura(q, 0.45, 0.97)
            if f > 8:
                pos.append(y * h720)
    if len(pos) < 4:
        return None
    m = float(np.median(pos))
    return m if sum(abs(p - m) < 0.012 * h720 for p in pos) >= 4 else None


def resolver(cenas, h720: float, largura: float = LARGURA, limite: float | None = None) -> list[dict]:
    """cenas: [(ini, fim, [obstaculos])] -> [{t, y, fade_ini, custo}].
    limite: linha da fonte que não pode aparecer (outro reator embaixo)."""
    # a imagem real precisa entrar na dissolução; e nada do outro reator pode vazar
    cabe = [f for f in range(BASE - 350, TETO + 1, 40)
            if (f + 0.35 * largura) / 3 <= h720 and (limite is None or (f + 0.9 * largura) / 3 <= limite)]
    alturas = [f for f in cabe if f >= BASE] or cabe[-1:] or [BASE - 350]
    if h720 < 1000:
        # conteúdo curto foi recortado por algum motivo (em geral, outro reator logo abaixo). A dissolução
        # termina dentro dele; só passa do fim para salvar a boca de quem fala.
        fundo = min(h720, limite) if limite is not None else h720
        dentro = [f for f in range(BASE - 350, TETO + 1, 40) if f + (largura if fundo == h720 else 0.9 * largura) <= 3 * fundo + 30][-1:]
        bocas = [o["rosto"][2] for _, _, v in cenas for o in v if o["rosto"]]
        if dentro and (not bocas or np.percentile(bocas, 80) <= dentro[0] / 3 + 0.1 * largura):
            alturas = dentro

    def melhor(obs, f):
        ymax = max(0, h720 - (f + largura / 2) / 3)
        if limite is not None:
            ymax = max(0, min(ymax, limite - (f + 0.9 * largura) / 3))
        if h720 < 1000:
            ymax = min(ymax, max(0, h720 - (f + largura) / 3 + 10))
        return min(((custo(obs, y, f, largura), y) for y in np.arange(0, ymax + 1, 10)), key=lambda x: x[0])

    tab = [{f: melhor(o, f) for f in alturas} for _, _, o in cenas]
    dur = np.array([b - a for a, b, _ in cenas])
    # uma altura só para o vídeo todo: a pessoa de baixo não fica subindo e descendo
    geral = min(alturas, key=lambda f: float(sum(d * t[f][0] for d, t in zip(dur, tab)) / dur.sum()))
    saida = []
    for (a, b, _), t in zip(cenas, tab):
        f = geral
        if b - a >= 3:                                   # cena longa pode ter a própria altura, se compensar muito
            g = min(alturas, key=lambda k: t[k][0])
            if t[geral][0] - t[g][0] > 0.6:
                f = g
        saida.append({"t": a, "y": int(t[f][1]), "fade_ini": int(f), "custo": round(t[f][0], 2)})
    return saida


def analisar(arq: str, ini: float, fim: float, cortes=()) -> dict:
    w, h = dimensoes(arq)
    h720 = h * 720 / w
    lim = [ini] + [c for c in cortes_de_cena(arq, ini, fim) if ini + 0.3 < c < fim - 0.3] + [fim]
    juntas = [lim[0]]
    for c in lim[1:-1]:                                  # cena de menos de 0,7 s segue a anterior
        if c - juntas[-1] >= 0.7:
            juntas.append(c)
    juntas.append(fim)
    fora = lambda t: any(a <= t < b for a, b in cortes)
    lidos = [q for q in vision_scan.ler(arq, PASSO, ini + 0.05, fim) if not fora(q["t"])]
    limite = outro_reator(lidos, h720)
    emenda = emenda_gravada(arq, ini, fim, h720)
    if emenda is not None:
        # só é limite se quem fala está acima dela; título em cima e rosto embaixo é o próprio conteúdo
        r = [rosto_principal(q["faces"]) for q in lidos]
        r = [(x[1] + 0.85 * x[3]) * h720 for x in r if x]
        if r and np.median(r) < emenda:
            limite = min(limite or 9e9, emenda + 0.3 * LARGURA / 3)   # some com ~1/3 de opacidade
    antes, obs = None, []
    for q in lidos:
        if limite is not None:                           # rosto e texto do outro reator não contam
            q = {**q, "faces": [x for x in q["faces"] if x[1] * h720 < limite - 40 and (x[1] + x[3] / 2) < 0.6],
                 "text": [x for x in q["text"] if x[1] * h720 < limite]}
        o = obstaculos(q, h720, antes)
        antes = o["bruto"] or antes
        obs.append((q["t"], o))
    cenas = []
    for a, b in zip(juntas, juntas[1:]):
        v = [o for t, o in obs if a <= t < b]
        if v:
            cenas.append((a, b, v))
    if not cenas:
        raise SystemExit("Nenhum quadro lido no intervalo do job.")
    res = resolver(cenas, h720, limite=limite)

    def no_corte(t):
        return max(0.0, t - ini - sum(min(t, b) - a for a, b in cortes if t > a))

    trechos = []
    for r in res:
        x = {"t": round(no_corte(r["t"]), 3), "y": r["y"], "fade_ini": r["fade_ini"]}
        u = trechos[-1] if trechos else None
        if u and abs(u["y"] - x["y"]) < 40 and u["fade_ini"] == x["fade_ini"]:
            continue                                     # mudança pequena não vale o salto
        if u and x["t"] - u["t"] < 0.05:
            u.update(y=x["y"], fade_ini=x["fade_ini"])
            continue
        trechos.append(x)
    trechos[0]["t"] = 0.0
    f0 = trechos[0]["fade_ini"]
    ruins = [{"t": round(no_corte(r["t"]), 1), "custo": r["custo"]} for r in res if r["custo"] > 1.5]
    return {"moldura": {"fade_ini": f0, "fade_fim": f0 + LARGURA, "topo_cabeca": f0 + LARGURA - FOLGA,
                        "y": trechos[0]["y"], "fade_largura": LARGURA, "trechos": trechos},
            "cenas": len(cenas), "outro_reator": limite, "olhar": ruins}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", type=Path)
    ap.add_argument("--gravar", action="store_true")
    a = ap.parse_args()
    job = json.loads(a.job.read_text())
    r = analisar(job["conteudo"], job["ini"], job["fim"], [tuple(c) for c in job.get("cortes", [])])
    print(json.dumps(r, ensure_ascii=False))
    if r["olhar"]:
        print(f"OLHAR: {len(r['olhar'])} cena(s) em que nada coube bem; conferir um quadro de cada.")
    if a.gravar:
        if "moldura" in job:
            job.setdefault("moldura_anterior", job["moldura"])
        job["moldura"] = r["moldura"]
        a.job.write_text(json.dumps(job, ensure_ascii=False))
