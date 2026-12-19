# VidFit Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Um app de desktop para Windows e Linux onde o usuário arrasta vídeos para dentro da janela e cada um sai comprimido abaixo de um limite de tamanho, salvo ao lado do original.

**Architecture:** Três camadas. O núcleo é uma função pura que transforma metadados + limite em um plano de codificação (`plan.py`) — é onde mora a regra de negócio e onde ficam os testes mais densos. Em volta dela, dois adaptadores finos de processo (`probe.py` lê metadados, `encode.py` roda as duas passagens) e um orquestrador por arquivo (`job.py`) que decide pular, comprimir, verificar e tentar de novo. Em cima, uma janela Qt que só coleta arquivos e exibe progresso, com a fila rodando em uma QThread para não travar a interface.

**Tech Stack:** Python 3.12, PySide6 (Qt 6), ffmpeg/ffprobe como subprocessos, pytest + pytest-qt, PyInstaller para empacotar, uv para o ambiente.

**Spec:** `docs/superpowers/specs/2026-12-19-compressor-video.md`

## Global Constraints

- Python 3.12+; PySide6 6.7+; ffmpeg/ffprobe 6.1+ (libx264 e aac presentes).
- Windows e Linux, do mesmo código. Nenhum caminho ou extensão específica de
  sistema fora de `ffmpeg_path.py`.
- Todo `subprocess` roda com `creationflags=subprocess.CREATE_NO_WINDOW` no
  Windows, para não piscar console. Definir a flag em um único lugar
  (`ffmpeg_path.STARTUP_FLAGS`, `0` fora do Windows).
- MB é decimal: 1 MB = 1 000 000 bytes. O limite padrão é 20 MB =
  `20_000_000` bytes.
- Margem de segurança (`fill`) = `0.95` do limite; a retentativa usa `0.88`.
- Saída sempre H.264 (`libx264`, preset `slow`) + AAC 96 kbps em MP4 com
  `-movflags +faststart`.
- fps de saída ≤ 30. Resolução nunca aumenta.
- O arquivo original nunca é alterado, movido ou apagado.
- Nenhuma saída acima do limite pode sobrar no disco.
- Textos da interface em português.
- TDD em todas as tarefas; um commit por tarefa, no mínimo.

## Review Focus

1. **Arquivo que não é vídeo** (imagem, PDF, `.txt`) arrastado junto: o job
   daquele arquivo falha com mensagem legível e a fila segue nos outros.
   Teste na Task 5.
2. **Vídeo sem faixa de áudio:** os 96 kbps do áudio voltam para o vídeo e a
   codificação não quebra ao mapear uma trilha inexistente. Testes nas
   Tasks 3 e 5.
3. **Saída ainda acima do limite** depois de codificar: uma retentativa com
   `fill=0.88` e, se ainda passar, o arquivo é apagado e o job é reportado
   como falha. Teste na Task 5.
4. **Nomes com colchetes, espaços e acentos** (`Video by linaalves
   [DhBjmTABaZ-].mp4`): nenhum erro de quoting, e o nome de saída não
   sobrescreve arquivo existente. Teste na Task 5.
5. **ffmpeg ausente** na máquina: erro claro, detectado na abertura do app, em
   vez de estouro no meio da fila. Testes nas Tasks 1 e 6.

---

### Task 1: Esqueleto do projeto e localização do ffmpeg

**Files:**
- Create: `pyproject.toml`, `vidfit/__init__.py`, `vidfit/ffmpeg_path.py`, `tests/conftest.py`
- Test: `tests/test_ffmpeg_path.py`

**Interfaces:**
- Consumes: nada.
- Produces: `find_tool(name: str, *, search_path: Sequence[Path] | None = None) -> Path`, que levanta `FfmpegMissing(name)`; a constante `STARTUP_FLAGS: int`; os atalhos `ffmpeg() -> Path` e `ffprobe() -> Path`.

- [ ] **Step 1: Criar o projeto e o ambiente**

`pyproject.toml` com `name = "vidfit"`, `requires-python = ">=3.12"`,
dependência `PySide6>=6.7`, grupo dev com `pytest`, `pytest-qt`,
`pyinstaller`. Depois: `git init`, `uv venv`, `uv pip install -e ".[dev]"`.

