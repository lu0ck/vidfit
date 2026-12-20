# VidFit — baixar vídeo por link Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a link field + "Baixar" button to VidFit that downloads a video (YouTube, Instagram, Reddit, Facebook, etc., via `yt-dlp`), and automatically compresses it with the existing pipeline if the result is over the configured limit — reusing the app's existing compression code and UI conventions as-is.

**Architecture:** `yt-dlp` is added as a plain Python dependency (no vendored binary, unlike `ffmpeg`), driven through its `YoutubeDL` API from a new `DownloadWorker`, structurally parallel to the existing `CompressWorker` but entirely separate — the drag-and-drop + "Comprimir" flow is untouched. A download always finishes by handing its output straight to the existing `vidfit.job.run_job`, so "is it already small enough" and "compress it" logic is never duplicated. Two new settings (download folder, use-Firefox-cookies) persist via Qt's `QSettings`, injected everywhere as an object so tests never touch the user's real settings store.

**Tech Stack:** Same as the base app (Python 3.12+, PySide6, pytest/pytest-qt), plus `yt-dlp` as a new runtime dependency.

**Spec:** [docs/superpowers/specs/2026-12-19-download-por-link.md](../specs/2026-12-19-download-por-link.md) (and the base [2026-12-19-compressor-video.md](../specs/2026-12-19-compressor-video.md) it extends)

## Global Constraints

- Download sempre em MP4, remuxado pelo `ffmpeg` que o app já traz embutido (`vidfit.ffmpeg_path.ffmpeg()`), nunca um `ffmpeg` do sistema à parte.
- Pasta de download padrão: a pasta "Downloads" do sistema operacional (`QStandardPaths.StandardLocation.DownloadLocation`), configurável e persistida.
- Cookies do Firefox: checkbox, **ligado por padrão**, persistido.
- Só uma operação de cada vez: baixar e comprimir um lote arrastado nunca rodam simultaneamente; os botões "Baixar" e "Comprimir" ficam desabilitados enquanto qualquer um dos dois workers estiver ativo.
- `yt-dlp` é dependência Python do projeto, não um binário baixado/vendorizado.
- Nunca deixar arquivo parcial (`.part`/`.ytdl`) na pasta de destino após um download cancelado ou que falhou.
- Fechar a janela durante um download cancela ele, do mesmo jeito que já cancela uma compressão em andamento.
- Qualidade do download: sempre a melhor disponível (sem opção de escolha na v1).
- Um link por vez (sem playlists), sem escolha de navegador além do Firefox, sem histórico de downloads — tudo isso fora de escopo (ver spec).

## Review Focus

- **Link de um site que o `yt-dlp` não suporta** (ou não reconhece a URL): o erro do `yt-dlp` deve virar uma falha clara na lista (vermelho), nunca travar o app ou aparecer como uma exceção não tratada.
- **Vídeo que exige login e o checkbox de cookies está desligado, ou o Firefox/perfil não existe nesta máquina**: deve falhar com uma mensagem que deixe claro que faltou autenticação — nunca baixar silenciosamente uma versão incompleta/errada, nunca fingir que funcionou sem os cookies quando o checkbox diz que devia usá-los.
- **Campo de link vazio ou texto que não é uma URL**: o botão "Baixar" não deve iniciar um worker nem travar — falha imediata e visível, sem round-trip de rede.
- **Pasta de download configurada não existe mais (apagada, disco desmontado) ou sem permissão de escrita**: falha clara na lista, não um crash nem um traceback no console.
- **Cancelamento no meio do download** (clique em fechar a janela): nenhum arquivo `.part`/`.ytdl`/parcial sobrevive na pasta de destino depois — e se o cancelamento chegar durante a mesclagem final de vídeo+áudio pelo `ffmpeg` (rápida, não interrompível de fora), o arquivo resultante é descartado em seguida em vez de aparecer como baixado com sucesso.

---

### Task 1: Configurações persistidas (pasta de download + cookies)

