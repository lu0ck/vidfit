# VidFit — compressor de vídeo por tamanho-alvo

**Problema:** Lucas precisa enviar vídeos verticais (Instagram, 1080x1920 ou
1440x2560, 60 fps, VP9) por um canal com limite de 20 MB. Hoje isso é feito à
mão, um `ffmpeg` de duas passagens por arquivo, com a conta do bitrate feita
na calculadora. Vários arquivos por vez tornam isso repetitivo e lento.

**Solução:** Um aplicativo de desktop onde ele arrasta os arquivos para dentro
da janela e cada um sai comprimido abaixo do limite, salvo ao lado do
original, sem precisar escolher bitrate ou resolução.

## Usuário e plataforma

- Um usuário só, em máquina própria. Sem contas, sem rede, sem telemetria.
- Linux (ambiente principal de hoje) **e** Windows. O mesmo código roda nos
  dois; cada um tem seu executável.
- Distribuído como executável único, com `ffmpeg` e `ffprobe` embutidos: o
  usuário não instala dependência nenhuma.

## O que o app faz

1. Abre uma janela com uma área de "arraste os vídeos aqui" e uma lista.
2. Aceita arquivos soltos na janela (vários de uma vez).
3. Para cada arquivo, calcula sozinho a resolução, o fps e o bitrate que
   cabem no limite, comprime e salva ao lado do original.
4. Mostra o progresso de cada arquivo e, no fim, o tamanho resultante.
5. O original nunca é alterado nem apagado.

## Decisões de compressão

Vêm da conversa e dos três vídeos já comprimidos à mão, que servem de
referência para os testes.

- **Limite padrão: 20 MB**, ajustável na janela. MB é decimal:
  1 MB = 1 000 000 bytes, então 20 MB = 20 000 000 bytes.
- **Margem de segurança: 95%** do limite é o alvo real, para absorver o
  overhead do contêiner. Foi o que deu 7,66 MB num alvo de 8 MB e 19,5 MB num
  alvo de 20 MB.
- **Codec de saída: H.264 (libx264, preset `slow`) + AAC em MP4**, com
  `+faststart`. H.264 porque a compatibilidade importa mais que eficiência
  aqui.
- **Duas passagens**, com o bitrate de vídeo calculado a partir da duração:
  `bitrate_vídeo = (limite × 0,95 × 8 / duração) / 1000 − bitrate_áudio`.
- **Áudio: AAC a 96 kbps.** Se o arquivo não tem faixa de áudio, esses 96 kbps
  voltam para o vídeo.
- **fps: no máximo 30.** Fontes de 60 fps caem para 30; fontes de 30 fps ou
  menos ficam como estão.
- **Resolução: escolhida pelo bitrate disponível.** Com pouco bitrate, uma
  imagem menor fica mais limpa do que a resolução original esmagada. A escala
  é feita pelo lado menor do vídeo, e **nunca aumenta** a resolução:

  | Lado menor alvo | Bitrate de vídeo mínimo |
  |---|---|
  | 1440 | 3000 kbps |
  | 1080 | 1500 kbps |
  | 720  | 700 kbps  |
  | 540  | 350 kbps  |
  | 360  | 150 kbps  |
  | 270  | (qualquer) |

  Escolhe-se o maior lado menor que caiba no bitrate e não ultrapasse o do
  original. Os três vídeos já feitos à mão caem todos em 720, que foi a
  escolha manual — é a validação da tabela.

- **Arquivo já abaixo do limite não é recomprimido**, só reportado como
  dispensado.
- **Se mesmo assim a saída passar do limite**, o app tenta mais uma vez com
  88% do limite como alvo. Se ainda passar, o arquivo é removido e o caso é
  reportado como falha, para nunca sobrar uma saída grande demais achando que
  deu certo.

## Nome do arquivo de saída

`<nome original> (20MB).mp4`, na mesma pasta do original — o padrão que já foi
usado à mão. Se o nome já existir, acrescenta um contador em vez de
sobrescrever. Os nomes reais têm espaços, colchetes e acentos
(`Video by linaalves [DhBjmTABaZ-].mp4`), e isso precisa funcionar.

## Fora de escopo

- Cortar, girar, legendar ou editar de qualquer forma.
- Fila em paralelo: um arquivo por vez basta.
- Observar pasta sozinho, no plano de fundo.
- Presets por rede social, perfil de qualidade, escolha de codec na interface.
- macOS.

## Interface

Em português. Tela única: área de soltar, lista com nome, estado e progresso
de cada arquivo, campo do limite em MB, botão de comprimir. Nada de menus,
abas ou configurações além do limite.
