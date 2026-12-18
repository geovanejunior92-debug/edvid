"""Busca imagem ou som com licença livre no Openverse e baixa para o projeto.

Fase 2 (2026-12-18). O Openverse (WordPress) indexa mais de 800 milhões de
imagens e sons com licença Creative Commons ou domínio público. A API é pública:
não precisa de chave nem de conta.

Quando usar: depois do acervo, da Shutterstock, do Pexels e do Wikimedia, para
a imagem que nenhum deles tem (foto científica, ilustração antiga, peça de museu,
gravura anatômica) ou para um efeito sonoro que falte na `sfx-biblioteca`.
Por padrão filtra licenças que permitem uso comercial (`--licenca comercial`):
o perfil dele é profissional e monetizado. CC BY pede crédito: o helper grava
`creditos_openverse.txt` na pasta de saída com título, autor, licença e link de
cada arquivo baixado. Cole o crédito na legenda do post quando a licença pedir.

Uso:
    python helpers/openverse_search.py "anatomical engraving liver" \
        --out-dir <edit>/remotion/public/openverse --count 3
    python helpers/openverse_search.py "heartbeat" --tipo audio \
        --out-dir <edit>/remotion/public/sfx --count 2
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.openverse.org/v1"
UA = {"User-Agent": "edvid-openverse/1.0"}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


def buscar(q: str, tipo: str, count: int, licenca: str, orientacao: str | None) -> list[dict]:
    params = {"q": q, "page_size": max(1, min(count * 2, 40))}
    if licenca != "todas":
        params["license_type"] = "commercial" if licenca == "comercial" else "modification"
    if tipo == "image" and orientacao:
        params["aspect_ratio"] = {"retrato": "tall", "paisagem": "wide", "quadrado": "square"}[orientacao]
    url = f"{API}/{'images' if tipo == 'image' else 'audio'}/?{urllib.parse.urlencode(params)}"
    return json.loads(_get(url)).get("results", [])


def slug(s: str) -> str:
    return "".join(c if c.isalnum() else "-" for c in s.lower()).strip("-")[:40] or "item"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Baixa imagem/som com licença livre do Openverse")
    ap.add_argument("busca")
    ap.add_argument("--out-dir", type=Path, required=True)
    ap.add_argument("--count", type=int, default=3)
    ap.add_argument("--tipo", choices=["image", "audio"], default="image")
    ap.add_argument("--licenca", choices=["comercial", "modificavel", "todas"], default="comercial")
    ap.add_argument("--orientacao", choices=["retrato", "paisagem", "quadrado"], default=None)
    a = ap.parse_args(argv)

    itens = buscar(a.busca, a.tipo, a.count, a.licenca, a.orientacao)
    if not itens:
        print("nada encontrado", file=sys.stderr)
        return 1
    a.out_dir.mkdir(parents=True, exist_ok=True)
    creditos = a.out_dir / "creditos_openverse.txt"
    baixados = 0
    for it in itens:
        if baixados >= a.count:
            break
        url = it.get("url")
        if not url:
            continue
        ext = (it.get("filetype") or Path(urllib.parse.urlparse(url).path).suffix.lstrip(".") or
               ("jpg" if a.tipo == "image" else "mp3")).lower()
        destino = a.out_dir / f"ov-{slug(a.busca)}-{baixados + 1}.{ext}"
        try:
            destino.write_bytes(_get(url))
        except Exception as ex:  # noqa: BLE001 — link quebrado na origem: pula para o próximo
            print(f"pulado ({ex.__class__.__name__}): {url}", file=sys.stderr)
            continue
        baixados += 1
        lic = f"{it.get('license', '').upper()} {it.get('license_version', '')}".strip()
        linha = (f"{destino.name} | \"{it.get('title') or 'sem título'}\" | "
                 f"{it.get('creator') or 'autor desconhecido'} | {lic} | {it.get('foreign_landing_url') or url}")
        with creditos.open("a") as f:
            f.write(linha + "\n")
        print(f"{destino}\n  crédito: {linha}")
    print(f"{baixados} arquivo(s); créditos em {creditos}")
    return 0 if baixados else 1


if __name__ == "__main__":
    sys.exit(main())
