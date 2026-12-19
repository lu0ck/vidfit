# VidFit

Comprime vídeos para caber em um tamanho-alvo. Arraste os arquivos para a
janela, escolha o limite em MB e cada vídeo sai comprimido, salvo ao lado do
original — que nunca é alterado.

## Como funciona

Para cada vídeo, o VidFit calcula a resolução, o fps e o bitrate que cabem
no limite escolhido (H.264 + AAC, duas passagens), com uma margem de 5% de
segurança. Se a saída ainda passar do limite, tenta mais uma vez com margem
maior; se mesmo assim passar, o arquivo de saída é removido e o item fica
marcado como falha — nenhuma saída acima do limite sobra no disco.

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