**Files:**
- Create: `vidfit/settings.py`
- Test: `tests/test_settings.py`
- Modify: `pyproject.toml` (add `yt-dlp` dependency)

**Interfaces:**
- Produces: `default_download_dir() -> Path`; `AppSettings` class with `__init__(self, backing: QSettings)`, properties `download_dir: Path` (get/set) and `use_firefox_cookies: bool` (get/set, default `True`). Consumed by Tasks 3 (default dir when none chosen), 5 (settings dialog reads/writes it), 6 (`MainWindow` constructs one `AppSettings(QSettings("VidFit", "VidFit"))` and passes it to the dialog and to the download pipeline).

- [ ] **Step 1: Write the failing tests**

```python
def test_default_download_dir_is_a_real_existing_directory():
    assert default_download_dir().is_dir()

def test_app_settings_defaults_before_anything_is_saved(tmp_path):
    backing = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    assert settings.download_dir == default_download_dir()
    assert settings.use_firefox_cookies is True

def test_app_settings_persists_across_instances(tmp_path):
    path = str(tmp_path / "settings.ini")
    AppSettings(QSettings(path, QSettings.Format.IniFormat)).download_dir = tmp_path
    AppSettings(QSettings(path, QSettings.Format.IniFormat)).use_firefox_cookies = False

    reloaded = AppSettings(QSettings(path, QSettings.Format.IniFormat))
    assert reloaded.download_dir == tmp_path
    assert reloaded.use_firefox_cookies is False
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_settings.py -v`
Expected: FAIL with "cannot import name 'AppSettings'" (or `default_download_dir`)

- [ ] **Step 3: Implement `vidfit/settings.py`**

`default_download_dir()` tries `QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)`; if that comes back empty, falls back to `Path.home() / "Downloads"`, creating it if missing so the "is a real existing directory" contract always holds. `AppSettings` stores the `QSettings` instance it's given (never constructs its own — tests and the real app both inject one) and reads/writes two keys, converting `download_dir` to/from `str` for storage and back to `Path`, and `use_firefox_cookies` to/from a real `bool` (`QSettings` round-trips booleans as strings on the `IniFormat` backend, so compare against `"true"`/`True` consistently rather than relying on truthiness of the stored value).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_settings.py -v`
Expected: PASS

- [ ] **Step 5: Add the `yt-dlp` dependency and commit**

Add `"yt-dlp>=2024.1"` to `dependencies` in `pyproject.toml`, run `uv sync`.

```bash
git add vidfit/settings.py tests/test_settings.py pyproject.toml uv.lock
git commit -m "add persisted settings: download folder, Firefox cookies toggle"
```

---

### Task 2: Download core

**Files:**
- Create: `vidfit/download.py`
- Test: `tests/test_download.py`

**Interfaces:**
- Consumes: `vidfit.ffmpeg_path.ffmpeg()` (Task-1-independent, already exists).
- Produces: `DownloadFailed(Exception)` (message only, like `EncodeFailed`); `download(url: str, dest_dir: Path, *, use_cookies: bool, on_progress: Callable[[float], None] | None = None, cancel_check: Callable[[], bool] | None = None) -> Path`, returning the path of the downloaded (and already remuxed-to-mp4) file. Consumed by Task 3.

- [ ] **Step 1: Write the failing tests**

Monkeypatch `vidfit.download.yt_dlp.YoutubeDL` with a fake class (no real network): its `download([url])` writes a small file into `dest_dir` (named however the fake wants) and calls each registered progress hook with synthetic dicts (`{"status": "downloading", "downloaded_bytes": 50, "total_bytes": 100}` then `{"status": "finished"}`), so the tests pin the *wiring*, not `yt-dlp` itself.

