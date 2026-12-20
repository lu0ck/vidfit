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
  desligar se não tiver Firefox ou quiser baixar só conteúdo público.

Baixar e comprimir um lote arrastado nunca rodam ao mesmo tempo — é sempre
uma operação por vez.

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

### Lançar um release com builds dos dois sistemas

O workflow `.github/workflows/release.yml` builda em `ubuntu-latest` e
`windows-latest` de verdade e publica os dois executáveis numa Release do
GitHub. Para disparar:

```bash
git tag v0.1.0
git push origin v0.1.0
```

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