- [ ] **Step 2: Escrever os testes que falham**

```python
def test_find_tool_prefers_bundled_dir(tmp_path):
    bundled = tmp_path / "ffmpeg"
    bundled.touch(mode=0o755)
    assert find_tool("ffmpeg", search_path=[tmp_path]) == bundled

def test_find_tool_falls_back_to_system_path():
    assert find_tool("ffprobe").exists()

def test_find_tool_raises_when_missing(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(FfmpegMissing) as exc:
        find_tool("ffmpeg", search_path=[tmp_path])
    assert "ffmpeg" in str(exc.value)
```

- [ ] **Step 3: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_ffmpeg_path.py -v`
Expected: FAIL com `ModuleNotFoundError: No module named 'vidfit.ffmpeg_path'`

- [ ] **Step 4: Implementar `vidfit/ffmpeg_path.py`**

Ordem de busca: diretório embutido (`sys._MEIPASS` quando existir, senão
`vendor/` ao lado do pacote, senão `search_path`), depois `shutil.which`.
No Windows o nome ganha `.exe`. `STARTUP_FLAGS` é
`subprocess.CREATE_NO_WINDOW` só em `sys.platform == "win32"`, senão `0`.

- [ ] **Step 5: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_ffmpeg_path.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml vidfit/ tests/
git commit -m "add project skeleton and ffmpeg discovery"
```

---

### Task 2: Leitura de metadados com ffprobe

**Files:**
- Create: `vidfit/probe.py`
- Modify: `tests/conftest.py`
- Test: `tests/test_probe.py`

**Interfaces:**
- Consumes: `ffmpeg_path.ffprobe()`, `ffmpeg_path.STARTUP_FLAGS`.
- Produces: `@dataclass(frozen=True) MediaInfo(duration: float, width: int, height: int, fps: float, has_audio: bool, size_bytes: int)`; `probe(path: Path) -> MediaInfo`, que levanta `NotAVideo(path, detail)`.

- [ ] **Step 1: Adicionar as fixtures de vídeo ao `tests/conftest.py`**

Três fixtures com escopo de sessão, geradas por ffmpeg em `tmp_path_factory`:
`sample_video` (`testsrc2` 320x240, 30 fps, 2 s, com `sine` 440 Hz),
`silent_video` (mesmo vídeo, sem faixa de áudio) e `not_a_video` (um `.txt`
com texto qualquer).

- [ ] **Step 2: Escrever os testes que falham**

```python
def test_probe_reads_streams(sample_video):
    info = probe(sample_video)
    assert (info.width, info.height) == (320, 240)
    assert info.fps == pytest.approx(30.0)
    assert info.duration == pytest.approx(2.0, abs=0.1)
    assert info.has_audio is True
    assert info.size_bytes == sample_video.stat().st_size

def test_probe_detects_missing_audio(silent_video):
    assert probe(silent_video).has_audio is False

def test_probe_rejects_non_video(not_a_video):
    with pytest.raises(NotAVideo):
        probe(not_a_video)

def test_probe_rejects_zero_duration(tmp_path):
    # container sem duração utilizável
    with pytest.raises(NotAVideo):
        probe(make_video(tmp_path, duration=0))
```

- [ ] **Step 3: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_probe.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 4: Implementar `probe(path)` em `vidfit/probe.py`**

`ffprobe -v error -print_format json -show_format -show_streams`, lido com
`json.loads`. `fps` vem de `r_frame_rate` (`"60/1"`), avaliado como fração.
Sem stream de vídeo, JSON inválido, saída de erro do ffprobe ou
`duration <= 0` → `NotAVideo`.

- [ ] **Step 5: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_probe.py -v`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add vidfit/probe.py tests/
git commit -m "read media metadata with ffprobe"
```

---

### Task 3: Planejador de bitrate e resolução

O núcleo da regra de negócio, puro e sem I/O. Os valores esperados dos três
primeiros testes vêm dos vídeos que já foram comprimidos à mão.

**Files:**
- Create: `vidfit/plan.py`
- Test: `tests/test_plan.py`

