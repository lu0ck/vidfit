# VidFit

Comprime vídeos para caber em um tamanho-alvo. Arraste os arquivos para a
janela, escolha o limite em MB e cada vídeo sai comprimido, salvo ao lado do
original — que nunca é alterado. Também baixa vídeo direto por link
(YouTube, Instagram, Reddit, Facebook e qualquer outro site que o `yt-dlp`
suporte), comprimindo automaticamente se o resultado passar do limite.

## Como funciona

Para cada vídeo, o VidFit calcula a resolução, o fps e o bitrate que cabem
no limite escolhido (H.264 + AAC, duas passagens), com uma margem de 5% de
segurança. Se a saída ainda passar do limite, tenta mais uma vez com margem
maior; se mesmo assim passar, o arquivo de saída é removido e o item fica
marcado como falha — nenhuma saída acima do limite sobra no disco.

## Baixar vídeo por link

Cole o link no campo da janela principal e clique em "Baixar": o VidFit
busca a melhor qualidade disponível com o `yt-dlp` e, se o arquivo passar
do limite configurado, comprime automaticamente com o mesmo pipeline acima
— sem nenhum passo extra. Duas opções ficam no painel de configurações
(botão "⚙"):

- **Pasta de download** — padrão é a pasta "Downloads" do sistema, mas dá
  para trocar.
- **Usar cookies do Firefox** — ligado por padrão, para baixar conteúdo que
  exige login (lê o perfil do Firefox já instalado na máquina); dá para
  desligar se não tiver Firefox ou quiser baixar só conteúdo público. Mesmo
  ligado, o VidFit só usa os cookies se o download sem eles falhar primeiro
  — a maioria dos vídeos (inclusive no YouTube) não precisa de login, e
  pedir login sem necessidade pode falhar em alguns sites.

Baixar e comprimir um lote arrastado nunca rodam ao mesmo tempo — é sempre
uma operação por vez.

## Baixar e usar no Windows (sem instalar nada)

Isso aqui é pra quem só quer usar o programa, sem mexer em código.

1. Abra a página de releases: https://github.com/lu0ck/vidfit/releases
2. Na release mais recente (a primeira da lista), em "Assets", clique em
   **vidfit-windows.exe** para baixar.
3. O Windows provavelmente vai mostrar um aviso azul dizendo que não
   reconhece o programa ("O Windows protegeu o computador" / "Windows
   protected your PC"). Isso é normal para programas sem certificado pago
   — clique em **"Mais informações"** e depois em **"Executar assim
   mesmo"**.
4. Pronto, é só isso — não tem instalador. Dá pra mover o `vidfit-windows.exe`
   para qualquer pasta (por exemplo, criar uma pasta "VidFit" na Área de
   Trabalho) e usar a partir dali. Dois cliques nele abre o programa.
5. Na primeira vez que abrir, pode demorar uns segundos a mais que o
   normal (o antivírus do Windows examina o arquivo) — é só esperar.

**Como usar:**

- **Para comprimir um vídeo que você já tem:** arraste o arquivo de vídeo
  para dentro da janela do programa, escolha o tamanho em "Limite de
  tamanho" (em MB) e clique em **Comprimir**. O vídeo comprimido é salvo
  do lado do original, sem apagar nem alterar o original.
- **Para baixar um vídeo de um link** (YouTube, Instagram, Reddit,
  Facebook, etc.): copie o link do vídeo, cole no campo "Cole o link
  aqui" e clique em **Baixar**. Se o vídeo baixado passar do limite
  configurado, o programa já comprime automaticamente em seguida, sem
  precisar fazer mais nada.
- Quando um vídeo termina (comprimido ou baixado com sucesso), aparece um
  botão **Abrir pasta** do lado da linha, que já abre a pasta onde o
  arquivo foi salvo.
- O botão **⚙** abre as configurações: lá dá pra escolher em qual pasta
  salvar os downloads (o padrão é a pasta "Downloads" do Windows) e
  ligar/desligar o uso dos cookies do Firefox (necessário só para baixar
  vídeo que exige login).

## Rodar a partir do código

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```bash
uv venv
uv pip install -e ".[dev]"
uv run python -m vidfit
```

Rodar os testes:

```bash
uv run pytest -v
```

## Construir o executável

O executável embute o ffmpeg e o ffprobe, então quem recebe o programa não
precisa instalar nada.

```bash
uv run python tools/fetch_ffmpeg.py   # baixa ffmpeg/ffprobe para vendor/<plataforma>/
uv run pyinstaller vidfit.spec
```

Gera `dist/vidfit` no Linux e `dist/vidfit.exe` no Windows — cada um
construído no seu próprio sistema (o PyInstaller não faz build cruzado).

## Licença do ffmpeg

`tools/fetch_ffmpeg.py` baixa builds estáticas de
[BtbN/FFmpeg-Builds](https://github.com/FFmpeg-Builds/FFmpeg-Builds)
licenciadas sob a GPL, fixadas numa tag datada e imutável (não a tag
"latest", que é sobrescrita) com o SHA-256 de cada arquivo conferido após o
download. A build exata usada hoje:
[autobuild-2026-12-19-13-21](https://github.com/FFmpeg-Builds/FFmpeg-Builds/releases/tag/autobuild-2026-12-19-13-21).
O VidFit os invoca como processos externos (não os vincula), mas, como são
distribuídos junto do executável, o pacote final segue os termos da GPL.

A função de baixar por link usa o [`yt-dlp`](https://github.com/yt-dlp/yt-dlp),
que é Unlicense/domínio público — sem obrigação extra de atribuição, mas
fica registrado aqui o que o executável embute.
