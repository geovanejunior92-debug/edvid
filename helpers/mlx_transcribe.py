"""Transcricao RAPIDA na GPU do Mac (mlx-whisper large-v3-turbo), para LER a fala.

Medido em 2026-12-09 num talking head de 1min40 em portugues (M2 Pro):
  mlx_transcribe.py ........ 27 s, texto limpo
  parakeet.py .............. 52 s, palavras coladas ("porum", "eutegaranto")
  faster-whisper turbo CPU . 140 s
  transcribe.py (WhisperX) . mais de 12 min sem terminar

Use para: analisar video de referencia, transcrever para roteiro/teleprompter,
ler os takes e escolher trecho, conferir o que foi dito. Mesmo schema do
transcribe.py, entao pack_transcripts.py e o resto leem sem saber qual motor rodou.

NAO use para borda de corte nem legenda karaoke: o tempo das palavras vem da
atencao do decodificador, sem alinhamento forcado, e sai marcado /UNALIGNED
(mesma convencao do transcribe.py e do parakeet.py). Para isso rode o
transcribe.py; ele ignora este cache (a chave _cache e diferente) e refaz.

As opcoes --condition-on-previous-text False e --hallucination-silence-threshold 2
sao obrigatorias: sem elas o modelo inventa "E ai" repetido no silencio final.

Instalacao (uma vez): uv tool install mlx-whisper. O modelo (~1,6 GB) baixa no
primeiro uso para o cache do huggingface.

Uso:
  uv run helpers/mlx_transcribe.py <video> --edit-dir <edit> [--language pt] [--print]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MODELO = "mlx-community/whisper-large-v3-turbo"


def achar_cli() -> str:
    cli = shutil.which("mlx_whisper") or str(Path.home() / ".local/bin/mlx_whisper")
    if not Path(cli).exists():
        sys.exit("mlx_whisper nao instalado: rode `uv tool install mlx-whisper`")
    return cli


def palavras(segmentos: list[dict]) -> list[dict]:
    out: list[dict] = []
    prev_end = None
    for seg in segmentos:
        for w in seg.get("words") or []:
            texto = (w.get("word") or "").strip()
            if not texto:
                continue
            s, e = float(w["start"]), float(w["end"])
            if prev_end is not None and s > prev_end + 1e-3:
                out.append({"text": " ", "start": prev_end, "end": s,
                            "type": "spacing", "speaker_id": "speaker_0"})
            out.append({"text": texto, "start": s, "end": e,
                        "type": "word", "speaker_id": "speaker_0"})
            prev_end = e
    return out


def transcrever(video: Path, language: str | None) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        cmd = [achar_cli(), str(video), "--model", MODELO, "-f", "json", "-o", tmp,
               "--verbose", "False", "--word-timestamps", "True",
               "--condition-on-previous-text", "False",
               "--hallucination-silence-threshold", "2"]
        if language:
            cmd += ["--language", language]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
        bruto = json.loads((Path(tmp) / f"{video.stem}.json").read_text())
    segs = bruto.get("segments") or []
    lang = bruto.get("language") or language or ""
    return {
        "language_code": lang,
        "language": lang,
        "text": " ".join(s.get("text", "").strip() for s in segs).strip(),
        "words": palavras(segs),
        "duration": float(segs[-1]["end"]) if segs else 0.0,
        "_transcription_backend": f"mlx-whisper/{MODELO}/UNALIGNED",
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("video", type=Path)
    ap.add_argument("--edit-dir", type=Path, default=None,
                    help="padrao: <pasta do video>/edit")
    ap.add_argument("--language", default=None, help="ex.: pt (recomendado)")
    ap.add_argument("--force", action="store_true", help="re-transcreve mesmo com cache")
    ap.add_argument("--print", dest="imprimir", action="store_true",
                    help="imprime o texto corrido no fim")
    a = ap.parse_args()

    video = a.video.resolve()
    if not video.is_file():
        print(f"nao achei {video}", file=sys.stderr)
        return 1
    edit = (a.edit_dir or video.parent / "edit").resolve()
    destino = edit / "transcripts" / f"{video.stem}.json"

    if destino.is_file() and not a.force:
        dados = json.loads(destino.read_text())
        print(f"cache: {destino}  ({dados.get('_transcription_backend', '?')})")
    else:
        destino.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        dados = transcrever(video, a.language)
        dados["_elapsed_s"] = round(time.time() - t0, 1)
        destino.write_text(json.dumps(dados, ensure_ascii=False), encoding="utf-8")
        n = sum(1 for w in dados["words"] if w["type"] == "word")
        print(f"{destino}  |  {n} palavras  |  {dados['duration']:.0f} s de audio "
              f"em {dados['_elapsed_s']} s")
    if a.imprimir:
        print(dados.get("text", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
