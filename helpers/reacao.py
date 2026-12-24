"""Formato 3: vídeo de reação em tela dividida. Ver references/formato-3-reacao.md.

Recebe um job JSON com o conteúdo (muitas vezes já dentro de outra montagem) e monta:
entrada -> conteúdo em cima com a pessoa ouvindo embaixo -> saída em tela cheia.

A capa original é extraída da abertura pelo que fica parado entre os quadros e volta
na mesma posição do quadro. A legenda gravada no original cairia na dissolução, por
isso o conteúdo é recortado acima dela e ganha legenda nova, acima da dissolução.
"""
from __future__ import annotations

import argparse
import atexit
import json
import os
import re
import shutil
import sys
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 2160, 3840
FPS = 30
FADE_INI, FADE_FIM = 1600, 2560   # dissolução larga aprovada por ele em 08/12 e de novo em 24/12/2026
TOPO_CABECA = 2300
EU_FOLGA = FADE_FIM - TOPO_CABECA    # quanto a cabeça dele entra na transparência, nos trechos
LARGURA_MIN = 900                    # menos que isso a divisão vira linha reta
XFADE = 0.2
VELOCIDADE = 1.07
RAIZ = Path(__file__).resolve().parent.parent
FONTE = RAIZ / "assets/fonts/Poppins-ExtraBold.ttf"
WHOOSH = RAIZ / "assets/shortform/public/sfx/whoosh.mp3"
WHOOSH_FX = RAIZ / "assets/shortform/public/sfx/whoosh-bright.mp3"  # efeitos de transição (job["efeitos"])
EFX_INTERVALO = 5.0               # mínimo entre dois efeitos de transição
LEG_Y, LEG_H = 1180, 560          # faixa da legenda nova, acima da dissolução
FONTE_ID = RAIZ / "assets/fonts/Poppins-Light.ttf"
FONTE_CARTAO = RAIZ / "assets/fonts/Montserrat-ExtraBold.ttf"
ID_NOME, ID_REG = "", ""  # sem nome nem CRM no vídeo (regra de 13/12/2026); job["id_nome"]/["id_reg"] só a pedido
ID_Y = 3190                       # acima da área que o Instagram cobre com a legenda do post


def tamanho(p: str) -> tuple[int, int]:
    w, h = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                           "-of", "csv=p=0:s=x", p], capture_output=True, text=True, check=True).stdout.strip().split("x")[:2]
    return int(w), int(h)


def duracao(p: str) -> float:
    return float(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]))


def lufs(p: str, ini: float, dur: float) -> float:
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-ss", str(ini), "-t", str(dur), "-i", p,
                        "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
    l = [x for x in r.splitlines() if x.strip().startswith("I:")]
    return float(l[-1].split()[1]) if l else -18.0


def quadros(p: str, ini: float, fim: float, fps: int, w: int, h: int, fmt: str = "gray") -> np.ndarray:
    c = 1 if fmt == "gray" else 3
    raw = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-ss", str(ini), "-to", str(fim), "-i", p,
                          "-vf", f"fps={fps},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", fmt, "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.uint8)
    return a.reshape(-1, h, w) if c == 1 else a.reshape(-1, h, w, 3)


def segmentos_ouvindo(arq: str, ini: float, fim: float, precisa: float):
    if fim - ini >= precisa:
        return [(ini, ini + precisa)], None
    g = quadros(arq, ini, fim, 10, 64, 114).astype(np.float32)
    n, melhores = len(g), []
    for j in range(max(0, n - 80), n):
        for i in range(0, min(n, 140)):
            if j - i >= 120:
                melhores.append((float(np.abs(g[i] - g[j]).mean()), i / 10, j / 10))
    dif, a, b = min(melhores)
    a, b = ini + a, ini + b
    segs, total = [(ini, b)], b - ini
    while total < precisa - 0.01:  # sem a folga, o arredondamento pode prender este laço
        ate = min(b, a + max(precisa - total + XFADE, 1.0))
        segs.append((a, ate))
        total += (ate - a) - XFADE
    return segs, round(dif, 2)


def trechos_mantidos(ini: float, fim: float, cortes) -> list[tuple[float, float]]:
    fica, pos = [], ini
    for a, b in sorted(tuple(c) for c in cortes):
        if a >= b:
            raise SystemExit(f"Corte inválido: {a}-{b}")
        if a > pos:
            fica.append((pos, min(a, fim)))
        pos = max(pos, b)
    if pos < fim:
        fica.append((pos, fim))
    fica = [(a, b) for a, b in fica if b - a > 0.05]
    if not fica:
        raise SystemExit("Os cortes removeram o conteúdo inteiro.")
    return fica


def conteudo_limpo(arq: str, fica, destino: str) -> None:
    f, rot = [], ""
    for i, (a, b) in enumerate(fica):
        f.append(f"[0:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS[v{i}]")
        f.append(f"[0:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.02,"
                 f"afade=t=out:st={max(0.0, b - a - 0.02):.3f}:d=0.02[a{i}]")
        rot += f"[v{i}][a{i}]"
    f.append(f"{rot}concat=n={len(fica)}:v=1:a=1[v][a]")
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", arq, "-filter_complex", ";".join(f),
                    "-map", "[v]", "-map", "[a]", "-c:v", "hevc_videotoolbox", "-q:v", "82",
                    "-c:a", "aac", "-b:a", "256k", destino], check=True)


def fim_do_cartao(q: np.ndarray, fps: int = 30) -> float:
    """Segundos, a partir do primeiro quadro, em que o balão verde-menta do vídeo ORIGINAL ainda está na tela.

    q: quadros RGB pequenos do começo do conteúdo. Só conta o balão que já está no quadro 0 e some em
    até 1 s; verde que fica (roupa, cenário) não é cartão."""
    f = q.astype(int)
    r, g, b = f[..., 0], f[..., 1], f[..., 2]
    n = ((abs(r - 75) < 45) & (g > 185) & (abs(b - 150) < 45) & (g - r > 90) & (g - b > 35)).reshape(len(f), -1).sum(1)
    if not len(n) or n[0] < 150:
        return 0.0
    for i in range(1, min(len(n), fps + 1)):
        if n[i] < n[0] * 0.5:
            return (i + 1) / fps      # um quadro de folga
    return 0.0


def congelar_inicio(limpo: str, seg: float, destino: str) -> None:
    """Troca a imagem dos primeiros `seg` s pelo quadro que vem logo depois; o som não muda."""
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", limpo, "-vf",
                    f"trim=start={seg:.3f},setpts=PTS-STARTPTS,tpad=start_mode=clone:start_duration={seg:.3f}",
                    "-c:v", "prores_ks", "-profile:v", "3", "-c:a", "copy", destino], check=True)


