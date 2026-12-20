# VidFit — baixar vídeo por link e comprimir automaticamente

**Problema:** hoje Lucas baixa vídeos de redes sociais (YouTube, Instagram,
Reddit, Facebook etc.) pelo terminal, com `yt-dlp --cookies-from-browser
firefox`, e depois pede pra comprimir manualmente se o resultado passar do
limite. São dois passos, em dois lugares diferentes.

**Solução:** um campo de link na mesma janela do VidFit. Cola o link, clica em
"Baixar", o vídeo é baixado em segundo plano e, se o tamanho passar do limite
configurado, entra automaticamente no mesmo pipeline de compressão que já
existe — sem precisar de mais nenhum clique.

## Usuário e plataforma

Mesma base do [spec original](2026-12-19-compressor-video.md): um usuário só,
Linux e Windows, executável único sem dependência externa pro usuário
instalar.

Sites suportados: o que o `yt-dlp` suportar (centenas — YouTube, Instagram,
Reddit, Facebook, TikTok, Twitter/X etc.). O app não mantém lista própria;
um link de um site não suportado simplesmente falha com o erro que o
`yt-dlp` reportar.

## O que o app passa a fazer

1. Um campo de texto pra colar o link, ao lado (ou acima) da área de
   arrastar-e-soltar que já existe, com um botão "Baixar".
2. Ao clicar, baixa a melhor qualidade disponível (vídeo+áudio) pra pasta de
   downloads configurada, mostrando progresso (%) na mesma lista onde os
   arquivos arrastados aparecem.
3. O download sempre sai em **MP4**, remuxado/mesclado pelo `ffmpeg` que o
   app já traz embutido — mesmo quando a origem entrega vídeo e áudio
   separados (comum no YouTube), pra manter consistência com o resto do
   app.
4. Terminado o download: se o arquivo já estiver dentro do limite, pronto —
   fica só ele. Se passar do limite, o mesmo pipeline de compressão de hoje
   roda em cima dele automaticamente (duas passagens, bitrate/resolução
   calculados do jeito que já é feito), gerando o arquivo `(XMB)` do lado,
   **sem apagar nem sobrescrever o baixado original** — mesma convenção que
   já vale pro drag-and-drop.
5. Progresso e resultado aparecem na mesma linha da lista, reaproveitando
   as cores por status que já existem (verde = ok, cinza = já estava no
   limite, vermelho = falhou), com a etapa atual no texto ("baixando 45%",
   depois "comprimindo 60%" se for o caso).
6. Fechar a janela durante um download cancela ele, do mesmo jeito que já
   cancela uma compressão em andamento hoje.

## Configurações (novas)

Um pequeno painel de configurações (acessível por um botão/engrenagem na
janela principal), com:

- **Pasta de download.** Padrão: a pasta "Downloads" do sistema operacional
  (`~/Downloads` no Linux, o equivalente no Windows). Um botão "Escolher
  pasta" abre o seletor nativo. Fica salvo entre sessões.
- **Usar cookies do Firefox.** Checkbox, **ligado por padrão** (é o que
  Lucas já usa hoje), mas desligável — pra quem não tem Firefox instalado,
  ou quer baixar só conteúdo público sem tocar no navegador. Fica salvo
  entre sessões.

Essas duas opções ficam persistidas com o mecanismo de configurações do
próprio Qt (`QSettings`) — não precisa de um arquivo de config novo nem de
uma dependência extra.

Não há escolha de **qual** navegador (só Firefox, por ora) nem de
**qualidade** do download (sempre a melhor disponível, comprimindo depois se
precisar) — ver Fora de escopo.

## Decisão de arquitetura

`yt-dlp` entra como **dependência Python** do projeto (como o PySide6),
chamado pela sua API Python (`yt_dlp.YoutubeDL`) de dentro de um worker em
segundo plano, e não como um binário externo baixado à parte (diferente do
`ffmpeg`, que precisa disso por não ter equivalente puro-Python). Isso evita
repetir todo o esquema de baixar+fixar hash+testar em CI que o `ffmpeg` já
exige, e distribui junto do executável como qualquer outra lib do projeto.

O `ffmpeg`/`ffprobe` que o `yt-dlp` usa para mesclar/remuxar é o mesmo que o
VidFit já traz embutido (`vidfit.ffmpeg_path`), apontado explicitamente —
não depende de um `ffmpeg` do sistema existir à parte.

## Fora de escopo (v1)

- Baixar playlists inteiras de uma vez (um link por vez).
- Escolher outro navegador além do Firefox para os cookies.
- Baixar só o áudio.
- Escolher a qualidade/resolução do download (sempre a melhor disponível).
- Histórico de downloads ou lista de "já baixado antes".
- Pausar e retomar um download (cancelar e recomeçar do zero é o
  suficiente).

## Anti-objetivos

Mesmo funcionando "no papel", isto seria uma falha:

- Travar a janela enquanto baixa (tem que rodar em segundo plano, como a
  compressão já roda hoje).
- Um link inválido, site não suportado, vídeo privado ou sem internet
  quebrar o app em vez de aparecer como uma falha clara na lista.
- Deixar arquivo `.part`/temporário incompleto para trás quando um download
  falha ou é cancelado.
- Silenciosamente ignorar a opção de cookies do Firefox (se o checkbox diz
  que está usando, tem que estar usando de verdade — ou falhar visivelmente
  se o Firefox/perfil não for encontrado, nunca baixar sem avisar que caiu
  pro modo sem cookies).