**Interfaces:**
- Consumes: `probe.MediaInfo`.
- Produces: `@dataclass(frozen=True) EncodePlan(width: int, height: int, fps: float, video_kbps: int, audio_kbps: int)`; `choose_short_side(source_short_side: int, video_kbps: int) -> int`; `build_plan(info: MediaInfo, limit_bytes: int, *, fill: float = 0.95, max_fps: float = 30.0) -> EncodePlan`, que levanta `BudgetTooSmall(limit_bytes, duration)`. A tabela `MIN_KBPS: dict[int, int]` da spec é pública para os testes.

- [ ] **Step 1: Escrever os testes que falham**

```python
def info(duration, width, height, fps, has_audio=True):
    return MediaInfo(duration, width, height, fps, has_audio, size_bytes=0)

def test_plan_matches_manual_encode_linaalves():
    p = build_plan(info(61.883333, 1080, 1920, 60), 8_000_000)
    assert (p.width, p.height) == (720, 1280)
    assert p.fps == 30
    assert p.video_kbps == 886
    assert p.audio_kbps == 96

def test_plan_matches_manual_encode_dreamsanity():
    p = build_plan(info(177.053991, 1440, 2560, 60), 20_000_000)
    assert (p.width, p.height) == (720, 1280)
    assert p.video_kbps == 762

def test_plan_keeps_source_resolution_and_fps_when_they_already_fit():
    p = build_plan(info(73.307007, 720, 1280, 30), 8_000_000)
    assert (p.width, p.height, p.fps) == (720, 1280, 30)
    assert p.video_kbps == 733

def test_plan_gives_audio_budget_to_video_when_there_is_no_audio():
    p = build_plan(info(61.883333, 1080, 1920, 60, has_audio=False), 8_000_000)
    assert p.audio_kbps == 0
    assert p.video_kbps == 982

def test_plan_never_upscales():
    p = build_plan(info(10.0, 480, 854, 30), 20_000_000)
    assert (p.width, p.height) == (480, 854)

def test_plan_rounds_dimensions_to_even():
    p = build_plan(info(61.883333, 1080, 1921, 60), 8_000_000)
    assert (p.width, p.height) == (720, 1280)

def test_plan_raises_when_budget_cannot_cover_audio():
    with pytest.raises(BudgetTooSmall):
        build_plan(info(7200.0, 1080, 1920, 30), 20_000_000)

@pytest.mark.parametrize("kbps,expected", [
    (5000, 1080), (1600, 1080), (1400, 720), (800, 720),
    (600, 540), (300, 360), (100, 270),
])
def test_choose_short_side_follows_the_ladder(kbps, expected):
    assert choose_short_side(1080, kbps) == expected

def test_choose_short_side_keeps_off_ladder_source_size():
    assert choose_short_side(480, 15_000) == 480
```

- [ ] **Step 2: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_plan.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar `vidfit/plan.py`**

```python
MIN_KBPS = {1440: 3000, 1080: 1500, 720: 700, 540: 350, 360: 150, 270: 0}
```

`choose_short_side`: candidatos são as chaves de `MIN_KBPS` que não passam de
`source_short_side`, mais o próprio `source_short_side` quando ele não é uma
chave — e, nesse caso, o limiar dele é o da menor chave ≥ ele. Percorre em
ordem decrescente e devolve o primeiro cujo limiar cabe em `video_kbps`; se
nenhum couber, devolve o menor candidato.

`build_plan`: `video_kbps = int(limit_bytes * fill * 8 / duration / 1000) -
audio_kbps`, com `audio_kbps = 96 if info.has_audio else 0`; `video_kbps <= 0`
→ `BudgetTooSmall`. `fps = min(info.fps, max_fps)`. A escala aplica
`choose_short_side` ao lado menor e deriva o outro lado pela proporção,
arredondando os dois para baixo até ficarem pares.

