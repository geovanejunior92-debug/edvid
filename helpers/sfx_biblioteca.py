#!/usr/bin/env python3
"""Biblioteca de efeitos sonoros compartilhada (todas as skills de vídeo).

Os arquivos ficam FORA do repositório (são de terceiros ou extraídos de vídeos):
    ~/Videos/sfx-biblioteca/          (ou $SFX_BIBLIOTECA)
        itcfilms/...                   pacote "1000+ ITCFILMS SFX" (Google Drive)
        extraidos/<id>/*.wav           efeitos tirados dos reels de vitrine
        indice.json                    gerado por `index`

Uso:
    sfx_biblioteca.py index                      reconstrói indice.json
    sfx_biblioteca.py search whoosh [--tipo T] [--max-dur 2] [--n 20] [--incluir-banidos]
    sfx_biblioteca.py tipos                      contagem por tipo
    sfx_biblioteca.py copy <id-ou-caminho> <pasta-sfx-do-projeto> [--nome x.mp3]

Regras do usuário que o índice aplica sozinho: riser e whoosh-rev são BANIDOS
(não aparecem na busca, a menos que se peça --incluir-banidos e ele tenha pedido
o efeito pelo nome). Todo cue continua precisando de um par visual.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(os.environ.get("SFX_BIBLIOTECA", Path.home() / "Videos" / "sfx-biblioteca"))
INDEX = ROOT / "indice.json"
EXTS = {".wav", ".mp3", ".aif", ".aiff", ".flac", ".ogg", ".m4a"}

# palavra no nome do arquivo -> tipo (ordem importa: primeiro que casar)
TIPOS = [
    ("whoosh-rev", r"revers|rewind|reverse"),
    ("riser", r"riser|rise\b|rising|build ?up|uplift|tension"),
    ("whoosh", r"whoo?sh|swoosh|swish|swoop|woosh|pass ?by|fly ?by|air"),
    ("impacto", r"impact|boom|hit|punch|slam|thud|braam|bass ?drop|drop"),
    ("transicao", r"transi|swipe|slide|sweep|film ?burn"),
    ("glitch", r"glitch|digital|static|distort|data|error|zap"),
    ("shutter", r"shutter|camera|flash|photo"),
    ("click", r"click|clic|tap|button|mouse"),
    ("typing", r"typ|keyboard|key"),
    ("pop", r"pop|bubble|blip"),
    ("ui", r"\bui\b|interface|notif|alert|message|ding|bell|chime|sparkle|magic|shine|twinkle"),
    ("dinheiro", r"cash|money|coin|cha.?ching|register"),
    ("meme", r"meme|bruh|vine|faah|oof|huh|taco|dexter"),
    ("tique", r"tick|clock|tic"),
    ("ambiente", r"ambien|room|crowd|city|nature|wind|rain"),
    ("foley", r"foley|paper|page|pen|door|step|cloth|glass|water"),
    ("musical", r"stinger|music|piano|guitar|drum|string|sting"),
]
BANIDOS = {"riser", "whoosh-rev"}


def tipo_por_nome(nome: str) -> str:
    n = nome.lower().replace("_", " ").replace("-", " ")
    for tipo, pad in TIPOS:
        if re.search(pad, n):
            return tipo
    return "outro"


def duracao(p: Path) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, timeout=20,
        ).stdout.strip()
        return round(float(out), 3)
    except Exception:
        return None


def cmd_index(_a) -> None:
    extraidos: dict[str, dict] = {}
    for ij in ROOT.glob("extraidos/*/indice.json"):
        try:
            dados = json.loads(ij.read_text())
        except Exception:
            continue
        itens = dados if isinstance(dados, list) else dados.get("efeitos") or dados.get("itens") or []
        for it in itens:
            if isinstance(it, dict) and it.get("arquivo"):
                extraidos[str(ij.parent / Path(it["arquivo"]).name)] = it

    itens = []
    for p in sorted(ROOT.rglob("*")):
        if p.suffix.lower() not in EXTS or not p.is_file():
            continue
        if any(part.startswith(("_", ".")) for part in p.relative_to(ROOT).parts):
            continue  # _download (em andamento), ocultos
        rel = p.relative_to(ROOT).as_posix()
        meta = extraidos.get(str(p), {})
        tipo = (meta.get("tipo") or "").lower() or tipo_por_nome(p.stem + " " + p.parent.name)
        obs = str(meta.get("observacao", ""))
        banido = tipo in BANIDOS or "BANIDO" in obs
        itens.append({
            "id": hashlib.sha1(rel.encode()).hexdigest()[:8],
            "arquivo": rel,
            "nome": p.stem,
            "tipo": tipo,
            "fonte": rel.split("/")[0],
            "duracao_s": meta.get("duracao_s") or duracao(p),
            "confianca": meta.get("confianca"),
            "rotulo": meta.get("rotulo") or meta.get("rotulo_na_tela") or meta.get("nome_no_video"),
            "banido": banido,
        })
    INDEX.write_text(json.dumps({"raiz": str(ROOT), "total": len(itens), "itens": itens}, ensure_ascii=False, indent=1))
    print(f"{len(itens)} efeitos indexados em {INDEX}")
    cmd_tipos(None, itens)


def carregar() -> list[dict]:
    if not INDEX.exists():
        sys.exit(f"índice ausente: rode `sfx_biblioteca.py index` ({INDEX})")
    return json.loads(INDEX.read_text())["itens"]


def cmd_tipos(_a, itens=None) -> None:
    itens = itens or carregar()
    cont: dict[str, int] = {}
    for it in itens:
        cont[it["tipo"]] = cont.get(it["tipo"], 0) + 1
    for t, n in sorted(cont.items(), key=lambda x: -x[1]):
        print(f"  {t:12s} {n:5d}{'  (BANIDO)' if t in BANIDOS else ''}")


def cmd_search(a) -> None:
    termo = (a.termo or "").lower()
    res = []
    for it in carregar():
        if it["banido"] and not a.incluir_banidos:
            continue
        if a.tipo and it["tipo"] != a.tipo:
            continue
        if a.max_dur and (it["duracao_s"] or 99) > a.max_dur:
            continue
        alvo = f"{it['arquivo']} {it['tipo']} {it.get('rotulo') or ''}".lower()
        if termo and termo not in alvo:
            continue
        res.append(it)
    for it in res[: a.n]:
        d = it["duracao_s"]
        print(f"{it['id']}  {it['tipo']:10s} {d if d is not None else '?':>6}s  {it['arquivo']}")
    print(f"-- {len(res)} resultado(s)")


def cmd_copy(a) -> None:
    src = Path(a.alvo)
    if not src.exists():
        hit = [it for it in carregar() if it["id"] == a.alvo]
        if not hit:
            sys.exit(f"não achei {a.alvo}")
        if hit[0]["banido"]:
            print("ATENÇÃO: efeito BANIDO pelo usuário; só use se ele pediu por nome.", file=sys.stderr)
        src = ROOT / hit[0]["arquivo"]
    dest_dir = Path(a.destino)
    dest_dir.mkdir(parents=True, exist_ok=True)
    nome = a.nome or re.sub(r"[^a-z0-9._-]+", "-", src.stem.lower()).strip("-") + ".mp3"
    dest = dest_dir / nome
    if src.suffix.lower() == ".mp3" and dest.suffix == ".mp3":
        shutil.copy2(src, dest)
    else:
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ar", "48000", "-b:a", "320k", str(dest)], check=True)
    print(dest)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("index").set_defaults(f=cmd_index)
    sub.add_parser("tipos").set_defaults(f=cmd_tipos)
    s = sub.add_parser("search")
    s.add_argument("termo", nargs="?")
    s.add_argument("--tipo")
    s.add_argument("--max-dur", type=float)
    s.add_argument("--n", type=int, default=30)
    s.add_argument("--incluir-banidos", action="store_true")
    s.set_defaults(f=cmd_search)
    c = sub.add_parser("copy")
    c.add_argument("alvo")
    c.add_argument("destino")
    c.add_argument("--nome")
    c.set_defaults(f=cmd_copy)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
