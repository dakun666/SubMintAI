# SubMintAI

English · [简体中文](README.zh-CN.md)

SubMintAI is a lightweight, open-source tool for video creators and translators. Generate original, translated or bilingual subtitles for local videos.

Drop in a video or folder, choose the output, and start. SubMintAI checks for matching sidecars, then embedded text tracks. It reuses their timing and runs Whisper locally only when transcription is needed.

[Download v0.2.0](https://github.com/dakun666/SubMintAI/releases/tag/v0.2.0) · [Quick start](#quick-start) · [Glossaries](#glossaries) · [Command line](#command-line) · [Agent Skill](#agent-skill) · [Report an issue](https://github.com/dakun666/SubMintAI/issues) · [Apache-2.0](LICENSE)

Export SRT or ASS files, or add a switchable subtitle track to a new MKV. For translation and proofreading, choose an AI CLI and model. A [glossary](#glossaries) keeps names and terminology consistent across videos and can [add languages](#add-a-translation-language) beyond Chinese and English.

Available on Windows, macOS and Linux through the desktop app, [command line](#command-line) or [Agent Skill](#agent-skill).

| Feature | Tools |
| --- | --- |
| Embedded text subtitle detection and extraction | ffprobe and FFmpeg |
| Local speech recognition | Whisper and FFmpeg |
| GPU acceleration | NVIDIA CUDA and cuDNN, AMD Vulkan, or Apple Metal |
| Multilingual subtitle translation | Any of the [six AI CLIs](#translation-and-proofreading) |
| Automatic proofreading | The same [AI CLI and model](#translation-and-proofreading) as translation |
| Embedding subtitles in MKV | FFmpeg |

## Quick start

### 1. Install and launch

For the desktop app, download the file for your computer from [v0.2.0](https://github.com/dakun666/SubMintAI/releases/tag/v0.2.0). Compare its SHA-256 hash with `SHA256SUMS` before opening it.

| Platform | Download | Install once | Launch the desktop app |
| --- | --- | --- | --- |
| Windows x64 | `SubMintAI-0.2.0-windows-x64.exe` | Run the Inno Setup installer and choose a writable folder. | Open **SubMintAI** from the Start menu. |
| macOS, Apple silicon | `SubMintAI-0.2.0-macos-arm64.dmg` | Open the DMG and drag **SubMintAI** into **Applications**. | Open the app and confirm the first-run download. |
| macOS, Intel | `SubMintAI-0.2.0-macos-x64.dmg` | Open the DMG and drag **SubMintAI** into **Applications**. | Open the app and confirm the first-run download. |
| Linux x86-64 | `SubMintAI-0.2.0-linux-x86_64.tar.gz` | Extract to a writable folder, enter `SubMintAI-0.2.0`, and run `bash install.sh`. | Run `.submint/bin/submint gui`. |

**Installation needs internet access.** On Windows the installer downloads dependencies to the selected folder (default `%LOCALAPPDATA%\Programs\SubMintAI`). On macOS the first launch downloads dependencies to `~/Library/Application Support/SubMintAI/0.2.0`. Use that folder for terminal commands. If setup fails, check `install.log` there.

SubMintAI creates a private `.submint` environment. It uses a compatible native Python 3.10–3.12 when available. Otherwise, it uses `uv` to fetch Python 3.11, downloading and verifying `uv` first if needed. On macOS and Linux, this fallback needs `curl`, `tar`, and `sha256sum` or `shasum`. Keep a separate installation for each platform and architecture.

**Source and headless installs.** From a source checkout, run `.\install.cmd` in Windows PowerShell or `bash install.sh` on macOS/Linux. For the [CLI](#command-line) without Qt, add `--cli-only` to the source install command or run `bash install.sh --cli-only` in the extracted Linux release. Rerun without that flag to add the desktop app, then [activate the environment](#command-line) and run `submint gui`.

On first launch, **Quick setup** shows two items.

1. **Media tools** extract audio and embedded text subtitles and create MKV files. If the tools are ready, the app shows their location. Windows x64 users can click **Install**. On macOS or Linux, follow the local installation hint, then select **Recheck**.
2. **Local speech model** turns audio into subtitles. Click **Download small**, choose a local folder, or select a previous download. Select **Use and finish** after validation. The default output folder is beside each video.

If you have an external SRT or ASS file and want sidecar output, click **Skip for now**. You can reopen **Settings → Quick setup** at any time. If a job needs an extra component, set it up and select **Use and start** to continue your batch. Downloads require your action.

Open **Settings** at the top of the window to change the interface language, check dependencies, or [install the CLI and Skill](#agent-skill). The interface follows the system by default, using Simplified Chinese on Chinese systems and English elsewhere. You can select 简体中文 or English independently of the subtitle language.

Use **Settings → Dependencies** to review startup checks, open setup guides, and run the checks again. Restart the app after changing the system `PATH`.

- Audio extraction, embedded subtitles and MKV output require FFmpeg and ffprobe. An external subtitle file can be exported as a sidecar without these tools.
- SubMintAI detects GPU vendors and recommends a [speech model and runtime](#choose-a-speech-engine). You can also run `submint doctor` to see `gpus`, `recommendations`, and dependency checks.
- The AI CLI check looks for the command only. It cannot verify sign-in, model access, or quota. If the selected CLI is missing, you can still export source subtitles, reuse cached results, or use a phrase table that covers every cue.

#### FFmpeg

If **Dependencies** shows FFmpeg as ready, skip the download. On Windows x64, you can install FFmpeg directly from **Dependencies**. SubMintAI downloads the Essentials ZIP from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), a Windows build provider listed on the [FFmpeg download page](https://ffmpeg.org/download.html). It verifies the SHA-256 checksum, installs the tools in the project's `.submint/ffmpeg/` folder, and automatically rechecks the environment. This folder takes priority without changing your system `PATH`.

The download is about 119 MB. Allow 400 MB of free space. Repairs keep the previous project copy in `.submint/ffmpeg-backup-<timestamp>/`.

For a manual installation, add the complete FFmpeg installation to `PATH`. On Windows, use the extracted build’s `bin` folder. On macOS with Homebrew, run `brew install ffmpeg`. On Linux, use your distribution’s package manager, such as `apt install ffmpeg` on Debian or Ubuntu. Restart SubMintAI and check **Dependencies**.

#### Choose a speech engine

Open **Dependencies** to review the detected hardware. **Download model** marks the recommended model families. A machine with both NVIDIA and AMD graphics can show both recommendations. Your model choice selects the engine. The app does not split a transcription across GPUs.

| Hardware | Example model | Engine and acceleration |
| --- | --- | --- |
| NVIDIA on Windows or Linux | `small` | faster-whisper with CTranslate2 and [CUDA](#optional-nvidia-gpu-libraries) |
| AMD on Windows x64 or Linux x86-64 | `ggml-small` | whisper.cpp with [Vulkan](#build-whispercpp) |
| Apple silicon (M series) | `ggml-small` | whisper.cpp with [Metal](#build-whispercpp) |
| Intel Mac or no supported GPU | `small` | faster-whisper on CPU |

**CLI ready** confirms the command works. To see which backend actually ran, check the **Transcribe** step during a fresh job. CTranslate2 uses the CPU when CUDA is unavailable. A working whisper.cpp installation can retry on CPU after a recognized GPU initialization error. A missing `whisper-cli` still requires installation or a switch to a CTranslate2 model.

#### Build whisper.cpp

If you already have a compatible `whisper-cli` on `PATH`, choose **Recheck** and skip the build. For acceleration, that binary must include the corresponding Vulkan or Metal backend. Otherwise, install CMake 3.24 or newer, allow at least 2 GB of free space, and prepare the tools below.

| Platform | Build prerequisites |
| --- | --- |
| Windows x64 | Visual Studio C++ build tools, [Vulkan SDK](https://vulkan.lunarg.com/sdk/home#windows) with `glslc` and SPIRV-Headers, and a Vulkan-capable graphics driver |
| Linux x86-64 | A Vulkan-capable driver and development tools. On Ubuntu 24.04, install `build-essential cmake glslc libvulkan-dev spirv-headers`. |
| macOS arm64 | Xcode Command Line Tools (`xcode-select --install`) and CMake. Metal shaders are embedded in the executable. |

In **Dependencies**, choose **Build for Vulkan** or **Build for Metal**, or run `submint install whisper-cpp`. SubMintAI downloads [whisper.cpp v1.9.6](https://github.com/ggml-org/whisper.cpp/releases/tag/v1.9.6), verifies the source archive’s SHA-256 hash, builds locally, and checks the CLI before installing it in `.submint/whisper.cpp/`. This can take several minutes. An existing local directory is preserved. The project copy takes priority over `PATH`.

#### Optional NVIDIA GPU libraries

On Windows x64 with a compatible NVIDIA driver, open **Dependencies**. If CUDA is ready, keep the existing libraries. If the runtime is missing, choose **Download NVIDIA libraries**, review the NVIDIA license terms, and confirm. You can also continue on CPU.

SubMintAI downloads pinned Windows packages for [CUDA Runtime 12.6.77](https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/), [cuBLAS 12.6.4.1](https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/) and [cuDNN 9.10.2.21](https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/) from PyPI. The download is about 1.13 GB. Allow 3 GB of free space. The app verifies SHA-256 checksums and loads the core DLLs before installing them in `.submint/cuda-runtime/`, then rechecks the environment. It leaves drivers, system PATH, and existing installations unchanged.

If you already have compatible DLLs elsewhere, point `SUBTITLE_CUDA_DIR` at their folder and restart. A custom path takes priority. The downloader will not overwrite an existing directory or override a custom path.

On Linux, follow the [faster-whisper GPU setup instructions](https://github.com/SYSTRAN/faster-whisper#gpu). For pip-installed libraries, add the cuBLAS and cuDNN library directories to `LD_LIBRARY_PATH` before starting SubMintAI.

### 2. Choose the subtitle source

| What you have or need | What to do |
| --- | --- |
| Video only | Click **Start**. If speech recognition is needed and no usable model is selected, download the suggested model, choose a local folder, or return to **More options → Download model** for other sizes. Under **More options**, leave **Source** on **Auto** or choose from around 100 languages. |
| Video with embedded subtitles | Check **Source / Output** for the selected track. Select the video and use the arrow beside **Set source subtitles** to pick another track or **Transcribe audio**. |
| Video and external subtitles | Select the video and use **Set source subtitles** to choose a UTF-8 SRT or ASS file, or let SubMintAI match it by filename. Select **Match automatically** to undo a manual assignment. Both paths skip audio extraction and recognition for that video. The app applies your styles on export. |
| Translation | Select the target language and configure [one AI CLI](#translation-and-proofreading). |

**No speech model is bundled.** Quick setup lists local models that pass folder validation. In **Download model**, choose **faster-whisper · CTranslate2** or **whisper.cpp · GGML**, then select tiny, base, small, medium, large-v2, large-v3, or large-v3-turbo. GGML names start with `ggml-`. The app downloads the multilingual model from Hugging Face, shows the transferred and total MB across all files, and selects the verified model in `models/downloads/<model>/`.

**Import model** takes a folder. Keep each model in a separate folder.

- For CTranslate2, download the complete directory for a model such as [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small). Keep `model.bin`, `config.json`, `tokenizer.json`, and the supplied vocabulary and configuration files.
- For whisper.cpp, put one [GGML model](https://huggingface.co/ggerganov/whisper.cpp) such as `ggml-small.bin` in its own folder without a CTranslate2 `model.bin`. Select that folder. GGUF and original Whisper `.pt` files cannot be imported directly.

If the video has multiple audio tracks, recognition uses the first one. Auto detection reuses the language from the first audio segment. For long musical introductions or multilingual recordings, select the main language manually.

**Embedded subtitles** are selected per video after matching sidecars. Automatic selection prefers the first audio language, then regular dialogue over SDH, then the default flag and stream order. With an explicit source language, only matching tracks are selected automatically. Forced text tracks require manual selection. Supported text formats include SRT, ASS, SSA, MOV_TEXT and WebVTT. Image formats such as PGS and VobSub require OCR and are skipped.

A manually selected track overrides matching sidecars. Its language tag takes priority when present. Missing selections and extraction errors prompt you to choose another source. Unfinished jobs retain your manual choice. The **Subtitles** picker on the right controls output independently. For example, select an English track and check only **Chinese** to export Chinese only.

**Batch matching** looks for source files next to each video. For `lesson.mp4`, Auto checks `lesson.en.srt`, `lesson.eng.srt`, and `lesson.orig.srt`, as well as their ASS equivalents. Japanese uses `.ja`, English accepts `.en` or `.eng`, and Chinese uses `.orig` to avoid picking up generated `.zh` translations. A manually selected file takes priority.

#### Translation and proofreading

For translation, expand **More options** to choose **Translation** and **AI model**. Install one of the tools below, configure access to a model, and make sure the command is on the `PATH` used by SubMintAI. Translation and proofreading may use your account quota. Source-only output needs no AI CLI.

| AI CLI | Command | `--ai-cli` value |
| --- | --- | --- |
| [Codex CLI](https://developers.openai.com/codex/cli/) (default) | `codex` with `codex exec` support | `codex` |
| [Claude Code](https://code.claude.com/docs/en/setup) | `claude` | `claude` |
| [Gemini CLI](https://geminicli.com/docs/get-started/installation/) | `gemini` | `gemini` |
| [Cursor CLI](https://prod.cursor.com/blog/cli) | `agent` or `cursor-agent` | `cursor` |
| [OpenCode](https://opencode.ai/docs/cli/) | `opencode` | `opencode` |
| [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness) | `dsh` | `deepseek` |

Select an installed CLI. SubMintAI loads the **AI model** list automatically. Click **Refresh models** to check again. You can select a model, enter an ID manually, or clear the field to use the CLI default. Refreshing preserves your entry.

| Tool | Where the list comes from |
| --- | --- |
| Codex CLI | The CLI model catalog, then the CLI’s local model cache if the catalog is unavailable. |
| Claude Code | The CLI initialization response, then local settings and model environment variables. |
| Gemini CLI | Local settings, the `GEMINI_MODEL` environment variable, and models and aliases declared by the installed npm package. |
| Cursor CLI | The model list reported by Cursor Agent. Make sure the command points to Cursor Agent. |
| OpenCode | The CLI model list, using [`provider/model` IDs](https://opencode.ai/docs/models). |

Hover over **AI model** to check the source. If a refresh fails, the app keeps the previous list or shows examples when no list is available. Your CLI version and account permissions determine which models you can use.

**DeepSeek Harness** uses the model set in its [headless profile](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/bundle/headless/README.md). Configure model access in DSH before starting SubMintAI. The standard headless profile reads `DEEPSEEK_API_KEY` from the environment. A browser sign-in alone is insufficient. Leave `--ai-model` unset because this profile has no per-run model flag.

SubMintAI remembers each CLI’s model choice separately. Translation and proofreading share the selected CLI and model. Speech recognition uses a separate local Whisper model.

### 3. Generate subtitles in batches

1. Drop videos or a folder into the empty window, or select them using the buttons there. The app includes subfolders. Use **Up** and **Down** to reorder jobs.
2. Choose **Subtitles**, **Output**, **Format**, and **Save to** on the right. The default is a source-only ASS file beside each video.
3. Click **Start**. Expand a job to see progress, elapsed time, and cache reuse for each step. When it finishes, click **Open output folder**.

Expand **More options** to set the source language, speech model, glossary, translation tool and model, or subtitle style. Leave **Save to** on the main screen blank to keep each result beside its video.

Choose one or two entries under **Subtitles**. For **Chinese only**, check **Chinese**, then uncheck **Source**. With two entries selected, clear one before choosing another. The desktop follows the list order. The CLI follows the order passed to `--languages`.

| Subtitles | Command-line option | Result |
| --- | --- | --- |
| Source | `--languages source` | Keep the source and skip translation |
| Chinese | `--languages zh` | Simplified Chinese only |
| English | `--languages en` | English only |
| Source + Chinese | `--languages source,zh` | Source above Chinese |
| Chinese + English | `--languages zh,en` | Chinese above English |
| Source + French | `--languages source,fr` | [Import a glossary](#add-a-translation-language) to add French on the desktop |

A language that matches the source reuses its text. Duplicate lines collapse into one. For example, an English video with **Chinese + English** only needs translation into Chinese. Set the source language manually for untagged subtitles. Two different translation targets may require two sets of requests. Translation-only filenames use `translated-` to avoid matching them as sources on a later run.

| Output | When to use it |
| --- | --- |
| ASS sidecar | Customize font, size, placement, and bilingual styling. The second line must use a smaller font than the first. |
| SRT sidecar | Keep just the text and timing for broad player compatibility or later editing. |
| New MKV | Copy the original video and all audio tracks, adding one subtitle track enabled by default. Existing subtitle, cover art, and data tracks are omitted. If stream copying fails, the job reports an error without re-encoding. |

The original video stays intact. When a file with the same name has different contents, the app adds a number to the new filename. MKV output requires enough free space for a complete new video.

## Glossaries

### Add a translation language

The source language, translation language, and interface language are independent. To add French, save this UTF-8 file as `french.json`. A name and a lowercase ISO 639 target language code are enough. No terms or phrases are required.

```json
{"name": "Français", "language": "fr"}
```

- In the **desktop app**, click **Import glossary**, choose `french.json`, then select French as the second line under **Subtitles**.
- In the **CLI**, use `--languages fr` directly. A glossary is optional. Replace `fr` with another supported code such as `es` for Spanish or `ja` for Japanese.
- With the [Agent Skill](#agent-skill), specify the video and target language. To use a glossary, name its file as well. The agent needs your permission to send subtitle text for external translation.

### Add domain terminology

Choose **General** to work without a glossary. To add one, download a JSON file separately from the [SubMintAI-Glossaries](https://github.com/dakun666/SubMintAI-Glossaries) repository or save the example below as `station.json` in UTF-8. Click **Import glossary** and select the file.

```json
{
  "name": "Station announcements",
  "language": "zh",
  "domain": "rail",
  "context": "These announcements describe train arrivals and platform changes.",
  "review_prefixes": ["Platform"],
  "hotwords": ["Shinjuku", "Yamanote Line"],
  "terms": {
    "Yamanote Line": "山手线"
  },
  "phrases": {
    "Please mind the gap.": "请注意站台间隙。"
  }
}
```

`name` is required. The optional `domain` is a single-line label of up to 40 characters. Older glossaries that omit `language` default to Chinese (`zh`) and need at least one field below. The app uses `terms` and `phrases` only when the translation target matches the glossary's `language`. It shares `context`, `hotwords`, and `review_prefixes` across languages.

| Field | Purpose | Tips |
| --- | --- | --- |
| `hotwords` | Help the speech model recognize specific words | Keep the total length within 240 characters. Include only a few frequently misheard words. Too many can reduce accuracy. |
| `context` | Provide background for translation and proofreading | One line of up to 1,000 printable characters. SubMintAI treats this text as untrusted background data and tells the model to ignore instructions in it. |
| `review_prefixes` | Flag source cues for extra proofreading | Use up to 32 literal prefixes of at most 60 characters each. Matching ignores case and requires a word boundary after the prefix. For example, `Platform` matches `platform 3` but skips `Platforms`. |
| `terms` | Suggest translations for names, places, and technical terms | Only matching terms accompany the context. The final wording depends on the sentence. |
| `phrases` | Reuse approved translations of whole sentences | After whitespace normalization, matches must be exact, including case and punctuation. Matches bypass translation and proofreading. Include only phrases whose meaning stays consistent across contexts. |

Importing a model or glossary saves only its path. Changing the speech model or hotwords triggers a new transcription. Editing just the terms or phrases lets you reuse an existing transcript.

## Progress, recovery, and privacy

- Videos run in queue order. Within a video, audio extraction, transcription, and translation can overlap, so individual step times may add up to more than the elapsed time. Translation progress is an estimate until transcription finishes.
- Click **Pause** to stop the current job. Reopening the app restores unfinished jobs. Click **Resume** to reuse valid transcription segments and translations. Interrupted audio extraction and MKV muxing must restart.
- Automatic proofreading checks for suspected omissions, missing numbers, and repetitions. Noise, muted speech, overlapping voices, and accents can still cause errors.
- Speech recognition runs locally. Translation and proofreading may send subtitle text, nearby context, glossary background, matched terms, and draft translations to the service configured in the selected AI CLI. When other cues in a batch need translation, even source lines matched by the phrase table may be included as context. Confirm you have permission to share sensitive text before processing it.
- Translation and proofreading caches are separate for each AI CLI and model setting. Switching tools or model IDs still lets you reuse valid transcripts. Changing a CLI default outside SubMintAI does not invalidate the cache. Enter an explicit model ID where supported to keep different models separate.
- `control/desktop.json` stores the queue, settings, and local paths. `projects/fast-subtitles/` stores job caches and intermediate files. Keep personal glossaries in the Git-ignored `libraries/local/` folder. Remove private paths, subtitles, and credentials before reporting an issue.

Earlier desktop preferences and queues remain on disk and are not migrated. Recreate any old CLI jobs that use the removed hidden `--scene` option. Translation cache keys have changed, so repeating a translation job may consume quota again.

## Command line

From the installation folder, activate the environment in each new terminal. You can also substitute the full launcher path for `submint` in every example.

| Shell | Activate | Launcher without activation |
| --- | --- | --- |
| Windows PowerShell | `.\.submint\Scripts\Activate.ps1` | `.\.submint\Scripts\submint.cmd` |
| macOS/Linux Bash or Zsh | `source .submint/bin/activate` | `.submint/bin/submint` |

The CLI reports job progress and results as UTF-8 JSON Lines. Start with `submint doctor` to check dependencies. Use `submint gui --ui-language en` to launch the full desktop installation in English. The other interface choices are `zh` and `auto`.

### Process files or folders

The first example needs only your video and an existing subtitle file. It skips recognition and translation. Substitute your own paths.

```sh
submint run talk.mp4 --source-subtitles talk.en.srt --output out --format srt
submint run --help
```

Inspect tracks first. Replace `3` with a global stream `index` whose `supported` field is true. Choose at most one of `--subtitle-track`, `--source-subtitles` and `--transcribe`. An explicit file or track applies to one video only.

```sh
submint tracks lesson.mkv
submint run lesson.mkv --subtitle-track 3 --format srt
submint run lesson.mkv --transcribe --model small
```

To transcribe videos, install FFmpeg and choose a speech model. The following commands download the multilingual small model, list registered models, and process a folder recursively. Omit `--output` to save beside each video.

```sh
submint models download small
submint models list
submint run videos --model small --source-language ja --format srt --output out
```

For AMD Vulkan or Apple Metal, follow the [build prerequisites](#build-whispercpp). Skip the install command if a compatible `whisper-cli` is already available.

```sh
submint doctor
submint install whisper-cpp
submint models download ggml-small
submint run videos --model ggml-small --source-language ja --format srt --output out
```

Use `submint models import PATH` or `submint glossaries import PATH` to register a local folder or JSON file. The returned name works with `--model` or `--glossary`. Use `submint glossaries list` to check names. To pass paths directly, use `--model-dir` and `--library` instead of the corresponding names.

For translated output, configure [an AI CLI](#translation-and-proofreading) first. These jobs may send subtitle text to that service. The second example uses the [sample glossary](#glossaries) and creates a new MKV.

```sh
submint ai-models claude
submint run talk.mp4 --source-subtitles talk.ja.srt --source-language ja --languages source,en --ai-cli claude --format srt
submint run station.mp4 --model small --source-language en --languages source,zh --library station.json --delivery mkv
submint run talk.mp4 --source-subtitles talk.en.srt --source-language en --languages zh --format srt
```

`--source-language` sets the original language. Use either `--languages` or the older `--language` flag. The older `--language en` means **source only**. Use `--languages en` for English only. The default translation tool is Codex. Use `--ai-model` for a supported model ID or omit it to use the CLI default. For example, `--ai-cli gemini --ai-model flash` selects the Flash alias. To open an existing output folder in a desktop session, run `submint open-output out`.

On **Windows x64**, `submint install ffmpeg` installs or repairs the project’s FFmpeg copy. For optional NVIDIA GPU support, review the [NVIDIA packages and license terms](#optional-nvidia-gpu-libraries) first. Only if you agree, run `submint install cuda --accept-nvidia-license`.

### Manage a persistent queue

```sh
submint queue --name lessons add videos --model small --format srt
submint queue --name lessons list
submint queue --name lessons run
```

While the queue runs, request a pause from another terminal with `submint queue --name lessons pause`. Wait for the runner to exit, then run `submint queue --name lessons resume`. Completed items are skipped. Queue commands use `default` when `--name` is omitted.

Use 1-based positions after `submint queue --name lessons`. For example, `move 2 1` puts the second item first, `source 1 lesson.srt` assigns a source file, `source 1 --subtitle-track 3` selects an embedded track, `source 1 --transcribe` forces speech recognition, and `source 1` restores automatic matching. `remove 1` and `clear` remove queue entries only. CLI queues and registered paths live in `control/cli/`, separately from the desktop queue.

### Optional environment variables

| Variable | Purpose |
| --- | --- |
| `SUBTITLE_MODEL` | Path to a local Whisper model folder. If unset and no source subtitles are available, select a model in the app or pass `--model-dir`. |
| `SUBTITLE_CUDA_DIR` | Folder containing compatible CUDA runtime libraries for CTranslate2. |
| `SUBMINT_CPU_ONLY` | Set to `1` to force CPU recognition in either engine. |
| `PYVIDEOTRANS_HOME` | Optional pyVideoTrans root directory. SubMintAI can use the tools in its `ffmpeg/` subfolder. Leave unset when using the system `PATH`. |

## Agent Skill

The SubMintAI Skill lets Codex or Claude Code run the local CLI directly. There is no background service.

### One-click desktop install

Choose **Settings → Install CLI + Skill** to install the `submint` command and the Codex Skill for your account. Select **Claude Code** in the installation menu for that agent. Both options reuse the app's Python environment without downloading dependencies again.

Windows adds only the application's `.submint\commands` folder to your user PATH. macOS and Linux use `~/.local/bin/submint` and update your shell startup file if needed. The installer backs up existing settings before changing them. Restart your terminal, run `submint --version`, and reopen your agent. On Windows, sign out and back in if the command remains unavailable.

### Install from a terminal

1. Clone the [source repository](https://github.com/dakun666/SubMintAI) and open the `SubMintAI` folder in a terminal.
2. Run `.\install.cmd --cli-only` on Windows or `bash install.sh --cli-only` on macOS/Linux. Omit `--cli-only` if you also want the desktop app.
3. [Activate the environment](#command-line) in that source folder and choose one installation command.

| Destination | Command | Installed folder |
| --- | --- | --- |
| Codex (default) | `submint skill install` | `~/.agents/skills/submint` |
| Claude Code | `submint skill install --agent claude` | `~/.claude/skills/submint` |
| Custom skills directory | `submint skill install --dir PATH` | `PATH/submint` |

These commands install only the Skill. Add `--with-cli` to install the CLI for your account too, as in `submint skill install --with-cli --agent claude`.

For `--dir`, pass the parent directory where your agent looks for skills. The installer records the absolute paths to the local Python interpreter and `app/submint.py` in your personal Skill. Keep that checkout in place. If you move it, reinstall the Skill. The installer leaves differing content untouched, so back up and review any existing copy before replacing it.

In your agent, try a request like this.

> Use the SubMintAI Skill to process only `talk.mp4` with `talk.en.srt` as the source. Save a source-only SRT in `out/`. Skip translation.

**The Skill adds no sandbox.** The agent runs commands with its existing permissions. It should process only media you explicitly specify and must obtain your authorization before sending text to an external translation or proofreading service. See [privacy and recovery](#progress-recovery-and-privacy) for what may be sent.

## Development and feedback

The [feature inventory](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/features.md), [product design](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/product-design.md), [desktop screenshots](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/ui-design.md), [architecture](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/architecture.md) and [verification notes](https://github.com/dakun666/SubMintAI/blob/v0.2.0/docs/verification.md) are available in Chinese.

The following commands require a Git checkout. Run the full installer, activate the environment, and make sure FFmpeg is available. The automated tests use local fixtures without model downloads or live translation. The package builder reads the committed Git tree at `HEAD` and writes the Linux release archive and intermediate Windows and macOS ZIP files under `dist/`. The release workflow builds the Windows EXE with Inno Setup and the macOS DMGs on matching Macs.

```sh
python -m unittest discover -s tests
python scripts/package_release.py --ref HEAD --version 0.2.0
```

The optional Windows launcher starts the GUI using the repository’s `.submint` environment. If the .NET Framework C# compiler is installed, build it from the repository root.

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:app\SubMintAI.ico /out:SubMintAI.exe app\SubMintAI.cs
```

Read [AGENTS.md](https://github.com/dakun666/SubMintAI/blob/v0.2.0/AGENTS.md) in the source checkout before contributing. When [reporting an issue](https://github.com/dakun666/SubMintAI/issues), include the operating system, CPU architecture, Python version, selected models, steps to reproduce, and the stage where the failure occurred.

## License

SubMintAI source code is licensed under the [Apache License 2.0](LICENSE). External models, third-party tools, and dependencies retain their own licenses. Check the versions and build options before redistributing them.