```python
def test_download_returns_the_produced_file_path(monkeypatch, tmp_path):
    # fake YoutubeDL that writes dest_dir / "video.mp4" and reports finishing
    ...
    result = download("https://example.com/x", tmp_path, use_cookies=False)
    assert result == tmp_path / "video.mp4"

def test_download_reports_progress(monkeypatch, tmp_path):
    # fake hook sequence: downloading 50/100, downloading 100/100, finished
    progress_values = []
    download("https://example.com/x", tmp_path, use_cookies=False, on_progress=progress_values.append)
    assert progress_values[-1] == 1.0

def test_download_passes_firefox_cookies_option_when_requested(monkeypatch, tmp_path):
    captured_opts = {}
    # fake YoutubeDL.__init__ captures the opts dict it was constructed with
    download("https://example.com/x", tmp_path, use_cookies=True)
    assert captured_opts["cookiesfrombrowser"] == ("firefox",)

def test_download_omits_cookies_option_when_not_requested(monkeypatch, tmp_path):
    captured_opts = {}
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert "cookiesfrombrowser" not in captured_opts

def test_download_points_yt_dlp_at_the_bundled_ffmpeg(monkeypatch, tmp_path):
    captured_opts = {}
    download("https://example.com/x", tmp_path, use_cookies=False)
    assert captured_opts["ffmpeg_location"] == str(ffmpeg())

def test_download_wraps_any_yt_dlp_error_as_download_failed(monkeypatch, tmp_path):
    # fake YoutubeDL.download raises a plain Exception (unsupported URL, etc.)
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False)

def test_download_cancelled_mid_transfer_raises_and_leaves_no_partial_file(monkeypatch, tmp_path):
    # fake YoutubeDL writes dest_dir / "video.mp4.part" before the first hook call
    with pytest.raises(DownloadFailed):
        download("https://example.com/x", tmp_path, use_cookies=False, cancel_check=lambda: True)
    assert list(tmp_path.glob("*.part")) == []
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_download.py -v`
Expected: FAIL with "No module named 'vidfit.download'"

- [ ] **Step 3: Implement `vidfit/download.py`**