def estender(y_max: float, fim: int, largura: int, altura: int) -> str:
    """Conteúdo mais curto que o painel: repete a última linha até o fim da dissolução.

    Sem isso a dissolução era espremida (ou, com `trechos`, terminava em preto). A parte repetida
    só aparece já quase transparente. Devolve o filtro, com vírgula no fim, ou vazio.
    """
    falta = int(np.ceil((y_max + fim / 3) * largura / 720 - altura / 1))
    if falta <= 0:
        return ""
    falta += falta % 2 + (altura % 2)
    return f"pad=iw:ih+{falta}:0:0,fillborders=left=0:right=0:top=0:bottom={falta}:mode=smear,"


def descer(d: int) -> str:
    """Desce a pessoa `d` pixels. O vão de cima repete a primeira linha do take, em vez de preto:
    com a cabeça muito no alto, o preto aparecia como linha reta por trás da dissolução."""
    d = max(0, int(d)) // 2 * 2
    if not d:
        return "null"
    return f"crop={W}:{H - d}:0:0,pad={W}:{H}:0:{d}:black,fillborders=left=0:right=0:top={d}:bottom=0:mode=smear"


def limitar_abertura(mold: dict) -> dict:
    """Na abertura, a dissolução não pode descer pelo rosto de baixo.

    Jobs do lote18 traziam fade_fim 2910 com a cabeça em 2300: o corte na linha 2132 escondia o erro.
    Com a dissolução inteira, o conteúdo cobriria a testa e os olhos.
    """
    m = dict(mold)
    teto = m.get("topo_cabeca", TOPO_CABECA) + 260
    if m.get("fade_fim", FADE_FIM) > teto:
        m["fade_fim"] = max(teto, m.get("fade_ini", FADE_INI) + 300)
    return m


def alargar(mold: dict) -> dict:
    """Trava da divisão: transição estreita vira a larga, na abertura e nos trechos.

    Em 24/12/2026, 178 vídeos dos lotes 19 e 20 saíram com 384 linhas em vez de 960 porque os
    geradores de job fixavam 1748/2132 ou esqueciam `fade_largura`. O centro da linha é mantido,
    nunca acima de 1600. Só `"estreita": true` no job desliga.
    """
    m = dict(mold)
    if m.get("estreita"):
        return m
    padrao = FADE_FIM - FADE_INI
    larg = m.get("fade_fim", FADE_FIM) - m.get("fade_ini", FADE_INI)
    if larg < LARGURA_MIN or m.get("topo_cabeca", TOPO_CABECA) + 260 - m.get("fade_ini", FADE_INI) < LARGURA_MIN:
        m.update(fade_ini=FADE_INI, fade_fim=FADE_FIM, topo_cabeca=TOPO_CABECA)
    if m.get("trechos"):
        antes = m.get("fade_largura", 384)
        if antes < LARGURA_MIN:
            d = (padrao - antes) // 2
            m["trechos"] = [dict(x, fade_ini=max(FADE_INI, x["fade_ini"] - d - 62)) for x in m["trechos"]]
            m["fade_largura"], m["eu_folga"] = padrao, EU_FOLGA
    return m


def altura_painel(fade_fim: int, y: float, largura: int, altura: int) -> int:
    """Altura (em 4K) da faixa do conteúdo: precisa ir até o fim da dissolução.

    Era fixa em 2132. Com `fade_fim` maior, a faixa acabava com a transparência pela metade e
    sobrava uma linha reta (a "costura dura" do lote17, 2026-12-19). O limite é o que a fonte tem.
    """
    cabe = int((altura / largura * 720 - y) * 3) // 2 * 2
    return max(FADE_FIM, min(int(fade_fim) // 2 * 2, cabe, H))


def mascara(destino: str, ini: int = FADE_INI, fim: int = FADE_FIM, alt: int = FADE_FIM) -> None:
    fim = min(fim, alt)   # a dissolução sempre termina dentro da faixa, nunca é cortada
    y = np.arange(alt, dtype=np.float32)
    t = np.clip((y - ini) / (fim - ini), 0, 1)
    a = 1 - t * t * (3 - 2 * t)
    Image.fromarray(np.tile((a * 255).astype(np.uint8)[:, None], (1, W))).convert("L").save(destino)


def mascara_borrao(destino: str, a: int, b: int, em_cima: bool) -> None:
    """Máscara vertical do borrão: cheia acima de `a` (ou abaixo de `b`), com rampa entre os dois."""
    y = np.arange(H, dtype=np.float32)
    t = np.clip((y - a) / max(1, b - a), 0, 1)
    t = t * t * (3 - 2 * t)
    m = 1 - t if em_cima else t
    Image.fromarray(np.tile((m * 255).astype(np.uint8)[:, None], (1, 16))).convert("L").save(destino)


def borrar(ent: str, sai: str, masc: str, alt: int, y0: int, y1: int, sv: float = 9) -> list:
    """Desfoca só a faixa y0–y1, com a máscara. Dois usos na divisão (2026-12-24): a quina do teto do
    take, que desenhava uma linha reta no meio da transparência, e a legenda antiga que sobrava como
    fantasma. Trabalhar só na faixa evita passar o quadro 4K inteiro pelo filtro."""
    n = f"bo{sai}"
    y0 = max(0, y0) // 20 * 20
    h = min(alt, y1) // 20 * 20 - y0
    return [f"[{ent}]split=2[{n}a][{n}b]",
            f"[{n}b]crop={W}:{h}:0:{y0},scale={W // 10}:{h // 10}:flags=area,gblur=sigma=5:sigmaV={sv},scale={W}:{h}:flags=bicubic,format=yuva420p[{n}c]",
            f"movie='{masc}':loop=0,setpts=N/({FPS}*TB),fps={FPS},format=gray,crop=16:{h}:0:{y0},scale={W}:{h}:flags=neighbor[{n}m]",
            f"[{n}c][{n}m]alphamerge=shortest=1[{n}d]",
            f"[{n}a][{n}d]overlay=0:{y0}:shortest=1,format=yuv420p[{sai}]"]


def mascara_area(fr: np.ndarray, area: dict):
    """Isola texto parado na área indicada, em pixels de 720x1280.

    {"box": [y0, y1, x0, x1], "amarelo": false}: blocos brancos e ícone verde.
    {"rect": [y0, y1, x0, x1]}: copia a área inteira, para cartão de fundo sólido.
    """
    med = np.median(fr, axis=0).astype(np.uint8)
    m = np.zeros(med.shape[:2], np.uint8)
    if "rect" in area:
        y0, y1, x0, x1 = area["rect"]
        m[y0:y1, x0:x1] = 1
        return med, m
    y0, y1, x0, x1 = area["box"]
    std = fr.astype(np.float32).std(axis=0).max(axis=2)
    cinza = cv2.cvtColor(med, cv2.COLOR_RGB2GRAY)
    h, sat, val = [c for c in np.moveaxis(cv2.cvtColor(med, cv2.COLOR_RGB2HSV), 2, 0)]
    janela = np.zeros(m.shape, bool)
    janela[y0:y1, x0:x1] = True
    br = ((std < 10) & (cinza > 205) & janela).astype(np.uint8)
    br = cv2.morphologyEx(br, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    br = cv2.morphologyEx(br, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (41, 15)))
    n, lab, st, _ = cv2.connectedComponentsWithStats(br, connectivity=8)
    if n > 1:
        maior = st[1:, cv2.CC_STAT_AREA].max()
        for i in range(1, n):
            if st[i, cv2.CC_STAT_AREA] >= maior * area.get("minimo", 0.15):
                m[lab == i] = 1
    cor = (h >= 55) & (h <= 90) & (sat > 110) & (val > 130)
    if area.get("amarelo"):
        cor |= (h >= 18) & (h <= 34) & (sat > 170) & (val > 200)
    if area.get("vermelho"):
        cor |= ((h < 8) | (h > 172)) & (sat > 150) & (val > 150)
    cor = ((std < 8) & cor & janela).astype(np.uint8)
    cor = cv2.morphologyEx(cor, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab, st, _ = cv2.connectedComponentsWithStats(cor, connectivity=8)
    for i in range(1, n):
        if st[i, cv2.CC_STAT_AREA] >= 250:
            m[lab == i] = 1
    if area.get("fechar"):  # letras escuras sobre faixa colorida: tapa os furos das letras
        k = int(area["fechar"]) if area["fechar"] is not True else 15
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (k, k))) & janela.astype(np.uint8)
    return med, m


def salvar_camada(med: np.ndarray, m: np.ndarray, destino: str) -> None:
    a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 0.7)
    Image.fromarray(np.dstack([med, (a * 255).astype(np.uint8)]), "RGBA").resize((W, H), Image.LANCZOS).save(destino)