- [ ] **Step 4: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_plan.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/plan.py tests/test_plan.py
git commit -m "add bitrate and resolution planner"
```

---

### Task 4: Codificação em duas passagens

**Files:**
- Create: `vidfit/encode.py`
- Test: `tests/test_encode.py`

**Interfaces:**
- Consumes: `plan.EncodePlan`, `ffmpeg_path.ffmpeg()`, `ffmpeg_path.STARTUP_FLAGS`.
- Produces: `encode(src: Path, dst: Path, plan: EncodePlan, *, on_progress: Callable[[float], None] | None = None) -> None`, que levanta `EncodeFailed(returncode, stderr_tail)`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_encode_produces_playable_output(sample_video, tmp_path):
    dst = tmp_path / "out.mp4"
    encode(sample_video, dst, EncodePlan(160, 120, 30, 200, 96))
    info = probe(dst)
    assert (info.width, info.height) == (160, 120)
    assert info.has_audio is True

def test_encode_omits_audio_when_plan_has_none(silent_video, tmp_path):
    dst = tmp_path / "out.mp4"
    encode(silent_video, dst, EncodePlan(160, 120, 30, 200, 0))
    assert probe(dst).has_audio is False

def test_encode_reports_monotonic_progress(sample_video, tmp_path):
    seen = []
    encode(sample_video, tmp_path / "out.mp4",
           EncodePlan(160, 120, 30, 200, 96), on_progress=seen.append)
    assert seen == sorted(seen)
    assert 0.0 <= seen[0] and seen[-1] == pytest.approx(1.0)

def test_encode_raises_on_ffmpeg_failure(not_a_video, tmp_path):
    with pytest.raises(EncodeFailed):
        encode(not_a_video, tmp_path / "out.mp4", EncodePlan(160, 120, 30, 200, 96))

def test_encode_leaves_no_passlog_behind(sample_video, tmp_path):
    encode(sample_video, tmp_path / "out.mp4", EncodePlan(160, 120, 30, 200, 96))
    assert list(tmp_path.glob("*.log")) == []
```

- [ ] **Step 2: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_encode.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar `encode(...)` em `vidfit/encode.py`**

Duas chamadas de ffmpeg com `-passlogfile` dentro de um
`tempfile.TemporaryDirectory` (garante o Step 1 do teste de passlog e permite
nomes de origem arbitrários). Argumentos fixos, montados como lista — nunca
`shell=True`:

```
-y -v error -i <src> -map 0:v:0 [-map 0:a:0]
-vf scale=<W>:<H>:flags=lanczos,fps=<FPS>
-c:v libx264 -preset slow -b:v <K>k -maxrate <K>k -bufsize <2K>k
-pix_fmt yuv420p -pass <1|2> -passlogfile <tmp>
pass 1: -an -f mp4 <os.devnull>
pass 2: -c:a aac -b:a <A>k -movflags +faststart <dst>
```

`-map 0:a:0` e o bloco de áudio só entram quando `plan.audio_kbps > 0`.
O progresso vem de `-progress pipe:1 -nostats`, lendo `out_time_ms` e
dividindo pela duração; a passagem 1 ocupa a faixa 0–0,5 e a 2, 0,5–1,0, com
`1.0` emitido ao final.

