# Formato 3: reação em tela dividida

Pedido do usuário em 2026-11-08. A pessoa aparece reagindo ao vídeo de outra pessoa.

## Estrutura
1. **Entrada:** fala curta dele na metade de baixo; conteúdo mudo em cima, com cartão de citação.
2. **Meio:** conteúdo em cima, com o áudio dele; a pessoa ouvindo embaixo, sem som próprio.
3. **Saída:** tela cheia, com a fala de encerramento. É o fim do vídeo: **sem tela azul final**.

## Regras
- **Divisão:** um pouco abaixo do centro, nunca acima (08/12), com dissolução larga. Em 4K, passar sempre no job: `moldura.fade_ini` 1600, `fade_fim` 2560, `topo_cabeca` 2300. Desde 24/12/2026 esse é o padrão do `reacao.py`, e a trava `alargar()` corrige job com transição menor que 900 linhas (os lotes 19 e 20 saíram com 384 e ele reprovou: "quase uma linha reta"). O `reacao.py` também desfoca o fundo do take logo acima da cabeça (a quina do teto da sala desenhava uma linha) e a legenda antiga que cai na transparência (`borrao_ini`, padrão 1990). Se a legenda da fonte cai na divisão, usar a nossa (`sem_legenda` false). **Antes de subir qualquer lote, abrir um quadro em tamanho real de cada vídeo e olhar a divisão.** Até 2026-12-21 a abertura cortava a dissolução na linha 2132 e deixava uma linha reta quando `fade_fim` passava disso (lote17); corrigido, a faixa agora vai até o fim da transparência. Com `trechos`, a largura vem de `fade_largura` (padrão 960), não de `fade_fim`. Nenhum gerador de job fixa a mesma moldura para o lote inteiro.
- **Passagem:** o vídeo de cima fica transparente na parte de baixo e se funde com a imagem da pessoa, sem borda, sombra ou faixa escura. Sem matte.
- **Troca para a saída:** clarão `saida` com whoosh baixo, também com whoosh. O outro clarão do formato fica no corte da abertura (ver "Abertura com corte").
- **Conteúdo maior que o trecho ouvindo:** esse trecho entra em laço, sem repetir a fala, com fusão curta só no painel de baixo.
- **Entrada e saída:** sempre da mesma roupa. O script recusa a mistura.
- **Takes exclusivos por Página (2026-12-23):** take da principal (Dr. Geovane Júnior) nunca entra em vídeo da Jr (Dr. Geovane Jr), e vice-versa, porque a repetição saturou e derrubou a originalidade. Principal: 17 a 21. Jr: 22 a 29. Todo job novo dessas Páginas leva `"pagina": "principal"` ou `"jr"`; o `reacao.py` recusa take de outra Página e os antigos (1 a 16), que rodaram nas duas.
- **Identificação e pedido para seguir:** cortar do conteúdo os trechos em que a pessoa, profissional de saúde ou não, se identifica (nome, profissão, cargo, perfil) ou pede para seguir. Vale em qualquer ponto do vídeo. Transcrever com tempo por palavra antes de montar, cortar a frase inteira e conferir se o que sobra continua fazendo sentido. Nome ou perfil só escrito na tela não sai com esse corte: avisar o usuário.
- **Chamada de abertura do criador (2026-12-03):** a entrada dele já diz "olha esse vídeo que viralizou". Se o conteúdo abre com a chamada do outro ("Você viu esse vídeo que viralizou?", "Presta atenção nesse vídeo", "Esse é o vídeo mais comentado da semana. Assiste aí."), o `ini` começa depois dela, no silêncio antes da primeira frase do assunto (conferir com `speech_regions.py`). Nunca usar `ini` fixo de 0,3 s. O `reacao.py` recusa o job quando acha essa chamada nos primeiros 6 s (`checar_abertura`); `"abertura_ok": true` libera quando a frase fizer parte do assunto. Erro de 03/12: celular, Crocs e infecção urinária foram postados com a voz do outro repetindo a frase dele.
- **Capa:** sempre `capa_texto`, o cartão de aspas com balão verde (13/12). A capa original do criador só com `"capa_original": true`, a pedido.
- **Conteúdo dentro de outra montagem:** usar só a pessoa original. A fala e a saída do outro reator saem, e o que vaza do fundo dele fica fora da dissolução.
- **Sem zoom no conteúdo:** pedido dele em 2026-11-09. Sempre a largura inteira do vídeo, porque o zoom cortava a pessoa (vídeos 06, 08 e 12 do primeiro lote). Para esconder o que vaza, ajustar `moldura`, nunca ampliar. Logo do conteúdo que sobrar fica: avisar o usuário.
- **Enquadramento em todo vídeo:** pedido dele em 2026-11-09. Analisar o conteúdo cena a cena e corrigir sempre o que não couber bem em cima, em todo vídeo novo. O recorte acompanha o rosto (`moldura.trechos`). Se não couber, a imagem dele desce por um tempo, a parte de baixo fica menor, e depois volta ao normal. Sem zoom. Conferir quadros de cada trecho antes de entregar.
- **Sem nome e sem CRM no vídeo:** regra dele de 2026-12-13, para todas as redes; substitui a identificação na entrada e na saída. É o padrão do `reacao.py`. `id_nome` e `id_reg` no job só a pedido.
- **Velocidade:** 1,07× no vídeo inteiro, com o tom preservado.
- **Resolução:** 4K vertical, a das entradas e saídas.

