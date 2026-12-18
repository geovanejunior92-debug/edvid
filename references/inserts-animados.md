# Inserts animados em código e mídia livre

Criado em 2026-12-18, quando a máquina ganhou HyperFrames, manim, Blender, three.js,
lottie-web e as skills de ilustração `anatomy` e `hairline`. Este arquivo diz como
cada uma entra no edvid. Nada aqui muda o vídeo gravado por ele: é só a faixa de cima
(ou um insert em tela cheia) quando nenhum clipe real serve.

## Quando usar

Ordem dos inserts, que continua valendo: acervo (`~/Videos/stock-medico`) →
Shutterstock e Pexels (os dois, escolhendo o que combina melhor com a fala) →
**insert animado em código** → vídeo gerado por IA. O animado serve para o que
câmera nenhuma filma: mecanismo dentro do corpo, número que cresce, comparação,
linha do tempo, passo a passo, esquema que se monta. Pessoa real fazendo algo real
continua vindo de stock.

## Qual ferramenta

| Precisa de | Use | Como |
|---|---|---|
| Texto animado, número, lista, comparação, cartão | HyperFrames (HTML + GSAP) | `insert_animado.py novo` e `hyperframes` |
| Curva, gráfico com eixo, conta, geometria | manim | `insert_animado.py manim cena.py Cena` |
| Órgão ou máquina em 3D girando | three.js dentro da composição HyperFrames; Blender quando precisar de render realista (skills `threejs`, `blender`, `raea`) | o MP4 entra pelo `conferir` |
| Ilustração isométrica que explica um sistema | skill `anatomy` (SVG com movimento suave) | cole o SVG/JS na composição HyperFrames e anime com GSAP |
| Ícone ou figura de linha | skill `hairline-create` | idem; a figura responde ao mouse, então anime o gesto pela timeline |
| Animação pronta do After Effects (.json) | lottie-web dentro da composição, ou `@remotion/lottie` direto na Fase 2 | — |
| Roteiro e estilo do insert | `opus_prompts.py brief` (703 referências) | o brief vira o HTML |
| Imagem antiga, gravura, foto científica, som que falta | Openverse | `openverse_search.py` |

## Passo a passo (HyperFrames)

1. `insert_animado.py novo <edit>/inserts/<nome> --w 1080 --h 608 --dur <s> --fps <fps da fonte>`
   (1080×860 quando a fonte é close; confira o `bandH` do vídeo).
2. Edite `index.html`. Regras do motor: todo elemento temporizado tem `class="clip"`,
   `data-start` e `data-duration`; a duração total é o `data-duration` do `#root`; uma
   timeline GSAP pausada registrada em `window.__timelines["main"]` depois dos tweens.
   Paleta da marca (a mesma do encerramento e de `references/imagem.md`): azul escuro `#071d33`, branco e dourado `#d4b25f`; fonte igual à da legenda.
3. `insert_animado.py hyperframes <pasta> --out <edit>/remotion/public/anim/<nome>.mp4 --w 1080 --h 608`
4. **Abra a folha `<nome>_folha.png`** (4 quadros) antes de pôr no edit-data. Texto cortado,
   elemento fora da faixa ou quadro vazio no meio voltam para o passo 2.
5. No edit-data: `{"src": "anim/<nome>.mp4", "kind": "video", "start": …, "end": …}`.
   Depois segue a ordem de sempre: `check_edit_data.py`, `check_inserts.py`, `phase2_still.py`.

## manim

- Sem LaTeX na máquina: use `Text(...)`, nunca `MathTex`/`Tex`.
- Termine a cena com `self.wait(...)`: o que for adicionado sem animação no fim só aparece
  se houver tempo de tela depois.
- Fundo preto por padrão; para a marca, `self.camera.background_color = "#071d33"`.

## Openverse

- Padrão `--licenca comercial`: só licenças que permitem uso comercial.
- CC BY pede crédito. O helper grava `creditos_openverse.txt`; o crédito vai na legenda do post.
- Não substitui o acervo nem a Shutterstock: é para o que eles não têm.

## Revisão

Antes do gate, a skill `video-director` pode revisar um insert animado mais longo
(ritmo, legibilidade, movimento). Nunca no Formato 1, que tem revisão própria.