- [ ] **Step 4: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_encode.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/encode.py tests/test_encode.py
git commit -m "add two-pass ffmpeg encoder with progress"
```

---

### Task 5: Orquestração por arquivo

Onde moram quatro dos cinco itens de Review Focus.

**Files:**
- Create: `vidfit/job.py`
- Test: `tests/test_job.py`

**Interfaces:**
- Consumes: `probe.probe`, `plan.build_plan`, `encode.encode`.
- Produces: `class JobStatus(StrEnum)` com `DONE`, `SKIPPED_ALREADY_SMALL`, `FAILED`; `@dataclass(frozen=True) JobResult(status: JobStatus, source: Path, output: Path | None, size_bytes: int | None, message: str)`; `output_path_for(src: Path, limit_bytes: int) -> Path`; `run_job(src: Path, limit_bytes: int, *, on_progress: Callable[[float], None] | None = None) -> JobResult`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_output_path_uses_limit_in_the_name(tmp_path):
    src = tmp_path / "Video by linaalves [DhBjmTABaZ-].mp4"
    assert output_path_for(src, 20_000_000).name == \
        "Video by linaalves [DhBjmTABaZ-] (20MB).mp4"

def test_output_path_does_not_overwrite(tmp_path):
    src = tmp_path / "clipe.mp4"
    (tmp_path / "clipe (20MB).mp4").touch()
    assert output_path_for(src, 20_000_000).name == "clipe (20MB) 2.mp4"

def test_run_job_compresses_under_the_limit(big_video, tmp_path):
    result = run_job(big_video, 300_000)
    assert result.status is JobStatus.DONE
    assert result.size_bytes <= 300_000
    assert result.output.exists()

def test_run_job_keeps_the_original_untouched(big_video):
    before = big_video.read_bytes()
    run_job(big_video, 300_000)
    assert big_video.read_bytes() == before

def test_run_job_skips_file_already_under_limit(sample_video):
    result = run_job(sample_video, 100_000_000)
    assert result.status is JobStatus.SKIPPED_ALREADY_SMALL
    assert result.output is None

def test_run_job_handles_source_with_bracketed_unicode_name(tmp_path, big_video):
    src = big_video.rename(big_video.with_name("Vídeo by miroxdd [DhCv5t-ovpf].mp4"))
    assert run_job(src, 300_000).status is JobStatus.DONE

def test_run_job_fails_cleanly_on_non_video(not_a_video):
    result = run_job(not_a_video, 20_000_000)
    assert result.status is JobStatus.FAILED
    assert result.output is None
    assert result.message

def test_run_job_retries_then_fails_when_output_stays_over_limit(
        big_video, monkeypatch):
    calls = []
    def fake_encode(src, dst, plan, on_progress=None):
        calls.append(plan.video_kbps)
        dst.write_bytes(b"x" * 500_000)
    monkeypatch.setattr("vidfit.job.encode", fake_encode)
    result = run_job(big_video, 300_000)
    assert len(calls) == 2 and calls[1] < calls[0]
    assert result.status is JobStatus.FAILED
    assert result.output is None
    assert list(big_video.parent.glob("* (*MB)*.mp4")) == []
```

A fixture `big_video` (nova em `conftest.py`): `testsrc2` 640x480, 30 fps,
5 s, sem `-b:v`, de modo a passar com folga dos 300 000 bytes usados nos
testes. Escopo de função — gerada uma vez por sessão e copiada para o
`tmp_path` de cada teste, já que estes renomeiam a origem e escrevem arquivos
ao lado dela.

- [ ] **Step 2: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_job.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar `vidfit/job.py`**

`run_job`: `probe` → se `src.stat().st_size <= limit_bytes`, devolve
`SKIPPED_ALREADY_SMALL` → `build_plan` → `encode` → se a saída passar do
limite, apaga e repete uma única vez com `fill=0.88`; se ainda passar, apaga e
devolve `FAILED`. `NotAVideo`, `BudgetTooSmall` e `EncodeFailed` viram
`FAILED` com `message` em português. Em qualquer `FAILED`, nenhum arquivo de
saída permanece.

`output_path_for`: sufixo `f" ({limit_bytes // 1_000_000}MB)"` antes de
`.mp4`; se existir, tenta `" 2"`, `" 3"`, … até achar um nome livre.

- [ ] **Step 4: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_job.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/job.py tests/
git commit -m "orchestrate probe, plan, encode and verification per file"
```

---

### Task 6: Janela com arrastar e soltar

Ao fim desta tarefa a janela abre, aceita arquivos e os lista — ainda sem
comprimir.

**Files:**
- Create: `vidfit/gui/__init__.py`, `vidfit/gui/main_window.py`, `vidfit/__main__.py`
- Test: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `ffmpeg_path.find_tool`, `FfmpegMissing`.
- Produces: `class MainWindow(QMainWindow)` com `queue: list[Path]`, `limit_bytes() -> int`, `add_files(paths: Iterable[Path]) -> None` e os widgets públicos `file_list: QListWidget`, `limit_spin: QSpinBox`, `compress_button: QPushButton`, `status_label: QLabel`; `main() -> int`.

- [ ] **Step 1: Escrever os testes que falham**

Com `QT_QPA_PLATFORM=offscreen` (fixar em `tests/conftest.py`) e `qtbot`:

```python
def test_window_accepts_dropped_files(qtbot, sample_video, not_a_video):
    w = MainWindow(); qtbot.addWidget(w)
    w.add_files([sample_video, not_a_video])
    assert w.queue == [sample_video, not_a_video]
    assert w.file_list.count() == 2