## Entrega
Cada vídeo editado vai com uma legenda para o post no padrão que ele definiu ao reescrever 51 de 55 legendas em 2026-11-09 (mediana de 73 para 25 palavras). Exemplos: `~/Videos/reacoes/prontos/legendas.md` e `lote2/legendas.md`.

Estrutura: gancho curto, no máximo uma frase de contexto, uma chamada para salvar, enviar ou comentar, e 2 a 4 hashtags do tema (máximo de 5). Alvo de 15 a 30 palavras antes das hashtags. `Dr. Geovane Júnior` / `CRM - PE 28037` entra só na legenda do Instagram; Facebook, TikTok e YouTube vão sem (13/12/2026).

- A legenda chama para o vídeo e não resume o conteúdo. Lista só quando ela é o valor do post.
- Evitar "segundo ele", "no vídeo" e "essa é a tese dele".
- Tese discutível: não resumir. Perguntar o que a pessoa achou, sem frase de cuidado ("leve a dúvida à consulta", "fale com seu médico"): pedido dele em 2026-11-22.
- Preferir "canetinha" ou "caneta" a nome comercial no texto.
- Conferir em um quadro se quem fala é homem ou mulher antes de usar ele ou ela.
- Passar pelo `humanizer` e não inventar fato, número ou nome.

No TikTok, somar `#fy #viral #fyp`. A capa precisa mostrar o Dr. Geovane de olhos abertos e sem careta. Escolher o quadro enquanto o cartão de aspas está na tela (antes do clarão, ~0 a 2,1 s) e medir com `cover.Eyes().medir()` sobre a metade de baixo: olho ≥ 95% da mediana do trecho e a menor abertura de boca (alvo < 0,08). Depois do clarão a boca fecha, mas as aspas já sumiram.

## Como montar
```bash
python helpers/reacao.py job.json -o saida.mp4
```
O job traz `conteudo`, `ini`, `fim`, `intro_fim`, `cortes`, `capa` (`box` ou `rect`, em pixels de 720x1280), `palavras`, `troca`, `entrada` e `saida`. Conferir `capa` e o texto da legenda em cada vídeo.

`moldura` é opcional e ajusta um vídeo sem zoom: `y` (linha do original em que o recorte começa, para tirar faixa preta ou subir o rosto), `fade_ini` e `fade_fim` (dissolução em 4K; `fade_fim` termina antes de o outro reator aparecer), `topo_cabeca` e `leg_y`. Conteúdo muito fechado no rosto: `fade_largura` maior e `eu_folga` maior deixam a cabeça dele entrar na transparência, em altura intermediária. Boca na dissolução: subir com `y` ou começar a dissolução mais abaixo. Para variar por cena: `trechos`, lista de `{t, y, fade_ini}` em segundos do conteúdo já cortado, com `fade_largura` opcional; a imagem de baixo e a legenda deslizam junto. Conteúdo com legenda própria no meio da imagem: `sem_legenda`, em vez de escrever por cima. A biblioteca fica fora do repositório, em `~/Videos/reacoes/biblioteca.json`.

## Estado
Em uso: lote de 20 vídeos em 2026-11-08, com quadros de cada um revisados. Áudio medido, mas não ouvido por inteiro.