`download()` builds a `yt_dlp.YoutubeDL` options dict: `format="bv*+ba/b"`, `merge_output_format="mp4"`, `outtmpl=str(dest_dir / "%(title)s.%(ext)s")`, `ffmpeg_location=str(ffmpeg())`, `quiet=True`, `noprogress=True`, `progress_hooks=[hook]`; adds `cookiesfrombrowser=("firefox",)` only when `use_cookies` is true. The hook converts `downloaded_bytes/total_bytes` into a 0–1 fraction for `on_progress`, and — when `cancel_check` is given and returns true — raises a small internal exception (e.g. `_Cancelled`) to abort `YoutubeDL.download()` from inside the hook (this is `yt-dlp`'s documented way to stop a download early). The whole `YoutubeDL(...).download([url])` call is wrapped in `try/except Exception as exc: raise DownloadFailed(str(exc)) from exc`, with a `finally` (or an `except` arm for the cancellation case specifically) that globs `dest_dir` for `*.part` and `*.ytdl` files left by this call and deletes them. On success, returns the `Path` yt-dlp reports as the final merged file (via the hook's `"finished"` info dict, or `ydl.prepare_filename(info)` from the dict `extract_info` / `download` returns — use whichever `yt-dlp` API gives the real post-merge filename, since the pre-merge `info` dict's extension can differ from the final muxed container).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_download.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/download.py tests/test_download.py
git commit -m "add download() wrapping yt-dlp: progress, cookies, cancel, cleanup"
```

---

### Task 3: Download → compress orchestration

**Files:**
- Create: `vidfit/download_job.py`
- Test: `tests/test_download_job.py`

**Interfaces:**
- Consumes: `vidfit.download.download`, `vidfit.download.DownloadFailed` (Task 2); `vidfit.job.run_job`, `vidfit.job.JobStatus` (existing).
- Produces: `DownloadJobResult` frozen dataclass (`status: JobStatus`, `url: str`, `output: Path | None`, `size_bytes: int | None`, `message: str`); `run_download_job(url: str, dest_dir: Path, limit_bytes: int, *, use_cookies: bool, on_progress: Callable[[float], None] | None = None, on_process: Callable[[object], None] | None = None, cancel_check: Callable[[], bool] | None = None) -> DownloadJobResult`. Consumed by Task 4.

- [ ] **Step 1: Write the failing tests**

```python
def test_run_download_job_reports_failed_when_download_itself_fails(monkeypatch, tmp_path):
    monkeypatch.setattr("vidfit.download_job.download", lambda *a, **k: (_ for _ in ()).throw(DownloadFailed("link inválido")))
    result = run_download_job("bad-url", tmp_path, 20_000_000, use_cookies=False)
    assert result.status is JobStatus.FAILED
    assert result.output is None

def test_run_download_job_reports_done_without_compressing_when_already_small(monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr("vidfit.download_job.download", lambda *a, **k: sample_video)
    result = run_download_job("https://example.com/x", tmp_path, 20_000_000, use_cookies=False)
    assert result.status is JobStatus.SKIPPED_ALREADY_SMALL
    assert result.output == sample_video
    assert result.size_bytes == sample_video.stat().st_size

def test_run_download_job_compresses_when_the_download_is_over_the_limit(monkeypatch, big_video, tmp_path):
    monkeypatch.setattr("vidfit.download_job.download", lambda *a, **k: big_video)
    result = run_download_job("https://example.com/x", tmp_path, 1_000_000, use_cookies=False)
    assert result.status is JobStatus.DONE
    assert result.size_bytes <= 1_000_000

def test_run_download_job_forwards_progress_across_both_phases(monkeypatch, big_video, tmp_path):
    seen = []
    def fake_download(url, dest, *, use_cookies, on_progress=None, cancel_check=None):
        if on_progress:
            on_progress(1.0)
        return big_video
    monkeypatch.setattr("vidfit.download_job.download", fake_download)
    run_download_job("https://example.com/x", tmp_path, 1_000_000, use_cookies=False, on_progress=seen.append)
    assert seen[0] == pytest.approx(0.5)  # end of the download phase, start of compression
    assert seen[-1] == 1.0
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_download_job.py -v`
Expected: FAIL with "No module named 'vidfit.download_job'"

- [ ] **Step 3: Implement `vidfit/download_job.py`**

`run_download_job` calls `download(url, dest_dir, use_cookies=use_cookies, on_progress=lambda f: on_progress(f * 0.5) if on_progress else None, cancel_check=cancel_check)` inside a `try/except DownloadFailed as exc: return DownloadJobResult(JobStatus.FAILED, url, None, None, str(exc))`. On success, calls `run_job(downloaded_path, limit_bytes, on_progress=lambda f: on_progress(0.5 + f * 0.5) if on_progress else None, on_process=on_process)`, then builds the `DownloadJobResult`: when `result.status is JobStatus.SKIPPED_ALREADY_SMALL`, `output=downloaded_path` and `size_bytes=downloaded_path.stat().st_size` (since `run_job` itself reports `output=None` for a skip — there was never a *new* file — but here the download itself *is* the file to report); otherwise pass `result.output` and `result.size_bytes` straight through.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_download_job.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/download_job.py tests/test_download_job.py
git commit -m "add run_download_job: download then compress-if-needed, one pipeline"
```

---

### Task 4: DownloadWorker (background thread)

**Files:**
- Create: `vidfit/gui/download_worker.py`
- Test: `tests/test_download_worker.py`

**Interfaces:**
- Consumes: `vidfit.download_job.run_download_job`, `DownloadJobResult` (Task 3).
- Produces: `DownloadWorker(QObject)` with `__init__(self, url: str, dest_dir: Path, limit_bytes: int, *, use_cookies: bool)`, signals `progress(float)`, `done(object)` (a `DownloadJobResult`), `all_done()`; method `cancel()`. Consumed by Task 6.

- [ ] **Step 1: Write the failing tests**

Mirror `tests/test_worker.py`'s existing `CompressWorker` tests structurally.

```python
def test_download_worker_emits_progress_and_result(qtbot, monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", lambda *a, **k: DownloadJobResult(JobStatus.DONE, "u", sample_video, 1, "ok"))
    worker = DownloadWorker("https://x", tmp_path, 20_000_000, use_cookies=False)
    with qtbot.waitSignal(worker.done, timeout=5_000) as blocker:
        worker.run()
    assert blocker.args[0].status is JobStatus.DONE

def test_download_worker_cancel_sets_cancel_check_true(monkeypatch, tmp_path):
    captured = {}
    def fake_run_download_job(url, dest, limit, *, use_cookies, on_progress=None, on_process=None, cancel_check=None):
        captured["cancel_check"] = cancel_check
        return DownloadJobResult(JobStatus.FAILED, url, None, None, "cancelado")
    monkeypatch.setattr("vidfit.gui.download_worker.run_download_job", fake_run_download_job)
    worker = DownloadWorker("https://x", tmp_path, 20_000_000, use_cookies=False)
    worker.cancel()
    worker.run()
    assert captured["cancel_check"]() is True
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_download_worker.py -v`
Expected: FAIL with "No module named 'vidfit.gui.download_worker'"

- [ ] **Step 3: Implement `vidfit/gui/download_worker.py`**

Structurally parallel to `CompressWorker` (`vidfit/gui/worker.py`): `run()` calls `run_download_job(...)` with `on_progress=self.progress.emit`, `on_process=self._track_process` (same `_current_process`/`.terminate()` pattern, for the compression phase's ffmpeg subprocess), and `cancel_check=lambda: self._cancel_requested`; emits `done` with the result, then `all_done`. `cancel()` sets `self._cancel_requested = True` and terminates `self._current_process` if the compression phase has already started (same reasoning as `CompressWorker.cancel()` — during the download phase itself, `cancel_check` is what stops it; there is no process to terminate yet).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_download_worker.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/gui/download_worker.py tests/test_download_worker.py
git commit -m "add DownloadWorker: runs a download+compress job off the GUI thread"
```

---

### Task 5: Settings dialog

**Files:**
- Create: `vidfit/gui/settings_dialog.py`
- Test: `tests/test_settings_dialog.py`

**Interfaces:**
- Consumes: `vidfit.settings.AppSettings` (Task 1).
- Produces: `SettingsDialog(QDialog)` with `__init__(self, settings: AppSettings, parent=None)`; widgets `folder_label` (shows the current `download_dir`), `choose_folder_button`, `cookies_checkbox`; changes write straight through to the injected `AppSettings` (no separate "Salvar"/"Cancelar" — every change is immediately persisted, so there's nothing to lose by closing the dialog any way). Consumed by Task 6.

- [ ] **Step 1: Write the failing tests**

```python
def test_dialog_shows_the_current_download_dir(qtbot, tmp_path):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    settings.download_dir = tmp_path
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert str(tmp_path) in dialog.folder_label.text()

def test_cookies_checkbox_reflects_and_updates_the_setting(qtbot, tmp_path):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    assert dialog.cookies_checkbox.isChecked() is True
    dialog.cookies_checkbox.setChecked(False)
    assert settings.use_firefox_cookies is False

def test_choosing_a_folder_updates_the_setting(qtbot, tmp_path, monkeypatch):
    backing = QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat)
    settings = AppSettings(backing)
    dialog = SettingsDialog(settings)
    qtbot.addWidget(dialog)
    new_dir = tmp_path / "outra_pasta"
    new_dir.mkdir()
    monkeypatch.setattr(
        "vidfit.gui.settings_dialog.QFileDialog.getExistingDirectory",
        lambda *a, **k: str(new_dir),
    )
    dialog.choose_folder_button.click()
    assert settings.download_dir == new_dir
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_settings_dialog.py -v`
Expected: FAIL with "No module named 'vidfit.gui.settings_dialog'"

- [ ] **Step 3: Implement `vidfit/gui/settings_dialog.py`**

A small `QDialog`: a `QLabel` showing the current folder, a button that opens `QFileDialog.getExistingDirectory(self, ..., str(settings.download_dir))` and, if a folder was chosen (non-empty string), sets `settings.download_dir = Path(chosen)` and updates the label; a `QCheckBox` initialized from `settings.use_firefox_cookies`, whose `toggled` signal writes straight to `settings.use_firefox_cookies`. Reuse the main window's `STYLESHEET` for visual consistency (import it from `vidfit.gui.main_window` rather than redefining it).

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_settings_dialog.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/gui/settings_dialog.py tests/test_settings_dialog.py
git commit -m "add settings dialog: download folder picker, cookies checkbox"
```

---

### Task 6: MainWindow integration

**Files:**
- Modify: `vidfit/gui/main_window.py`
- Modify: `tests/test_main_window.py`

**Interfaces:**
- Consumes: `vidfit.gui.download_worker.DownloadWorker`, `vidfit.download_job.DownloadJobResult` (Task 4); `vidfit.settings.AppSettings` (Task 1); `vidfit.gui.settings_dialog.SettingsDialog` (Task 5).
- Produces: `MainWindow.link_input` (a `QLineEdit`), `MainWindow.download_button`, `MainWindow.settings_button`, `MainWindow.settings: AppSettings`. No change to any existing public name (`queue`, `file_list`, `limit_spin`, `compress_button`, `status_label`, `finished` signal) — this task only adds to `MainWindow`, per the spec's "não mexe no fluxo de arrastar-e-soltar que já existe".

- [ ] **Step 1: Write the failing tests**

Add to `tests/test_main_window.py` (construct `MainWindow` with an injected, tmp-backed `AppSettings` the same way existing tests construct it — add a fixture or a constructor parameter, whichever keeps every existing `MainWindow()` call in the file working unchanged: default to a real `QSettings` only when none is given).

```python
def test_download_button_disabled_while_compress_is_running(qtbot, big_video):
    w = MainWindow()
    qtbot.addWidget(w)
    w.add_files([big_video])
    w.compress_button.click()
    assert w.download_button.isEnabled() is False

def test_compress_button_disabled_while_download_is_running(qtbot, monkeypatch, tmp_path):
    def fake_run(self):
        # never finishes on its own in this test; cancelled by the window closing
        import time
        while not self._cancel_requested:
            time.sleep(0.01)
        self.all_done.emit()
    monkeypatch.setattr("vidfit.gui.download_worker.DownloadWorker.run", fake_run)
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    w.download_button.click()
    assert w.compress_button.isEnabled() is False
    w.close()  # cancels the download so the test doesn't hang

def test_a_successful_download_appears_in_the_file_list(qtbot, monkeypatch, sample_video, tmp_path):
    monkeypatch.setattr(
        "vidfit.gui.download_worker.run_download_job",
        lambda *a, **k: DownloadJobResult(JobStatus.SKIPPED_ALREADY_SMALL, "u", sample_video, sample_video.stat().st_size, "baixado"),
    )
    w = MainWindow()
    qtbot.addWidget(w)
    w.link_input.setText("https://example.com/x")
    with qtbot.waitSignal(w.finished, timeout=5_000):
        w.download_button.click()
    assert sample_video.name in w.file_list.item(w.file_list.count() - 1).text()

def test_empty_link_does_not_start_a_download(qtbot):
    w = MainWindow()
    qtbot.addWidget(w)
    w.download_button.click()
    assert w._busy is False

def test_settings_button_opens_the_settings_dialog(qtbot, monkeypatch):
    opened = []
    monkeypatch.setattr("vidfit.gui.main_window.SettingsDialog.exec", lambda self: opened.append(True))
    w = MainWindow()
    qtbot.addWidget(w)
    w.settings_button.click()
    assert opened == [True]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_main_window.py -v`
Expected: FAIL with `AttributeError` on `w.download_button` (and friends)

- [ ] **Step 3: Implement the `MainWindow` changes**

- Constructor takes an optional `settings: AppSettings | None = None`, defaulting to `AppSettings(QSettings("VidFit", "VidFit"))` when not given (so tests that don't care can keep calling `MainWindow()` unchanged, and tests that do care inject a tmp-backed one).
- A `QLineEdit` (`link_input`, placeholder "Cole o link aqui") + `QPushButton("Baixar")` (`download_button`) row, and a small `QPushButton("⚙")` (`settings_button`) opening `SettingsDialog(self.settings, self)`.
- `_start_download()`: mirrors `_start_compress()`'s guard/thread-setup shape, but keyed on `self.link_input.text().strip()` being non-empty rather than a pending-files list; on empty text, do nothing (no `finished` emission needed — nothing was ever "running"). Appends a new `file_list` row immediately (so the user sees it start), tracked by its index; progress updates that row's text; on `done`, apply the same ✓/–/✗ coloring as `_on_job_done` (factor the coloring logic out of `_on_job_done` into a small shared helper both paths call, rather than duplicating the three-way if/elif) and, on success, append the resulting `Path` to `self.queue` at that same index so a later "Comprimir" click can't double-process it (mirroring how dragged files already work via `_done_indices`).
- A single shared "busy" concept: reuse `self._busy` for both — `_start_compress` and `_start_download` each check it, and each one's "all done" handler clears it (so the other button comes back regardless of which path was running). `closeEvent` cancels whichever of `self._worker`/`self._download_worker` is currently set.

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/test_main_window.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add vidfit/gui/main_window.py tests/test_main_window.py
git commit -m "wire link download into MainWindow: shared busy state, same row styling"
```

---

### Task 7: Packaging and CI

**Files:**
- Modify: `vidfit.spec`
- Modify: `.github/workflows/release.yml`
- Modify: `README.md`

- [ ] **Step 1: Add `yt-dlp`'s extractors to the PyInstaller build**

In `vidfit.spec`, add `collect_submodules("yt_dlp")` (via `from PyInstaller.utils.hooks import collect_submodules`) to `hiddenimports`, so PyInstaller's static analysis — which can't see `yt-dlp`'s hundreds of per-site extractor modules — bundles all of them.

- [ ] **Step 2: Verify the local build still produces a working executable**

Run: `uv run pyinstaller vidfit.spec --noconfirm` then launch `dist/vidfit` (offscreen) and confirm it opens without an import error, same as after the glibc fix.
Expected: window opens; no `ModuleNotFoundError` for any `yt_dlp.extractor.*` module.

- [ ] **Step 3: Add a real-download sanity check to the `build` job**

In `.github/workflows/release.yml`'s `build` job, after the existing ffmpeg sanity-check step, add one that runs the *packaged* executable against a short, stable, public test video (e.g. YouTube's own `jNQXAC9IVRw`, "Me at the zoo" — 19 seconds) with `use_cookies=False`, into a temp directory, and asserts a file was produced — the same "test the real artifact, not just the source" principle the ffmpeg/glibc incident taught. If CI network access to the video's host is unreliable, fall back to asserting the executable at least reaches `yt-dlp` cleanly on a deliberately-invalid URL and reports a graceful failure (exit non-zero or caught exception) rather than crashing — pick whichever the builder can make reliable in CI; a flaky network-dependent release gate is worse than a narrower but reliable one.

- [ ] **Step 4: Update the README**

Add a short section describing the link-download feature (what sites, the cookies checkbox, the settings dialog, where downloads land by default) next to the existing drag-and-drop description. Mention the `yt-dlp` dependency alongside the existing GPL/`ffmpeg` note (`yt-dlp` is Unlicense/public-domain — no extra attribution obligation, but worth a one-line mention of what the app now bundles).

- [ ] **Step 5: Commit**

```bash
git add vidfit.spec .github/workflows/release.yml README.md
git commit -m "bundle yt-dlp's extractors in the build; CI-test a real download"
```

---

## Final checks (after Task 7)

- [ ] Full suite green: `QT_QPA_PLATFORM=offscreen uv run pytest -v`
- [ ] Manually paste a real link (a short public YouTube video) into the running app from source and confirm: it downloads, shows progress, lands in the configured folder, and — tested with a small `limit_spin` value — gets compressed automatically with the row turning green and the summary line updating.
- [ ] Manually confirm cancel-mid-download (close the window while downloading) leaves no `.part`/`.ytdl` file behind in the download folder.