def test_window_ignores_directories_and_duplicates(qtbot, sample_video, tmp_path):
    w = MainWindow(); qtbot.addWidget(w)
    w.add_files([sample_video, tmp_path, sample_video])
    assert w.queue == [sample_video]

def test_limit_defaults_to_20_mb(qtbot):
    w = MainWindow(); qtbot.addWidget(w)
    assert w.limit_bytes() == 20_000_000

def test_limit_spinbox_changes_the_limit(qtbot):
    w = MainWindow(); qtbot.addWidget(w)
    w.limit_spin.setValue(8)
    assert w.limit_bytes() == 8_000_000

def test_window_reports_missing_ffmpeg_instead_of_crashing(qtbot, monkeypatch):
    monkeypatch.setattr("vidfit.gui.main_window.find_tool",
                        lambda *a, **k: (_ for _ in ()).throw(FfmpegMissing("ffmpeg")))
    w = MainWindow(); qtbot.addWidget(w)
    assert w.compress_button.isEnabled() is False
    assert "ffmpeg" in w.status_label.text()
```

- [ ] **Step 2: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_main_window.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar a janela**

`MainWindow` com `setAcceptDrops(True)`, `dragEnterEvent` aceitando
`mimeData().hasUrls()` e `dropEvent` encaminhando
`[Path(u.toLocalFile()) for u in urls]` para `add_files`. `add_files` descarta
diretórios e repetidos. Widgets: `file_list` (`QListWidget`), `limit_spin`
(`QSpinBox`, 1–500, sufixo `" MB"`, valor 20), `compress_button`
(`"Comprimir"`), `status_label`. Na construção, `find_tool` para ffmpeg e
ffprobe; em `FfmpegMissing`, desabilita o botão e escreve o aviso em
`status_label`. `vidfit/__main__.py` cria o `QApplication`, abre a janela e
devolve `app.exec()`.

- [ ] **Step 4: Rodar os testes e confirmar que passam**

Run: `uv run pytest tests/test_main_window.py -v`
Expected: PASS

- [ ] **Step 5: Conferir à mão**

Run: `uv run python -m vidfit`
Expected: a janela abre, arrastar um vídeo do gerenciador de arquivos o faz
aparecer na lista.

- [ ] **Step 6: Commit**

```bash
git add vidfit/gui/ vidfit/__main__.py tests/
git commit -m "add drag and drop window"
```

---

### Task 7: Fila em segundo plano e progresso

**Files:**
- Create: `vidfit/gui/worker.py`
- Modify: `vidfit/gui/main_window.py`
- Test: `tests/test_worker.py`, `tests/test_main_window.py`

**Interfaces:**
- Consumes: `job.run_job`, `job.JobResult`, `MainWindow.queue`, `MainWindow.limit_bytes`.
- Produces: `class CompressWorker(QObject)` com `run()` e os sinais `progress(int, float)`, `job_done(int, object)`, `all_done()`; e o sinal `finished()` acrescentado a `MainWindow`.

- [ ] **Step 1: Escrever os testes que falham**

```python
def test_worker_emits_progress_and_result_per_file(qtbot, big_video, sample_video):
    worker = CompressWorker([big_video, sample_video], 300_000)
    with qtbot.waitSignal(worker.all_done, timeout=120_000):
        with qtbot.captureExceptions() as exceptions:
            results = []
            worker.job_done.connect(lambda i, r: results.append((i, r)))
            worker.run()
    assert exceptions == []
    assert [i for i, _ in results] == [0, 1]
    assert results[0][1].status is JobStatus.DONE
    assert results[1][1].status is JobStatus.SKIPPED_ALREADY_SMALL

def test_worker_continues_after_a_failing_file(qtbot, not_a_video, big_video):
    worker = CompressWorker([not_a_video, big_video], 300_000)
    statuses = []
    worker.job_done.connect(lambda i, r: statuses.append(r.status))
    with qtbot.waitSignal(worker.all_done, timeout=120_000):
        worker.run()
    assert statuses == [JobStatus.FAILED, JobStatus.DONE]