## Enquadramento e conferência automáticos (2026-12-21)
- **`"moldura": "auto"` no job (ou job sem moldura):** o `reacao.py` chama `enquadrar.py`, que lê rosto e legenda queimada com o Vision do macOS e escolhe, por cena, a posição em que a boca fica inteira e a legenda não cai na dissolução. Só desliza o recorte; quando não cabe, desce a divisão. Uma altura de divisão para o vídeo todo, mudança só em corte de cena. Conteúdo que já traz outro reator embaixo, ou emenda gravada, vira limite. Para ver ou gravar antes do render: `python helpers/enquadrar.py job.json [--gravar]`. Linha `OLHAR` = cena em que nada coube bem: conferir um quadro.
- Moldura escrita à mão no job continua valendo e não é recalculada.
- **Conferência no fim de todo render:** `split_check.py` lê o vídeo pronto e acusa linha reta (ERRO), legenda apagada, boca na dissolução e dissolução no rosto de baixo (AVISO). ERRO não vai para post. `"conferir": false` desliga. Em vídeo pronto: `python helpers/split_check.py final.mp4 --ini <fim da abertura> --fim <início da saída> --job job.json`.
- Calibrado nos 111 vídeos do lote18: acha os 17 com linha conhecida e mais 11, entre eles os que tinham uma borda preta por trás da dissolução (cabeça muito no alto do take), corrigida no mesmo dia.
- Conteúdo mais curto que o painel: a última linha é repetida até o fim da dissolução, em vez de espremê-la.
- **Testado e descartado:** fusão em duas bandas (cor larga, detalhe estreito), a técnica de panorama. Nos quadros reais não mudou nada visível. O que estraga a tela dividida é onde a divisão cai, não a curva da fusão.

## Em lote
- **Antes do primeiro render:** montar uma tira de quadros dos primeiros segundos de cada conteúdo e anotar no job onde o cartão do criador termina. A detecção automática já falhou e custou sete refações.
- **Paralelismo:** usar `xargs -P 2` (ou outro número fixo). Contar com `jobs -r` no zsh roda em subshell, dá sempre zero e já abriu 36 renders juntos. Conferir nos primeiros segundos quantos `ffmpeg` subiram; ao cancelar, encerrar também os `ffmpeg` filhos.
- **Revisão:** olhar quadros de vários momentos de cada vídeo. Olhos e boca precisam estar inteiros acima da dissolução.
- **Takes:** ficam no HD EXTERNO GEOVANE, em mais de uma pasta; vale o caminho da `biblioteca.json`. Sem o HD, avisar e não seguir. O `reacao.py` para antes do render se o arquivo não estiver no caminho da biblioteca.

## Armadilhas
- Conteúdo pode ter cartão próprio logo depois da abertura: use `cartao_ate` ou `cartao2` no job, senão ele fica por baixo da legenda nova.
- Pessoa que anda pela largura ou close em que a boca cai na dissolução: conferir quadros de vários momentos, não só do começo.
- Capa com linha sumindo: quando o texto entra animado ou uma linha é curta, use `capa.ate` (fim da janela de leitura), `capa.minimo` ou `capa.rect`. Conferir o quadro com a capa ao lado do original.
- Texto da legenda vem da transcrição: corrigir com `troca`, e deixar o trecho sem legenda quando a fala não estiver clara.


## Abertura com corte: PADRÃO (2026-11-09)

Aprovado por ele como padrão de todo vídeo do Formato 3. Vale também para entradas de take único (1 a 6): a escuta começa com um salto no mesmo arquivo. `"corte": false` no job volta ao formato antigo, só a pedido.


Pedido do Dr. Geovane: a abertura mostra uma IMAGEM parada do conteúdo em cima, com ele falando embaixo; em seguida um clarão rápido (e whoosh baixo) marca o corte para outro take dele assistindo, e o conteúdo começa no corte. Na biblioteca, a entrada leva `ouvindo_arquivo`, `ouvindo` [ini, fim] e `topo_cabelo_ouvindo`; `reacao.py` entra nesse modo sozinho. `imagem_t` no job escolhe o quadro da imagem (padrão: metade de `intro_fim`). Pode ser depois de `intro_fim`: se o vídeo original abre com título ou cartão próprio, escolha um quadro em que ele já sumiu, senão os dois textos se sobrepõem na capa. Takes completos: 7 a 29, com o caminho de cada um em `biblioteca.json`.

## Cartão de aspas desenhado (2026-11-16)

**Obrigatório em todo vídeo (13/12/2026, pedido dele):** o conteúdo de cima sempre leva o texto de capa no cartão de aspas com o balão verde, venha o conteúdo montado ou não. Todo job tem `capa_texto`; o `reacao.py` recusa o job sem ele. A capa original do criador só volta com `"capa_original": true`, a pedido. O texto segue as regras da capa (curto, sem inventar, fiel ao assunto do vídeo).

Quando o conteúdo já vem montado por outro reator, a capa dele fica em cima do reator que se mexe e o extrator perde linhas (no lote 4 a última linha sumiu atrás da cabeça). Nesse caso use `capa_texto` no job: o `reacao.py` desenha o cartão no padrão aprovado (balão verde-menta 100,203,165 com aspas brancas, Montserrat ExtraBold em caixa alta, aspas retas, faixas brancas), com a última faixa em `capa_base` (4K, padrão 2050, em cima da linha divisória). Se o conteúdo tiver legenda própria logo abaixo, suba o cartão (`capa_base` ~1720). Use também `intro_fim = ini + 0.6` e `imagem_t = ini + 0.35`, para a imagem parada da abertura vir do conteúdo já sem o cartão do outro reator. Conteúdo com legenda própria: `sem_legenda: true`, senão a legenda sai dobrada.

