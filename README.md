# SubMintAI

English · [简体中文](README.zh-CN.md)

SubMintAI is a batch subtitle tool for Windows. Drop in videos or folders to generate subtitles in the original language, with an optional second line in Chinese or English. Save separate ASS or SRT files, or add a switchable subtitle track to a new MKV.

[Quick start](#quick-start) · [Glossaries](#glossaries) · [Command line](#command-line) · [Report an issue](https://github.com/dakun666/SubMintAI/issues) · [Apache-2.0](LICENSE)

**Speech recognition runs locally. Translation and automatic proofreading share your selected AI CLI and model.** Source-only output requires no AI CLI or sign-in. Existing source subtitles let you skip both audio extraction and speech recognition.

| Feature | Tools |
| --- | --- |
| Local speech recognition | Whisper and FFmpeg |
| GPU acceleration | CUDA and cuDNN |
| Subtitle translation into Chinese or English | Any of the [six AI CLIs](#translation-and-proofreading) |
| Automatic proofreading | The same [AI CLI and model](#translation-and-proofreading) as translation |
| Embedding subtitles in MKV | FFmpeg |

## Quick start

### 1. Install and launch

On Windows 10 or 11, install Git and Python 3.10 or 3.11, then run these commands in PowerShell. You can install [FFmpeg](#ffmpeg) from the app after launch.

```powershell
git clone https://github.com/dakun666/SubMintAI.git
cd SubMintAI
py -3.11 -m venv .submint
.\.submint\Scripts\python.exe -m pip install -r requirements.txt
.\.submint\Scripts\python.exe app\subtitle_gui.py
```

For Python 3.10, replace `-3.11` with `-3.10`. To launch the app again, run just the last line from the repository root. Choose a writable location for the project because SubMintAI saves the queue and cache there.

The **Interface** setting at the top right defaults to **System**. Chinese systems use Simplified Chinese and all other systems use English. You can switch to 简体中文 or English at any time. The app saves your choice independently of the subtitle language.

Use **Dependencies** at the top right to review startup checks, open setup guides, and run the checks again. Restart the app after changing the system `PATH`.

- Audio extraction and MKV output require FFmpeg. With existing source subtitles, you can still export sidecar files without it.
- The CUDA check covers the GPU, supported compute types, and the cuBLAS 12 and cuDNN 9 libraries. The app falls back to CPU if CUDA is unavailable. Inference also depends on the model and available GPU memory.
- The AI CLI check looks for the command only. It cannot verify sign-in, model access, or quota. If the selected CLI is missing, you can still export source subtitles, reuse cached results, or use a phrase table that covers every cue.

#### FFmpeg

If **Dependencies** shows FFmpeg as ready, skip the download. On Windows x64, you can install FFmpeg directly from **Dependencies**. SubMintAI downloads the Essentials ZIP from [gyan.dev](https://www.gyan.dev/ffmpeg/builds/), a Windows build provider listed on the [FFmpeg download page](https://ffmpeg.org/download.html). It verifies the SHA-256 checksum, installs the tools in the project's `.submint/ffmpeg/` folder, and automatically rechecks the environment. This folder takes priority without changing your system `PATH`.

The download is about 119 MB. Allow 400 MB of free space. Repairs keep the previous project copy in `.submint/ffmpeg-backup-<timestamp>/`.

To install manually, extract the Windows build, add its entire `bin` folder to `PATH`, then restart SubMintAI and check **Dependencies**.

#### Optional NVIDIA GPU libraries

On Windows x64 with a compatible NVIDIA driver, open **Dependencies**. If CUDA is ready, keep the existing libraries. If the runtime is missing, choose **Download GPU libraries**, review the NVIDIA license terms, and confirm. You can also continue on CPU.

SubMintAI downloads pinned Windows packages for [CUDA Runtime 12.6.77](https://pypi.org/project/nvidia-cuda-runtime-cu12/12.6.77/), [cuBLAS 12.6.4.1](https://pypi.org/project/nvidia-cublas-cu12/12.6.4.1/) and [cuDNN 9.10.2.21](https://pypi.org/project/nvidia-cudnn-cu12/9.10.2.21/) from PyPI. The download is about 1.13 GB. Allow 3 GB of free space. The app verifies SHA-256 checksums and loads the core DLLs before installing them in `.submint/cuda-runtime/`, then rechecks the environment. It leaves drivers, system PATH, and existing installations unchanged.

If you already have compatible DLLs elsewhere, point `SUBTITLE_CUDA_DIR` at their folder and restart. A custom path takes priority. The downloader will not overwrite an existing directory or override a custom path.

### 2. Choose the subtitle source

| What you have or need | What to do |
| --- | --- |
| Video only | Choose **Download model** to select a speech model, or **Import model** to pick an existing local model folder. Source language detection defaults to **Auto**. You can also select English, Japanese, Korean, French, German, Spanish, or Chinese. |
| Video and source subtitles | Select the video, click **Set source subtitles**, and choose a UTF-8 SRT or ASS file. SubMintAI reads the text and timing and applies your styles on export. |
| Translation | Choose a bilingual output and configure [one AI CLI](#translation-and-proofreading). |

**No speech model is bundled or preselected.** The app downloads a multilingual model from Hugging Face only after you click **Download model** and select tiny, base, small, medium, large-v2, large-v3, or large-v3-turbo. The download dialog shows the data transferred and the total size in MB across all model files. The app saves the model in `models/downloads/<model>/`, which Git ignores, and selects it after validation.

**Manual import** requires a CTranslate2 Whisper model such as [faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small). Download the full multilingual model folder, including `model.bin`, `config.json`, `tokenizer.json`, and the supplied vocabulary and configuration files. GGUF and original Whisper `.pt` files cannot be imported directly.

If the video has multiple audio tracks, recognition uses the first one. Auto detection reuses the language from the first audio segment. For long musical introductions or multilingual recordings, select the main language manually.

**Batch matching** looks for source files next to each video. For `lesson.mp4`, Auto checks `lesson.en.srt`, `lesson.eng.srt`, and `lesson.orig.srt`, as well as their ASS equivalents. Japanese uses `.ja`, English accepts `.en` or `.eng`, and Chinese uses `.orig` to avoid picking up generated `.zh` translations. A manually selected file takes priority.

#### Translation and proofreading

**AI CLI** and **AI model** appear only when you select **Source + Chinese** or **Source + English**. Install one of the tools below, configure access to a model, and make sure Windows can find the command on `PATH`. Translation and proofreading may use your account quota.

| AI CLI | Windows command | `--ai-cli` value |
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

1. Drag in videos or folders. The app scans subfolders recursively. Use **Up** and **Down** to reorder jobs.
2. Choose the subtitle languages, format, and output type. The default is a source-only ASS sidecar. Leave **Save to** blank to save each result beside its video.
3. Click **Start**. Expand a job to see progress, elapsed time, and cache reuse for each step. When it finishes, click **Open output folder**.

| Subtitles | Command-line option | Behavior |
| --- | --- | --- |
| Source only | `--language en` | Keeps the original language and skips translation. |
| Source + Chinese | `--language bilingual` | Source above Simplified Chinese. Disabled for Chinese sources. |
| Source + English | `--language bilingual-en` | Source above English. Disabled for English sources. |

Changing the source language resets an incompatible bilingual choice to **Source only**. In Auto mode, both bilingual options are available. The app checks each video separately and exports only the source when the languages match. For existing subtitles without a language tag, select the source language manually.

| Output | When to use it |
| --- | --- |
| ASS sidecar | Customize font, size, placement, and bilingual styling. The translated second line must use a smaller font than the source. |
| SRT sidecar | Keep just the text and timing for broad player compatibility or later editing. |
| New MKV | Copy the original video and all audio tracks, adding one subtitle track enabled by default. Existing subtitle, cover art, and data tracks are omitted. If stream copying fails, the job reports an error without re-encoding. |

The original video stays intact. When a file with the same name has different contents, the app adds a number to the new filename. MKV output requires enough free space for a complete new video.

## Glossaries

Choose **General** to work without a glossary. To add one, download a JSON file separately from the [SubMintAI-Glossaries](https://github.com/dakun666/SubMintAI-Glossaries) repository or save the example below as `station.json` in UTF-8. Click **Import glossary** and select the file.

```json
{
  "name": "Station announcements",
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

`name` is required. The optional `domain` is a single-line label of up to 40 characters. Include at least one field from the table below. Hotwords apply to speech recognition in every output mode. Context and review prefixes apply to both Chinese and English translations. Terms and phrases apply only to Chinese.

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
- `control/subtitle-queue.json` stores the queue, settings, and local paths. `projects/fast-subtitles/` stores job caches and intermediate files. Keep personal glossaries in the Git-ignored `libraries/local/` folder. Remove private paths, subtitles, and credentials before reporting an issue.

## Command line

Run these examples from the repository root. Replace the sample paths with your local files.

```powershell
$python = ".\.submint\Scripts\python.exe"

# Export Japanese source-only SRT with a local speech model
& $python app\fast_subtitles.py lesson.mp4 --output out --source-language ja --language en --model-dir models\downloads\small --format srt

# Create a bilingual ASS file from existing English subtitles with Chinese below
& $python app\fast_subtitles.py talk.mp4 --output out --source-subtitles talk.en.srt --source-language en --language bilingual --format ass

# Embed English and Chinese subtitles in a new MKV using the example glossary
& $python app\fast_subtitles.py station.mp4 --output out --source-language en --language bilingual --model-dir models\downloads\medium --library station.json --delivery mkv

# Use Claude Code to add English to existing Japanese subtitles in SRT format
& $python app\fast_subtitles.py talk.mp4 --output out --source-subtitles talk.ja.srt --source-language ja --language bilingual-en --format srt --ai-cli claude

# Show all options
& $python app\fast_subtitles.py --help
```

`--source-language` sets the original language. For compatibility, `--language en` means source only, even for non-English material. Use `--library path\to\library.json` for a custom glossary.

Choose an [`--ai-cli` value](#translation-and-proofreading) from the table above. The default is `codex`. Omit `--ai-model` to use the selected CLI’s default model. For example, add `--ai-cli gemini --ai-model flash` to a bilingual command to select Gemini CLI and its Flash model. Choose an ID that your CLI and account support. `--model-dir` sets only the local speech model.

### Optional environment variables

| Variable | Purpose |
| --- | --- |
| `SUBTITLE_MODEL` | Path to a local Whisper model folder. If unset and no source subtitles are available, select a model in the app or pass `--model-dir`. |
| `SUBTITLE_CUDA_DIR` | Folder containing compatible CUDA runtime libraries. Recognition prefers CUDA when available and falls back to CPU. |
| `PYVIDEOTRANS_HOME` | Optional pyVideoTrans root directory. SubMintAI can use the tools in its `ffmpeg/` subfolder. Leave unset when using the system `PATH`. |

## Development and feedback

The optional Windows launcher starts the GUI using the repository’s `.submint` environment. If the .NET Framework C# compiler is installed, build it from the repository root.

```powershell
& "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /win32icon:app\SubMintAI.ico /out:SubMintAI.exe app\SubMintAI.cs
```

Automated tests require FFmpeg. They run without model downloads or live translation services.

```powershell
.\.submint\Scripts\python.exe -m unittest discover -s tests
```

Read [AGENTS.md](AGENTS.md) before contributing. When [reporting an issue](https://github.com/dakun666/SubMintAI/issues), include the Windows and Python versions, the selected models, steps to reproduce, and the stage where the failure occurred.

## License

SubMintAI source code is licensed under the [Apache License 2.0](LICENSE). External models, third-party tools, and dependencies retain their own licenses. Check the versions and build options before redistributing them.
