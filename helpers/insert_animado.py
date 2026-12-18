"""Insert animado feito em código, pronto para entrar no edit-data como `kind: "video"`.

Fase 2 (2026-12-18). Junta num comando só as ferramentas de vídeo em código que
foram instaladas na máquina, para o edvid não precisar reaprender cada uma:

- **HyperFrames** (HTML + GSAP, também three.js, lottie-web, SVG das skills
  `anatomy`/`hairline`): `novo` cria a composição no tamanho do insert,
  `hyperframes` renderiza. O motor captura animação CSS, GSAP e
  requestAnimationFrame em tempo virtual, então o MP4 sai quadro a quadro, sem
  filmar a tela.
- **manim** (gráfico, conta, curva, esquema que se monta): `manim` renderiza uma
  cena no tamanho e fps do insert. Sem LaTeX na máquina: use `Text`, não `MathTex`.
- `conferir` mede o MP4 (tamanho, duração, fps) e monta uma folha de 4 quadros
  para OLHAR antes de pôr no edit-data. Sai com código ≠ 0 se o tamanho não bater.

Onde entra na ordem dos inserts: depois do acervo, da Shutterstock e do Pexels,
junto com a biblioteca do Opus 5.5 (`opus_prompts.py brief` dá o roteiro, este
helper dá o MP4) e antes de vídeo gerado por IA. Serve para o que câmera nenhuma
filma: mecanismo no corpo, número que cresce, comparação, linha do tempo, esquema.

Tamanho: o insert ocupa a faixa de cima da tela dividida. Padrões do edvid:
1080×608 (Formato Isa 1 / faixa padrão), 1080×860 (fonte em close). Use o fps da
fonte (60 no 4K60 do iPhone) para não haver tremido na conversão.

Uso:
    python helpers/insert_animado.py novo <edit>/inserts/mecanismo --w 1080 --h 608 --dur 5 --fps 60
    # edite <pasta>/index.html (GSAP), depois:
    python helpers/insert_animado.py hyperframes <edit>/inserts/mecanismo \
        --out <edit>/remotion/public/anim/mecanismo.mp4
    python helpers/insert_animado.py manim cena.py Grafico --w 1080 --h 608 --fps 60 \
        --out <edit>/remotion/public/anim/grafico.mp4
    python helpers/insert_animado.py conferir <mp4> --w 1080 --h 608
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MODELO = """<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<script src="https://cdn.jsdelivr.net/npm/gsap@3.15.1/dist/gsap.min.js"></script>
<style>
  html, body {{ margin: 0; background: #071d33; overflow: hidden; }}
  #root {{ position: relative; width: {w}px; height: {h}px; overflow: hidden;
          font-family: Montserrat, Helvetica, Arial, sans-serif; color: #fff; }}
  .titulo {{ position: absolute; left: 0; right: 0; top: 38%; text-align: center;
            font-size: {fonte}px; font-weight: 800; letter-spacing: -0.02em; }}
  .destaque {{ color: #d4b25f; }}
</style>
</head>
<body>
<!-- Composição HyperFrames. Regras do motor:
     - todo elemento temporizado tem class="clip", data-start e data-duration (segundos);
     - a duração do vídeo é o data-duration do #root;
     - uma timeline GSAP pausada, registrada em window.__timelines["main"] DEPOIS dos tweens.
     Pode usar SVG, canvas, three.js ou lottie-web aqui dentro: o motor captura tudo. -->
<div id="root" data-composition-id="main" data-width="{w}" data-height="{h}"
     data-start="0" data-duration="{dur}" data-fps="{fps}">
  <div id="t1" class="clip titulo" data-start="0" data-duration="{dur}">
    Texto do <span class="destaque">insert</span>
  </div>
</div>
<script>
  const tl = gsap.timeline({{ paused: true }});
  tl.from("#t1", {{ y: 40, opacity: 0, duration: 0.6, ease: "power3.out" }}, 0.2);
  tl.to("#t1", {{ scale: 1.04, duration: {resto}, ease: "none" }}, 0.8);
  window.__timelines = window.__timelines || {{}};
  window.__timelines["main"] = tl;
</script>
</body>
</html>
"""


def _run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, text=True, capture_output=True, **kw)


def sonda(mp4: Path) -> dict:
    r = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
              "stream=width,height,r_frame_rate:format=duration", "-of", "json", str(mp4)])
    if r.returncode:
        sys.exit(f"ffprobe falhou em {mp4}: {r.stderr.strip()[:300]}")
    d = json.loads(r.stdout)
    s = d["streams"][0]
    num, den = (int(x) for x in s["r_frame_rate"].split("/"))
    return {"w": s["width"], "h": s["height"], "fps": round(num / den, 3),
            "dur": round(float(d["format"]["duration"]), 3)}


def folha(mp4: Path, dur: float) -> Path:
    saida = mp4.with_name(mp4.stem + "_folha.png")
    tempos = [dur * f for f in (0.05, 0.35, 0.65, 0.95)]
    tmp = Path(tempfile.mkdtemp(prefix="insert_folha_"))
    try:
        for i, t in enumerate(tempos):
            _run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(mp4),
                  "-frames:v", "1", "-vf", "scale=480:-2", str(tmp / f"q{i}.png")], check=True)
        _run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp / "q%d.png"),
              "-vf", "tile=4x1:padding=6:color=white", "-frames:v", "1", str(saida)], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return saida


def conferir(mp4: Path, w: int | None, h: int | None) -> int:
    info = sonda(mp4)
    f = folha(mp4, info["dur"])
    print(f"{mp4}: {info['w']}x{info['h']} · {info['fps']} fps · {info['dur']} s")
    print(f"folha de quadros: {f}  (olhe antes de pôr no edit-data)")
    if (w and info["w"] != w) or (h and info["h"] != h):
        print(f"ERRO: esperado {w}x{h}", file=sys.stderr)
        return 1
    return 0


def cmd_novo(a) -> int:
    pasta = Path(a.pasta)
    idx = pasta / "index.html"
    if idx.exists() and not a.force:
        sys.exit(f"{idx} já existe (use --force para recriar)")
    pasta.mkdir(parents=True, exist_ok=True)
    idx.write_text(MODELO.format(w=a.w, h=a.h, dur=a.dur, fps=a.fps,
                                 fonte=round(a.h * 0.13), resto=max(0.1, a.dur - 0.8)))
    print(f"composição criada: {idx}\nedite o HTML e rode: insert_animado.py hyperframes {pasta} --out <mp4>")
    return 0


def cmd_hyperframes(a) -> int:
    if not shutil.which("hyperframes"):
        sys.exit("hyperframes não está instalado (npm i -g hyperframes)")
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["hyperframes", "render", str(Path(a.pasta).resolve()), "-o", str(out),
           "-q", a.qualidade, "--quiet"]
    if a.fps:
        cmd += ["-f", str(a.fps)]
    r = _run(cmd)
    if r.returncode or not out.exists():
        print((r.stdout + r.stderr)[-1500:], file=sys.stderr)
        return 1
    return conferir(out, a.w, a.h)


def cmd_manim(a) -> int:
    if not shutil.which("manim"):
        sys.exit("manim não está instalado (uv tool install manim)")
    out = Path(a.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    media = Path(tempfile.mkdtemp(prefix="insert_manim_"))
    try:
        r = _run(["manim", "render", "-r", f"{a.w},{a.h}", "--fps", str(a.fps),
                  "--disable_caching", "--media_dir", str(media), "-o", out.stem,
                  str(Path(a.arquivo).resolve()), a.cena])
        feitos = sorted(media.rglob(f"{out.stem}.mp4"))
        if r.returncode or not feitos:
            print((r.stdout + r.stderr)[-1500:], file=sys.stderr)
            return 1
        shutil.move(str(feitos[0]), out)
    finally:
        shutil.rmtree(media, ignore_errors=True)
    return conferir(out, a.w, a.h)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Insert animado em código (HyperFrames / manim) para o edvid")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("novo", help="cria uma composição HyperFrames no tamanho do insert")
    n.add_argument("pasta")
    n.add_argument("--w", type=int, default=1080)
    n.add_argument("--h", type=int, default=608)
    n.add_argument("--dur", type=float, default=5.0)
    n.add_argument("--fps", type=int, default=30)
    n.add_argument("--force", action="store_true")

    hf = sub.add_parser("hyperframes", help="renderiza uma composição HyperFrames em MP4")
    hf.add_argument("pasta")
    hf.add_argument("--out", required=True)
    hf.add_argument("--fps", type=int, default=None, help="padrão: o data-fps da composição")
    hf.add_argument("--qualidade", default="delivery", choices=["draft", "looks", "delivery"])
    hf.add_argument("--w", type=int, default=None, help="tamanho esperado, para conferir")
    hf.add_argument("--h", type=int, default=None)

    m = sub.add_parser("manim", help="renderiza uma cena do manim em MP4")
    m.add_argument("arquivo")
    m.add_argument("cena")
    m.add_argument("--out", required=True)
    m.add_argument("--w", type=int, default=1080)
    m.add_argument("--h", type=int, default=608)
    m.add_argument("--fps", type=int, default=30)

    c = sub.add_parser("conferir", help="mede o MP4 e monta a folha de quadros")
    c.add_argument("mp4")
    c.add_argument("--w", type=int, default=None)
    c.add_argument("--h", type=int, default=None)

    a = ap.parse_args(argv)
    if a.cmd == "novo":
        return cmd_novo(a)
    if a.cmd == "hyperframes":
        return cmd_hyperframes(a)
    if a.cmd == "manim":
        return cmd_manim(a)
    return conferir(Path(a.mp4), a.w, a.h)


if __name__ == "__main__":
    sys.exit(main())