## Vídeo dele mesmo como conteúdo e tela cheia (2026-11-19)

Pedido do usuário: repostar reels antigos dele que viralizaram no Formato 3, com o reel antigo em cima e ele reagindo embaixo. Antes de montar, o reel antigo passa por uma otimização: corte das pausas pela transcrição (a trilha de fundo esconde os silêncios do `speech_regions.py`), tratamento de pele, brilho e nitidez (`~/Videos/repost20/grade_pele.txt`: suavização só nas áreas lisas, depois clareamento leve, nitidez por último), sem aceleração, porque o `reacao.py` já aplica 1,07×. Corta o cartão final da marca antiga e qualquer pedido para seguir.

`tela_cheia` no job: lista de `[a, b]` em segundos do conteúdo já cortado. Nesses trechos o conteúdo ocupa a tela inteira por cima da escuta e da legenda nova. Usar onde ele não aparece no reel antigo (b-roll, detectado por rosto) e no título queimado da abertura, que na tela dividida cai na dissolução e aparece cortado. O conteúdo pode ter qualquer resolução: os recortes agora são proporcionais à largura.

`inserts` no job: b-roll externo em tela cheia por cima do conteúdo, com a fala seguindo e a legenda nova por cima. Cada item: `{"arquivo", "de", "ate", "src", "x"}`, com `de`/`ate` em segundos do conteúdo já cortado, `src` o início no clipe e `x` (0 a 1) a posição horizontal do recorte vertical em clipe 16:9. Usar quando o reel antigo não tem b-roll próprio: acervo `~/Videos/stock-medico` primeiro, Shutterstock depois. Inserts de 1,3 a 2 s, na palavra que o clipe ilustra.

## Conteúdo que também vem em tela dividida (2026-12-08, aprovado)

Pedido do usuário, para todo vídeo de tela dividida (gravado ou cartoon): quando o conteúdo de cima também está dividido (o criador original numa metade e outra coisa na outra, como título com o rosto embaixo), a divisão desce e a pessoa de baixo diminui nesse trecho, para o rosto do conteúdo aparecer inteiro. Quando o conteúdo volta à tela cheia, a divisão volta ao normal. Fazer com `moldura.trechos`, com `t` em segundos do conteúdo já cortado: por exemplo `[{"t":0,"y":0,"fade_ini":2020},{"t":7.95,"y":0,"fade_ini":1880}]`. Achar o corte pela troca de cor média no topo do quadro. A rampa de 0,45 s evita salto. Exemplo aprovado: `~/Videos/boneco-dr/reacao/r07qxo/job.json` (beterraba, cartoon padrão 2).

No lote15 (08/12) isso passou batido em 9 vídeos e ele apontou r11, r12 e r14. Sinal para achar: com o enquadramento por rosto, um trecho com `y` ≥ 400 quase sempre é conteúdo dividido (o rosto ficou na metade de baixo). Conferir um quadro do meio de cada um (`lote15/bin/split_check.py`) e, nos confirmados, `y` 250 e `fade_ini = (y_antigo + 417 − 250) × 3` (`lote15/bin/split_fix.py`, que marca `dividido: true`). Trecho com `y` alto que é imagem cheia fica como está. Fazer isso antes do primeiro render, não depois.

**Altura da linha de transição (pedido de 08/12, lote15):** a linha fica um pouco abaixo do centro da tela, nunca acima. Em 4K: `moldura.fade_ini` 1600, `fade_fim` 2560 e `topo_cabeca` 2300; em todo trecho, `fade_ini` no mínimo 1600. Ele reclamou de 1250 (linha alta demais) em quase todos os vídeos do lote. Nos trechos com conteúdo dividido, a linha desce ainda mais (ver acima). O r06, que ele aprovou, usava 2020 na maior parte.

## Cartão do vídeo original no 1º instante (2026-12-23)
Conteúdo do acervo que já é react pode trazer o cartão de aspas dele nos primeiros quadros, e o cartão vazava logo depois do clarão. `reacao.py` detecta o balão verde-menta que some em até 1 s e segura a imagem de cima no primeiro quadro limpo, com o som inteiro (`fim_do_cartao`, `congelar_inicio`). Na revisão, conferir a abertura de 0,25 em 0,25 s entre 2 e 7 s: amostra de 4 em 4 s não mostra isso.