def extrair_capa(arq: str, intro_fim: float, destino: str, capa: dict):
    """Salva a capa e devolve a base dela em 4K."""
    fr = quadros(arq, 0.35, capa.get("ate", max(0.6, intro_fim - 0.05)), 15, 720, 1280, "rgb24")
    med, m = mascara_area(fr, capa)
    salvar_camada(med, m, destino)
    base = int(np.where(m.any(axis=1))[0].max() * 3)
    return base


def cartao_aspas(texto: str, destino: str, base: int = 2050) -> int:
    """Cartão de aspas no padrão aprovado (10/11/2026): balão verde-menta com aspas brancas,
    texto em caixa alta com aspas retas, cada linha em faixa branca. A última faixa termina em `base` (4K).
    Usado quando a capa do conteúdo não pode ser extraída limpa (outro reator mexendo por trás)."""
    f = ImageFont.truetype(str(FONTE_CARTAO), 132)
    fa = ImageFont.truetype(str(FONTE_CARTAO), 300)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    linhas, atual = [], ""
    for p in texto.upper().split():
        t = f"{atual} {p}".strip()
        if d.textlength(t, font=f) > 1700 and atual:
            linhas.append(atual)
            atual = p
        else:
            atual = t
    linhas.append(atual)
    linhas[0] = '"' + linhas[0]
    linhas[-1] += '"'
    lh, pad, x0, selo, vao = 196, 44, 124, 224, 124
    y = base - lh * len(linhas) + 16 - selo - vao
    d.rounded_rectangle((x0 + 24, y, x0 + 24 + selo, y + selo), 40, fill=(100, 203, 165))
    d.text((x0 + 24 + selo / 2, y + selo / 2 + 68), "\u201c", font=fa, fill="white", anchor="mm")
    y += selo + vao
    for l in linhas:
        w = d.textlength(l, font=f)
        d.rectangle((x0, y, x0 + w + 2 * pad, y + lh - 16), fill="white")
        d.text((x0 + pad, y + (lh - 16) / 2 + 4), l, font=f, fill=(17, 17, 17), anchor="lm")
        y += lh
    im.save(destino)
    return base


def segundo_cartao(arq: str, ini: float, area: dict, destino: str) -> float:
    """Cartão que o conteúdo mostra logo depois da abertura. Devolve quanto tempo ele fica."""
    primeiro = quadros(arq, ini, ini + 1.5, 10, 720, 1280, "rgb24")
    med, m = mascara_area(primeiro, area)
    salvar_camada(med, m, destino)
    cinza = cv2.cvtColor(med, cv2.COLOR_RGB2GRAY)
    sel = m.astype(bool) & ((cinza > 190) | (cinza < 50))
    dep = quadros(arq, ini, ini + 20, 10, 720, 1280, "rgb24")
    dif = np.abs(dep.astype(np.float32)[:, sel] - med[sel].astype(np.float32)).mean(axis=(1, 2))
    fora = dif > 35
    for i in range(len(fora) - 2):
        if fora[i:i + 3].all():
            return i / 10
    return len(fora) / 10


def grupos_de_legenda(palavras, troca, max_pal=5, max_car=30):
    """[(ini, fim, texto)], quebrando em pausa, pontuação ou tamanho."""
    corr = []
    i = 0
    tok = [(a, b, w.strip()) for a, b, w in palavras]
    while i < len(tok):
        ach = False
        for de, para in troca:
            d = de.split()
            if [t[2].strip(",.?!").lower() for t in tok[i:i + len(d)]] == [x.lower() for x in d]:
                fim_pont = re.search(r"[,.?!]+$", tok[i + len(d) - 1][2])
                corr.append((tok[i][0], tok[i + len(d) - 1][1], para + (fim_pont.group() if fim_pont else "")))
                i += len(d)
                ach = True
                break
        if not ach:
            corr.append(tok[i])
            i += 1
    corr = [c for c in corr if re.sub(r"[,.?!]", "", c[2]).strip()]
    out, atual = [], []
    for a, b, w in corr:
        if atual and (a - atual[-1][1] > 0.45 or len(atual) >= max_pal
                      or len(" ".join(x[2] for x in atual)) + len(w) > max_car):
            out.append(atual)
            atual = []
        atual.append((a, b, w))
        if re.search(r"[.?!]$", w):
            out.append(atual)
            atual = []
    if atual:
        out.append(atual)
    return [(g[0][0], g[-1][1], " ".join(x[2] for x in g).strip()) for g in out]