def test_compress_button_updates_rows(qtbot, big_video):
    w = MainWindow(); qtbot.addWidget(w)
    w.add_files([big_video])
    with qtbot.waitSignal(w.finished, timeout=120_000):
        w.compress_button.click()
    assert "MB" in w.file_list.item(0).text()
    assert w.compress_button.isEnabled() is True
```

- [ ] **Step 2: Rodar os testes e confirmar que falham**

Run: `uv run pytest tests/test_worker.py -v`
Expected: FAIL com `ImportError`

- [ ] **Step 3: Implementar `CompressWorker` e ligá-lo à janela**

O worker percorre a fila chamando `run_job` com um `on_progress` que emite
`progress(index, fraction)`, emite `job_done(index, result)` por arquivo e
`all_done()` no fim; exceção inesperada em um arquivo vira um `JobResult`
`FAILED` e a fila continua. Na janela, `compress_button` move o worker para um
`QThread`, desabilita o botão e o spinbox enquanto roda, atualiza o texto de
cada linha com percentual, tamanho final ou motivo da falha, e emite o sinal
`finished` da janela ao receber `all_done`.

- [ ] **Step 4: Rodar os testes e confirmar que passam**

Run: `uv run pytest -v`
Expected: PASS (toda a suíte)

- [ ] **Step 5: Conferir à mão com os arquivos reais**

Run: `uv run python -m vidfit`, arrastar
`/media/lucas/HD_Arquivos/DOWNLOADS/Video by linaalves [DhBjmTABaZ-].mp4` e
mais um, limite 20 MB.
Expected: a janela segue respondendo durante a codificação; as duas saídas
ficam abaixo de 20 MB.

- [ ] **Step 6: Commit**

```bash
git add vidfit/gui/ tests/
git commit -m "run the queue in a worker thread with progress"
```

---

### Task 8: Empacotamento para Linux e Windows

**Files:**
- Create: `tools/fetch_ffmpeg.py`, `vidfit.spec`, `tools/build.sh`, `tools/build.ps1`, `README.md`
- Test: verificação manual (os artefatos são por sistema)

**Interfaces:**
- Consumes: `ffmpeg_path.find_tool` (lê `sys._MEIPASS` no executável empacotado).
- Produces: `dist/vidfit` (Linux) e `dist/vidfit.exe` (Windows).

- [ ] **Step 1: Escrever o script que baixa o ffmpeg estático**

`tools/fetch_ffmpeg.py` baixa a build estática do sistema atual para
`vendor/<linux|win32>/` (johnvansickle.com no Linux, gyan.dev no Windows),
confere o SHA-256 contra uma constante no próprio script e extrai só `ffmpeg`
e `ffprobe`. Essas builds são GPL — anotar isso no `README.md`.

- [ ] **Step 2: Escrever o `vidfit.spec` do PyInstaller**

Um executável único, sem console (`console=False`), com
`binaries=[(str(p), ".") for p in Path("vendor")/PLATFORM).iterdir()]`.

- [ ] **Step 3: Construir no Linux e verificar**

Run: `uv run python tools/fetch_ffmpeg.py && uv run pyinstaller vidfit.spec && ./dist/vidfit`
Expected: a janela abre em uma máquina sem ffmpeg no PATH (conferir com
`env -i ./dist/vidfit`), aceita um arquivo arrastado e o comprime.

- [ ] **Step 4: Construir no Windows e verificar**

Run (no Windows): `py tools\fetch_ffmpeg.py; pyinstaller vidfit.spec; .\dist\vidfit.exe`
Expected: a janela abre sem console piscando, arrastar e soltar funciona, a
saída fica abaixo do limite.

- [ ] **Step 5: Escrever o `README.md`**

Como rodar do código, como construir em cada sistema, a nota de licença do
ffmpeg e o aviso de que o `.exe` precisa ser construído no Windows.

- [ ] **Step 6: Commit**

```bash
git add tools/ vidfit.spec README.md
git commit -m "package single-file builds for linux and windows"
```