def legenda_png(texto: str, destino: str) -> None:
    fonte = ImageFont.truetype(str(FONTE), 100)
    im = Image.new("RGBA", (W, LEG_H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    linhas, atual = [], ""
    for p in texto.split():
        t = f"{atual} {p}".strip()
        if d.textlength(t, font=fonte) > 1800 and atual:
            linhas.append(atual)
            atual = p
        else:
            atual = t
    linhas.append(atual)
    y = LEG_H - 40 - 128 * len(linhas)
    for l in linhas:
        d.text((W / 2, y + 62), l, font=fonte, fill="white", anchor="mm", stroke_width=9, stroke_fill=(0, 0, 0))
        y += 128
    im.save(destino)


def camada_legenda(grupos, total: float, tmp: str) -> str:
    vazio = f"{tmp}/vazio.png"
    Image.new("RGBA", (W, LEG_H), (0, 0, 0, 0)).save(vazio)
    linhas, pos = [], 0.0
    for i, (a, b, t) in enumerate(grupos):
        a, b = max(a, pos), min(b + 0.08, total)
        if b <= a:
            continue
        if a > pos:
            linhas += [f"file '{vazio}'", f"duration {a - pos:.3f}"]
        png = f"{tmp}/l{i:04d}.png"
        legenda_png(t, png)
        linhas += [f"file '{png}'", f"duration {b - a:.3f}"]
        pos = b
    if pos < total:
        linhas += [f"file '{vazio}'", f"duration {total - pos:.3f}"]
    linhas.append(f"file '{vazio}'")
    lista = f"{tmp}/legendas.txt"
    Path(lista).write_text("\n".join(linhas))
    return lista


def identificacao(destino: str, nome: str = ID_NOME, reg: str = ID_REG) -> None:
    """Nome e registro, discretos, só nos trechos em que o médico fala.
    job["id_nome"] / job["id_reg"] trocam a pessoa (ex.: vídeo da Isabelly); registro vazio sai só o nome."""
    linhas = [(y, t, tam) for y, t, tam in ((70, nome, 66), (156, reg, 50)) if t]
    # sombra suave por baixo (2026-11-22): sem ela, o texto branco some em camisa clara ou teclado
    sombra = Image.new("RGBA", (W, 240), (0, 0, 0, 0))
    ds = ImageDraw.Draw(sombra)
    for y, txt, tam in linhas:
        ds.text((W / 2, y + 3), txt, font=ImageFont.truetype(str(FONTE_ID), tam), fill=(0, 0, 0, 255),
                anchor="mm", stroke_width=6, stroke_fill=(0, 0, 0, 255))
    sombra = sombra.filter(ImageFilter.GaussianBlur(10))
    sombra.putalpha(sombra.getchannel("A").point(lambda v: int(v * 0.6)))
    im = sombra
    d = ImageDraw.Draw(im)
    for y, txt, tam in linhas:
        f = ImageFont.truetype(str(FONTE_ID), tam)
        d.text((W / 2, y), txt, font=f, fill=(255, 255, 255, 235), anchor="mm",
               stroke_width=3, stroke_fill=(0, 0, 0, 110))
    im.save(destino)


def expr_degrau(trechos, chave, T):
    """Valor que muda de uma vez em cada corte de cena; t começa no fim da abertura."""
    pts = [(max(0.0, x["t"] - T), x[chave]) for x in trechos]
    e = str(pts[0][1])
    for (_, v0), (t1, v1) in zip(pts, pts[1:]):
        if v1 != v0:
            e += f"+({v1 - v0})*gte(t,{t1:.3f})"
    return e


def expr_rampa(trechos, chave, T, mais=0, dur=0.45):
    """Valor que desliza depois de cada corte, para a imagem de baixo não saltar."""
    pts = [(max(0.0, x["t"] - T), x[chave]) for x in trechos]
    e = str(pts[0][1] + mais)
    for (_, v0), (t1, v1) in zip(pts, pts[1:]):
        if v1 != v0:
            e += f"+({v1 - v0})*clip((t-{t1:.3f})/{dur},0,1)"
    return e


def mascara_alta(destino: str, largura: int) -> None:
    """Faixa estreita: branco em cima, dissolução e preto. Recortada e ampliada a cada quadro."""
    t = np.clip(np.arange(H, dtype=np.float32) / largura, 0, 1)
    a = 1 - t * t * (3 - 2 * t)
    col = np.concatenate([np.full(H, 255, np.uint8), (a * 255).astype(np.uint8)])
    Image.fromarray(np.tile(col[:, None], (1, 16))).convert("L").save(destino)


# Chamada de abertura do criador do conteúdo (2026-12-03): a entrada do Dr. Geovane já diz
# "olha esse vídeo que viralizou"; se o conteúdo começa com a chamada do outro ("você viu esse
# vídeo que viralizou?", "presta atenção nesse vídeo", "assiste aí"), a voz dele repete a mesma
# frase logo depois. O "ini" do job tem que começar depois dela. job["abertura_ok"] = true libera.
CHAMADA = re.compile(
    r"(viu esse v[íi]deo|olha esse v[íi]deo|v[íi]deo (aqui )?que viraliz|presta aten[çc][ãa]o nesse v[íi]deo"
    r"|v[íi]deo mais comentado|assiste a[íi]\b|me segue|segue (aqui|a gente|o perfil)|meu nome [ée])")


def checar_abertura(job: dict) -> None:
    if job.get("abertura_ok"):
        return
    ini = job["ini"]
    ws = [w for x, y, w in job.get("palavras", []) if y > ini + 0.02 and x < ini + 6]
    txt = " ".join(ws).lower()
    m = CHAMADA.search(txt)
    if m:
        raise SystemExit(f"Abertura do conteúdo começa com a chamada do criador ({m.group(0)!r}) logo depois de "
                         f"ini={ini}: \"{txt[:90]}\". Mova o ini para depois dela, ou use \"abertura_ok\": true.")


def conferir_arquivos(clipes: list[dict]) -> None:
    """Para antes do render se um take da biblioteca mudou de lugar (a pasta mora no HD externo)."""
    faltam = sorted({c[k] for c in clipes for k in ("arquivo", "ouvindo_arquivo")
                     if c.get(k) and not os.path.exists(os.path.expanduser(c[k]))})
    if faltam:
        raise SystemExit("Take não encontrado:\n  " + "\n  ".join(faltam) +
                         "\nConecte o HD externo ou corrija o caminho em biblioteca.json "
                         "(procurar pelo nome com mdfind -name).")


def conferir_pagina(job: dict, clipes: list[dict]) -> None:
    """Takes exclusivos por Página (regra dele, 23/12/2026): o da principal nunca entra na Jr, e vice-versa.

    Take com `pagina` só renderiza em job com a mesma `pagina`; job com `pagina` não aceita take
    antigo, sem dono, porque esses já rodaram nas duas Páginas."""
    quer = job.get("pagina")
    for c in clipes:
        if c.get("pagina") != quer:
            raise SystemExit(f"Take de outra Página: job \"pagina\": {quer!r}, take de {c.get('pagina')!r} "
                             f"({os.path.basename(c['arquivo'])}). Principal e Jr não dividem takes.")


def montar(job: dict, biblioteca: str, saida: str) -> dict:
    lib = json.load(open(os.path.expanduser(biblioteca)))["clipes"]
    ent, sai = lib[f"entrada {job['entrada']}"], lib[f"saida {job['saida']}"]
    conferir_pagina(job, [ent, sai])
    conferir_arquivos([ent, sai])
    if ent["roupa"] != sai["roupa"]:
        raise SystemExit(f"Roupas diferentes: entrada {job['entrada']} e saída {job['saida']}.")
    tmp = tempfile.mkdtemp(prefix="reacao-")
    # A pasta chega a 1,8 GB por vídeo; sem isto um lote enche o disco (38 GB em 24/12).
    # EDVID_KEEP_TMP=1 mantém a pasta para depuração.
    if not os.environ.get("EDVID_KEEP_TMP"):
        atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    arq, ini, fim = job["conteudo"], job["ini"], job["fim"]
    fica = trechos_mantidos(ini, fim, job.get("cortes", []))
    limpo = f"{tmp}/conteudo.mov"
    conteudo_limpo(arq, fica, limpo)
    # cartão de aspas do vídeo original que ainda aparece no 1º instante: imagem parada até ele sumir
    c0 = fim_do_cartao(quadros(limpo, 0, 1.5, 30, 180, 320, "rgb24"))
    if c0:
        congelar_inicio(limpo, c0, f"{tmp}/conteudo_c.mov")
        limpo = f"{tmp}/conteudo_c.mov"
        print(f"cartão do original coberto nos primeiros {c0:.2f}s", file=sys.stderr)
    L = duracao(limpo)

    checar_abertura(job)
    if not job.get("capa_texto") and not job.get("capa_original"):
        # Regra dele (13/12/2026): todo vídeo do Formato 3 leva o texto de capa no cartão de aspas
        # (balão verde-menta). `"capa_original": true` volta à capa extraída, só a pedido.
        sys.exit("ERRO: job sem capa_texto. Todo vídeo do Formato 3 leva o cartão de aspas verde "
                 "(regra de 13/12/2026); use \"capa_original\": true só se ele pedir a capa do criador.")
    pal, base = [], 0.0
    for a, b in fica:
        pal += [(x - a + base, y - a + base, w) for x, y, w in job["palavras"] if a - 0.05 <= x and x < b]
        base += b - a
    grupos = [] if job.get("sem_legenda") else grupos_de_legenda(pal, job.get("troca", []))
    grupos_todos = grupos

    t0 = max(0.0, ent["fala"][0] - 0.12)
    d_a = min(ent["fala"][1] + 0.25 - t0, ent["duracao"] - t0 - 0.02)
    # corte (pedido de 2026-11-09): fala e escuta em takes separados. A abertura mostra uma
    # imagem parada do conteúdo em cima, e um clarão rápido marca o corte para o take ouvindo.
    # Padrão desde 2026-11-09 (aprovado por ele). Entrada de take único também entra no corte:
    # a escuta começa depois de um salto no mesmo arquivo. job["corte"] = false volta ao formato antigo.
    corte = job.get("corte", True)
    arq_ouv = ent.get("ouvindo_arquivo", ent["arquivo"])
    if corte:
        if ent.get("ouvindo_arquivo"):
            o_ini, o_fim = ent["ouvindo"]
        else:
            o_ini, o_fim = t0 + d_a + 1.5, ent["duracao"] - 0.5
        segs, dif = segmentos_ouvindo(arq_ouv, o_ini, o_fim, L)
    else:
        segs, dif = segmentos_ouvindo(ent["arquivo"], t0 + d_a, ent["duracao"] - 0.5, L)
    s0 = max(0.0, sai["fala"][0] - 0.12)
    d_c = sai["usar_ate"] - s0
    x = d_a + L

    alvo = min(-10.0, max(-14.0, lufs(limpo, 0, L)))
    g_c = alvo - lufs(limpo, 0, L)
    g_e = alvo - lufs(ent["arquivo"], t0, d_a)
    g_s = alvo - lufs(sai["arquivo"], s0, sai["fala"][1] + 0.1 - s0)

    masc, capa = f"{tmp}/mascara.png", f"{tmp}/capa.png"
    # moldura: conteúdo em que a pessoa anda pela largura toda não pode levar zoom.
    # Mostra a largura inteira e termina a dissolução antes de vazar o outro reator.
    if job.get("moldura") in (None, "auto"):   # sem moldura calibrada, calcula por cena (rosto e legenda)
        import enquadrar
        auto = enquadrar.analisar(arq, ini, fim, [tuple(c) for c in job.get("cortes", [])])
        job["moldura"] = auto["moldura"]
        for o in auto["olhar"][:8]:
            print(f"OLHAR enquadramento em {o['t']}s do conteúdo: nada coube bem", file=sys.stderr)
    mold = limitar_abertura(alargar(job["moldura"]))
    lw, lh = tamanho(limpo)
    y_max = max([mold.get("y", 0)] + [x["y"] for x in mold.get("trechos") or []])
    fim_max = max([mold.get("fade_fim", FADE_FIM)] + [x["fade_ini"] + mold.get("fade_largura", FADE_FIM - FADE_INI)
                                                      for x in mold.get("trechos") or []])
    ext = estender(y_max, fim_max, lw, lh)
    falta = int(re.search(r"ih\+(\d+)", ext).group(1)) if ext else 0
    alt = altura_painel(mold.get("fade_fim", FADE_FIM), mold.get("y", 0), lw, lh + falta)
    mascara(masc, mold.get("fade_ini", FADE_INI), mold.get("fade_fim", FADE_FIM), alt)
    leg_y = mold.get("leg_y", LEG_Y)
    if job.get("capa_texto"):  # cartão desenhado no padrão aprovado, no lugar do extraído
        base_capa = cartao_aspas(job["capa_texto"], capa, job.get("capa_base", 2050))
    else:
        base_capa = extrair_capa(arq, job["intro_fim"], capa, job["capa"])
    # cartão gravado no começo do conteúdo: escala 1 e nada de legenda nova enquanto ele estiver lá
    cartao2 = None
    T = job.get("cartao_ate", 0.0)
    if job.get("cartao2"):
        cartao2 = f"{tmp}/cartao2.png"
        T = segundo_cartao(arq, ini, job["cartao2"], cartao2) + 0.03
    T = min(max(2 / FPS, T), L - 1)
    capa_ate = d_a + T if job.get("capa_continua") else d_a
    faixa = None
    if job.get("faixa"):
        amostra = quadros(arq, ini, fim, 1, 720, 1280, "rgb24")
        fm, fk = mascara_area(amostra, job["faixa"])
        faixa = f"{tmp}/faixa.png"
        salvar_camada(fm, fk, faixa)
    grupos = [(max(a - T, 0.0), b - T, t) for a, b, t in grupos_todos if b - T > 0.2]
    lista = camada_legenda(grupos, L - T, tmp)
    ident = f"{tmp}/id.png"
    identificacao(ident, job.get("id_nome", ID_NOME), job.get("id_reg", ID_REG))

    if corte:
        inp = ["-ss", f"{t0:.3f}", "-t", f"{d_a:.3f}", "-i", ent["arquivo"]]
        for de, ate in segs:
            inp += ["-ss", f"{de:.3f}", "-t", f"{ate - de:.3f}", "-i", arq_ouv]
        n = len(segs) + 1
    else:
        inp = ["-ss", f"{t0:.3f}", "-t", f"{segs[0][1] - t0:.3f}", "-i", ent["arquivo"]]
        for de, ate in segs[1:]:
            inp += ["-ss", f"{de:.3f}", "-t", f"{ate - de:.3f}", "-i", ent["arquivo"]]
        n = len(segs)
    i_c, i_p, i_s, i_m, i_k, i_w, i_l, i_id = n, n + 1, n + 2, n + 3, n + 4, n + 5, n + 6, n + 7
    D = d_a + T
    inp += ["-i", limpo, "-t", f"{max(job['intro_fim'], job.get('imagem_t', 0) + 0.1):.3f}", "-i", arq,
            "-ss", f"{s0:.3f}", "-t", f"{d_c:.3f}", "-i", sai["arquivo"],
            "-loop", "1", "-framerate", str(FPS), "-i", masc,
            "-loop", "1", "-framerate", str(FPS), "-i", capa,
            "-i", str(WHOOSH), "-f", "concat", "-safe", "0", "-i", lista,
            "-loop", "1", "-framerate", str(FPS), "-i", ident]
    if faixa:
        inp += ["-loop", "1", "-framerate", str(FPS), "-i", faixa]
    if cartao2:
        inp += ["-loop", "1", "-framerate", str(FPS), "-i", cartao2]
    # trechos: enquadramento por cena, em segundos do conteúdo já cortado.
    # Cada um tem y (linha do original no topo do painel) e fade_ini (início da dissolução em 4K).
    trechos = mold.get("trechos")
    if trechos:
        trechos = sorted(trechos, key=lambda x: x["t"])
        fw = mold.get("fade_largura", FADE_FIM - FADE_INI)
        i_alta = i_id + 1 + (1 if faixa else 0) + (1 if cartao2 else 0)
        alta = f"{tmp}/mascara_alta.png"
        mascara_alta(alta, fw)
        inp += ["-loop", "1", "-framerate", str(FPS), "-i", alta]

    # inserts (2026-11-19): b-roll externo em tela cheia por cima do conteúdo, com a fala dele seguindo.
    # Cada um: {"arquivo", "de", "ate"} em segundos do conteúdo já cortado, e "src" (início no clipe).
    ins = [x for x in job.get("inserts", []) if x["ate"] > T + 0.05]
    i_ins0 = len([a for a in inp if a == "-i"])
    for xi in ins:
        inp += ["-ss", f"{xi.get('src', 0):.3f}", "-t", f"{xi['ate'] - xi['de'] + 0.2:.3f}", "-i", xi["arquivo"]]

    # efeitos (pedido de 2026-12-03): clarão curto + whoosh suave em cada emenda de corte do
    # conteúdo e em cada volta do laço da escuta (o clarão esconde o salto). Mínimo de 5 s entre eles.
    efx = []
    if job.get("efeitos"):
        cand, c = [], 0.0
        for a, b in fica[:-1]:
            c += b - a
            if c > T + 0.3:
                cand.append(d_a + c)
        if corte:
            o = segs[0][1] - segs[0][0]
            for sg in segs[1:]:
                cand.append(d_a + o - XFADE / 2)
                o += (sg[1] - sg[0]) - XFADE
        for t in sorted(cand):
            if t < d_a + 2 or t > x - 2 or (efx and t - efx[-1] < EFX_INTERVALO):
                continue
            efx.append(t)
    i_wb = None
    if efx:
        i_wb = len([a for a in inp if a == "-i"])
        inp += ["-i", str(WHOOSH_FX)]

    f = []
    for i in range(n):
        f.append(f"[{i}:v]fps={FPS},setsar=1,format=yuv420p[b{i}]")
    k0 = 1 if corte else 0
    ult, ofs = f"b{k0}", segs[0][1] - (segs[0][0] if corte else t0)
    for i in range(k0 + 1, n):
        sg = segs[i - k0]
        f.append(f"[{ult}][b{i}]xfade=transition=fade:duration={XFADE}:offset={ofs - XFADE:.3f}[j{i}]")
        ult, ofs = f"j{i}", ofs - XFADE + (sg[1] - sg[0])
    if corte:
        f.append(f"[b0][{ult}]concat=n=2:v=1:a=0[jc]")
        ult = "jc"
    cab_ouv = ent.get("topo_cabelo_ouvindo", ent["topo_cabelo"])
    d_int = mold.get("topo_cabeca", TOPO_CABECA) - cab_ouv
    # na abertura, a pessoa desce o que for preciso para a capa não cobrir os olhos
    d_ab = max(mold.get("topo_cabeca", TOPO_CABECA) - ent["topo_cabelo"], base_capa - 260 - ent["topo_cabelo"])
    f.append(f"[{ult}]split=2[ba][bm]")
    f.append(f"[ba]trim=0:{D:.3f},setpts=PTS-STARTPTS,{descer(d_ab)}[f1x]")
    mb1, mb2, mbc = f"{tmp}/borrao1.png", f"{tmp}/borrao2.png", f"{tmp}/borrao_c.png"
    cab1 = ent["topo_cabelo"] + max(0, d_ab)
    mascara_borrao(mb1, cab1 - 230, cab1 - 60, True)
    mascara_borrao(mbc, mold.get("borrao_ini", 1990), mold.get("borrao_ini", 1990) + 110, False)
    f += borrar("f1x", "f1", mb1, H, mold.get("fade_ini", FADE_INI) - 100, cab1)
    if trechos:
        cab = cab_ouv
        vao = max(0, fw - mold.get("eu_folga", EU_FOLGA) - cab + 8) // 2 * 2   # take que começaria abaixo da dissolução
        cima = f",pad={W}:ih+{vao}:0:{vao}:black,fillborders=left=0:right=0:top={vao}:bottom=0:mode=smear" if vao else ""
        y_eu = expr_rampa(trechos, "fade_ini", T, fw - mold.get("eu_folga", EU_FOLGA) - cab - vao)  # folga maior: a cabeça entra mais na transparência
        f.append(f"[bm]trim={D:.3f}:{d_a + L:.3f},setpts=PTS-STARTPTS{cima}[bmt]")
        f.append(f"color=black:s={W}x{H}:r={FPS}:d={L - T + 1:.3f},format=yuv420p[bgm]")
        f.append(f"[bgm][bmt]overlay=0:'{y_eu}':shortest=1,format=yuv420p[f2x]")
        cab2 = trechos[0]["fade_ini"] + fw - mold.get("eu_folga", EU_FOLGA)
    else:
        f.append(f"[bm]trim={D:.3f}:{d_a + L:.3f},setpts=PTS-STARTPTS,{descer(d_int)}[f2x]")
        cab2 = cab_ouv + max(0, d_int)
    mascara_borrao(mb2, cab2 - 230, cab2 - 60, True)
    f += borrar("f2x", "f2", mb2, H, min([x["fade_ini"] for x in trechos or []] or [mold.get("fade_ini", FADE_INI)]) - 100, cab2)
    # abertura em escala 1: a capa original continua alinhada com a imagem de baixo dela
    if corte:  # imagem parada: um quadro da capa do conteúdo
        ti = job.get("imagem_t", job["intro_fim"] / 2)
        f.append(f"[{i_p}:v]trim=start={ti:.3f}:duration={2 / FPS:.4f},setpts=PTS-STARTPTS,{ext}crop=iw:iw*{alt}/{W}:0:{mold.get('y', 0)}*iw/720,scale={W}:{alt}:flags=lanczos,setsar=1,"
                 f"fps={FPS},tpad=stop_mode=clone:stop_duration={d_a:.3f},trim=duration={d_a:.3f},setpts=PTS-STARTPTS,format=yuv420p[t1i]")
    else:
        f.append(f"[{i_p}:v]{ext}crop=iw:iw*{alt}/{W}:0:{mold.get('y', 0)}*iw/720,scale={W}:{alt}:flags=lanczos,setsar=1,"
                 f"setpts=PTS*{d_a / job['intro_fim']:.5f},fps={FPS},trim=duration={d_a:.3f},setpts=PTS-STARTPTS,format=yuv420p[t1i]")
    # tela_cheia (pedido de 2026-11-19): trechos em segundos do conteúdo já cortado em que a pessoa
    # do conteúdo não aparece (b-roll). Neles o conteúdo ocupa a tela inteira até a pessoa voltar.
    cheia = [(float(a), float(b)) for a, b in job.get("tela_cheia", []) if b > T + 0.05]
    f.append(f"[{i_c}:v]split={3 if cheia else 2}[cc1][cc2]" + ("[cc3]" if cheia else ""))
    f.append(f"[cc1]trim=0:{T:.3f},setpts=PTS-STARTPTS,{ext}crop=iw:iw*{alt}/{W}:0:{mold.get('y', 0)}*iw/720,scale={W}:{alt}:flags=lanczos,setsar=1,fps={FPS},format=yuv420p[t1c]")
    f.append("[t1i][t1c]concat=n=2:v=1:a=0,format=yuv420p[t1b]")
    f += borrar("t1b", "t1b2", mbc, alt, mold.get("borrao_ini", 1990) - 20, FADE_FIM + 20)
    f.append("[t1b2]format=yuva420p[t1a]")
    f.append(f"[{i_m}:v]format=gray,split=2[mm1][mm2]")
    f.append(f"[mm1]trim=duration={D:.3f},setpts=PTS-STARTPTS[m1]")
    f.append("[t1a][m1]alphamerge[t1]")
    f.append(f"[f1][t1]overlay=0:0:shortest=1[c1]")
    f.append(f"[{i_k}:v]format=rgba,trim=duration={capa_ate:.3f},setpts=PTS-STARTPTS[kk]")
    f.append(f"[{i_id}:v]format=rgba,split=2[id1a][id2a]")
    f.append(f"[id1a]trim=duration={d_a:.3f},setpts=PTS-STARTPTS,fade=t=in:d=0.15:alpha=1,fade=t=out:st={d_a - 0.15:.3f}:d=0.15:alpha=1[id1]")
    f.append(f"[c1][kk]overlay=0:0:eof_action=pass[c1k0]")
    if cartao2:
        i_c2 = i_id + (2 if faixa else 1)
        f.append(f"[{i_c2}:v]format=rgba,trim=duration={max(0.1, T - 0.3):.3f},setpts=PTS-STARTPTS+{d_a:.3f}/TB[c2k]")
        f.append("[c1k0][c2k]overlay=0:0:eof_action=pass[c1k]")
    else:
        f.append("[c1k0]null[c1k]")
    f.append(f"[c1k][id1]overlay=0:{ID_Y}:eof_action=pass,format=yuv420p[p1]")
    # meio: recorte acima da legenda antiga e do que vaza do outro reator
    # sem zoom (pedido de 2026-11-09): largura inteira, só desce o recorte com moldura.y
    recorte = f"{ext}crop=iw:iw*{alt}/{W}:0:{mold.get('y', 0)}*iw/720"
    if trechos:
        y_cont = "3*(" + expr_degrau(trechos, "y", T) + ")"
        fi = expr_rampa(trechos, "fade_ini", T)
        f.append(f"[cc2]trim={T:.3f}:{L:.3f},setpts=PTS-STARTPTS,{ext}scale={W}:-2:flags=lanczos,setsar=1,fps={FPS},"
                 f"pad={W}:{2 * H}:0:0:black,crop={W}:{H}:0:'{y_cont}',format=yuv420p[t2b]")
        f += borrar("t2b", "t2b2", mbc, H, mold.get("borrao_ini", 1990) - 20, 3000)
        f.append(f"[mm2]nullsink")
        f.append(f"[{i_alta}:v]format=gray,trim=duration={L - T:.3f},setpts=PTS-STARTPTS,"
                 f"crop=16:{H}:0:'{H}-({fi})',scale={W}:{H}:flags=neighbor,format=gray[m2]")
    else:
        f.append(f"[cc2]trim={T:.3f}:{L:.3f},setpts=PTS-STARTPTS,{recorte},"
                 f"scale={W}:{alt}:flags=lanczos,setsar=1,fps={FPS},format=yuv420p[t2b]")
        f += borrar("t2b", "t2b2", mbc, alt, mold.get("borrao_ini", 1990) - 20, FADE_FIM + 20)
        f.append(f"[mm2]trim=duration={L - T:.3f},setpts=PTS-STARTPTS[m2]")
    f.append("[t2b2]format=yuva420p[t2a]")
    f.append("[t2a][m2]alphamerge[t2]")
    f.append("[f2][t2]overlay=0:0:shortest=1[c2s]")
    ult2 = "c2s"
    for k, xi in enumerate(ins):
        a0 = max(0.0, xi["de"] - T)
        f.append(f"[{i_ins0 + k}:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}:(iw-ow)*{xi.get('x', 0.5)}:(ih-oh)/2,setsar=1,fps={FPS},"
                 f"format=yuv420p,setpts=PTS-STARTPTS+{a0:.3f}/TB[in{k}]")
        f.append(f"[{ult2}][in{k}]overlay=0:0:eof_action=pass:enable='between(t,{a0:.3f},{xi['ate'] - T:.3f})'[c2i{k}]")
        ult2 = f"c2i{k}"
    f.append(f"[{ult2}]null[c2]")
    f.append(f"[{i_l}:v]fps={FPS},format=rgba,trim=duration={L - T:.3f},setpts=PTS-STARTPTS[ll]")
    if trechos:
        leg_y = "'" + expr_rampa(trechos, "fade_ini", T, mold.get("leg_mais", -300)) + "'"
    if faixa:
        f.append(f"[c2][ll]overlay=0:{leg_y}:shortest=1[c2l]")
        f.append(f"[{i_id + 1}:v]format=rgba,trim=duration={L - T:.3f},setpts=PTS-STARTPTS[fx]")
        f.append("[c2l][fx]overlay=0:0:shortest=1,format=yuv420p[p2]")
    else:
        f.append(f"[c2][ll]overlay=0:{leg_y}:shortest=1,format=yuv420p[p2]")
    if cheia:
        en = "+".join(f"between(t,{max(0.0, a - T):.3f},{b - T:.3f})" for a, b in cheia)
        f.append(f"[cc3]trim={T:.3f}:{L:.3f},setpts=PTS-STARTPTS,scale={W}:{H}:flags=lanczos,setsar=1,fps={FPS},format=yuv420p[tc]")
        f.append(f"[p2][tc]overlay=0:0:shortest=1:enable='{en}',format=yuv420p[p2c]")
    f.append(f"[id2a]trim=duration={d_c:.3f},setpts=PTS-STARTPTS,fade=t=in:st=0.1:d=0.15:alpha=1,fade=t=out:st={d_c - 0.15:.3f}:d=0.15:alpha=1[id2]")
    f.append(f"[{i_s}:v]fps={FPS},setsar=1,trim=duration={d_c:.3f},setpts=PTS-STARTPTS[sv0]")
    f.append(f"[sv0][id2]overlay=0:{ID_Y}:shortest=1,format=yuv420p[sv]")
    f.append(f"[p1][{'p2c' if cheia else 'p2'}][sv]concat=n=3:v=1:a=0[todo]")
    sobe, desce = 2 / FPS, 3 / FPS
    f.append(f"color=white:s={W}x{H}:r={FPS}:d={sobe + desce:.4f},format=yuva420p,"
             f"fade=t=in:st=0:d={sobe:.4f}:alpha=1,fade=t=out:st={sobe:.4f}:d={desce:.4f}:alpha=1,"
             f"colorchannelmixer=aa=0.62,setpts=PTS+{x - sobe:.4f}/TB[fl]")
    base_v = "todo"
    if corte:  # clarão rápido no corte da abertura para o take ouvindo
        f.append(f"color=white:s={W}x{H}:r={FPS}:d={sobe + desce:.4f},format=yuva420p,"
                 f"fade=t=in:st=0:d={sobe:.4f}:alpha=1,fade=t=out:st={sobe:.4f}:d={desce:.4f}:alpha=1,"
                 f"colorchannelmixer=aa=0.62,setpts=PTS+{d_a - sobe:.4f}/TB[fl0]")
        f.append("[todo][fl0]overlay=0:0:eof_action=pass[todo2]")
        base_v = "todo2"
    for k, t in enumerate(efx):
        f.append(f"color=white:s={W}x{H}:r={FPS}:d={sobe + desce:.4f},format=yuva420p,"
                 f"fade=t=in:st=0:d={sobe:.4f}:alpha=1,fade=t=out:st={sobe:.4f}:d={desce:.4f}:alpha=1,"
                 f"colorchannelmixer=aa=0.5,setpts=PTS+{t - sobe:.4f}/TB[fx{k}]")
        f.append(f"[{base_v}][fx{k}]overlay=0:0:eof_action=pass[tfx{k}]")
        base_v = f"tfx{k}"
    f.append(f"[{base_v}][fl]overlay=0:0:eof_action=pass,format=yuv420p,setpts=PTS/{VELOCIDADE}[v]")
    st = "aresample=48000,aformat=channel_layouts=stereo"
    f.append(f"[0:a]atrim=duration={d_a:.3f},asetpts=PTS-STARTPTS,volume={g_e:.2f}dB,afade=t=out:st={d_a - 0.05:.3f}:d=0.05,{st}[a1]")
    f.append(f"[{i_c}:a]volume={g_c:.2f}dB,afade=t=in:d=0.03,afade=t=out:st={L - 0.05:.3f}:d=0.05,{st}[a2]")
    f.append(f"[{i_s}:a]volume={g_s:.2f}dB,afade=t=out:st={d_c - 0.12:.3f}:d=0.12,{st}[a3]")
    f.append("[a1][a2][a3]concat=n=3:v=0:a=1[voz]")
    sons = ["voz", "wh"]
    if corte:
        f.append(f"[{i_w}:a]asplit=2[w1][w2]")
        f.append(f"[w1]volume=0.5,adelay={int((x - 1 / FPS) * 1000)}:all=1,{st}[wh]")
        f.append(f"[w2]volume=0.35,adelay={int((d_a - 1 / FPS) * 1000)}:all=1,{st}[wh0]")
        sons.append("wh0")
    else:
        f.append(f"[{i_w}:a]volume=0.5,adelay={int((x - 1 / FPS) * 1000)}:all=1,{st}[wh]")
    if efx:
        f.append(f"[{i_wb}:a]asplit={len(efx)}" + "".join(f"[wb{k}]" for k in range(len(efx))))
        for k, t in enumerate(efx):
            f.append(f"[wb{k}]volume=0.3,adelay={int(max(0.0, t - 0.1) * 1000)}:all=1,{st}[wbx{k}]")
            sons.append(f"wbx{k}")
    f.append("".join(f"[{s_}]" for s_ in sons) + f"amix=inputs={len(sons)}:duration=first:normalize=0,"
             f"alimiter=limit=0.89:level=false,atempo={VELOCIDADE}[a]")

    Path(saida).parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", *inp, "-filter_complex", ";".join(f),
                    "-map", "[v]", "-map", "[a]", "-c:v", "hevc_videotoolbox", "-q:v", "68", "-tag:v", "hvc1",
                    "-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart", saida], check=True)
    confere = None
    if job.get("conferir", True):
        try:
            import split_check
            # tela cheia e inserts não têm divisão: a conferência vale para o resto
            confere = split_check.conferir(saida, d_a / VELOCIDADE, x / VELOCIDADE, mold, VELOCIDADE,
                                           passo=max(1.0, L / 40),
                                           pular=cheia + [(i["de"], i["ate"]) for i in ins])
        except Exception as e:   # noqa: BLE001 — sem o leitor do macOS, o vídeo continua valendo
            confere = {"erros": [], "avisos": [f"conferência não rodou: {e}"], "quadros": 0}
        for k, v in (("ERRO", confere["erros"]), ("AVISO", confere["avisos"])):
            for m in v:
                print(f"{k} tela dividida: {m}", file=sys.stderr)
    return {"saida": saida, "conferencia": confere, "conteudo_s": round(L, 2), "total_s": round(duracao(saida), 2), "laco": segs, "dif_emenda": dif,
            "fim_abertura": round(d_a / VELOCIDADE, 2), "clarao": round(x / VELOCIDADE, 2), "base_capa": base_capa, "capa_ate": round(D / VELOCIDADE, 2),
            "legendas": len(grupos), "efeitos": [round(t / VELOCIDADE, 2) for t in efx], "ganhos_db": [round(g_e, 1), round(g_c, 1), round(g_s, 1)]}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--biblioteca", default="~/Videos/reacoes/biblioteca.json")
    a = ap.parse_args()
    print(json.dumps(montar(json.load(open(a.job)), a.biblioteca, a.out), ensure_ascii=False, indent=1))
