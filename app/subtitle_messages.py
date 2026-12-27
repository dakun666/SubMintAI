"""English display text for the worker's existing Chinese progress protocol."""
import re

from ai_cli import PROVIDERS
from subtitle_inputs import LANGUAGES, LANGUAGE_NAMES

_CLI = "(" + "|".join(map(re.escape, PROVIDERS.values())) + ")"


_MESSAGES = {
    'DeepSeek Harness 仅支持在 DSH 中配置模型': 'Set the model in DeepSeek Harness.',
    'OpenCode 返回异常': 'Unexpected OpenCode response.',
    '无法识别 OpenCode 版本': 'Cannot determine the OpenCode version.',
    '原文与译文语言相同，仅导出原文': 'Same language. Exported source only.',
    '已停止当前任务，点击「继续生成」复用有效缓存。': 'Stopped. Click Resume to reuse cached results.',
    '正在停止当前任务及其子进程…': 'Stopping the current job and its subprocesses…',
    '任务仍在运行，请重试暂停。': 'Still running. Try pausing again.',
    '待处理': 'Pending', '准备': 'Preparing', '正在启动': 'Starting', '等待中': 'Waiting',
    '进行中': 'Running', '并行处理中': 'Parallel tasks', '完成': 'Done', '已完成': 'Completed',
    '失败': 'Failed', '已复用': 'Reused', '已跳过': 'Skipped', '已暂停': 'Paused',
    '已结束': 'Stopped', '停止中': 'Stopping', '停止失败': 'Stop failed',
    '读取原文': 'Read source subtitles', '提取音频': 'Extract audio', '语音识别': 'Transcribe',
    '提取内挂字幕': 'Extract embedded subtitles',
    '无法读取内挂字幕信息': 'Cannot read subtitle tracks. Check the video and ffprobe.',
    '指定的内挂字幕轨不存在，请重新选择': 'The selected track is missing. Choose another track.',
    '指定的内挂字幕轨不是可用的文本字幕，请重新选择': 'Select a supported text subtitle track.',
    '内挂字幕提取失败，请切换字幕轨或使用语音识别': 'Could not extract subtitles. Choose another track or transcribe audio.',
    '内挂字幕为空或时间无效，请切换字幕轨或使用语音识别': 'Empty or invalid subtitles. Choose another track or transcribe audio.',
    '中文翻译': 'Translate to Chinese', '英文翻译': 'Translate to English',
    '自动校对': 'Proofread',
    '导出校验': 'Export and verify', '封装 MKV': 'Mux MKV', '检查成品': 'Check output',
    '正在读取音轨': 'Reading audio', '读取已识别字幕': 'Reading cached subtitles',
    '总数随识别更新，进度为估算': 'Estimated progress until transcription finishes',
    '已保留临时音频': 'Temporary audio retained',
    '临时音频正在使用，不影响导出': 'Temporary audio is in use. Export will continue.',
    '复制原画和音轨': 'Copying video and audio', '原画和音轨': 'Video and audio',
    '成品已校验': 'Output verified', '成品校验失败': 'Output verification failed.',
    '任务仍在运行，不能重复启动': 'This task is already running.',
    '请安装或修复 FFmpeg，然后重新检测环境': 'Install or repair FFmpeg, then recheck dependencies.',
    '没有中文译文': 'No Chinese translation returned.',
    '没有英文译文': 'No English translation returned.',
    '未收到成品路径，请重试。': 'Missing output path. Try again.',
    '没有可用的原文字幕': 'No usable source subtitles.',
    '请先下载或导入识别模型，或指定原文字幕': 'Download or import a speech model, or select source subtitles.',
    '原文字幕保存后条数不符，保留音频以便恢复': 'Source subtitle count changed on save. Audio retained for retry.',
    '双语字幕的第二行字号必须小于主字幕字号': 'The second line must use a smaller font than the first.',
    '缓存音频不完整': 'Cached audio is incomplete.', '视频时长无效': 'Invalid video duration.',
    '提取的音频为空或不完整': 'Extracted audio is empty or incomplete.',
    '读取音频不完整': 'Could not read all audio.', '识别时间戳无效': 'Invalid transcription timestamps.',
    '没有识别到语音': 'No speech detected.', '同名文件过多': 'Too many files with this name.',
    '封装后的轨道数量不符': 'MKV track count mismatch.',
    '封装后的章节数量不符': 'MKV chapter count mismatch.',
    '封装后的总时长不符': 'MKV duration mismatch.',
    '封装后的字幕格式、语言或默认标志不符': 'MKV subtitle format, language or default flag mismatch.',
    '封装后的字幕结束时间不符': 'MKV subtitle end time mismatch.',
    '仅支持将 ASS 或 SRT 字幕封装为 MKV': 'Only ASS or SRT subtitles can be muxed into MKV.',
    '字幕为空或时间无效': 'Empty subtitles or invalid timing.',
    '单个术语库应小于 8 MB': 'Each glossary must be under 8 MB.',
    'Invalid language code': 'Invalid language code. Use a lowercase ISO 639 language code such as fr.',
    '需要 JSON 对象，仅支持 name、language、domain、terms、phrases、hotwords、context、review_prefixes':
        'Expected a JSON object with only name, language, domain, terms, phrases, hotwords, context and review_prefixes.',
    'domain 需要不超过 40 个字符的单行标签': 'Use a single-line domain label of up to 40 characters.',
    'context 需要不超过 1000 个字符的单行背景说明': 'Use a single line of context of up to 1000 characters.',
    'review_prefixes 最多包含 32 个单行前缀，每个不超过 60 个字符': 'Use up to 32 single-line review prefixes of up to 60 characters each.',
    '术语库缺少有效的 name': 'The glossary needs a valid name.',
    'hotwords 需要短词列表，总长度不超过 240 字符': 'Use a list of short hotwords, up to 240 characters in total.',
    '术语库为空': 'The glossary is empty.',
}

_DETAILS = (
    (r'准备处理 (.+)', r'Preparing \1'),
    (r'进程退出码 (-?\d+)', r'Process exited with code \1'),
    (r'(\d+) 条', r'Cues: \1'),
    (r'已译 (\d+ / \d+) 条', r'Translated: \1'),
    (r'复用 (\d+) 条', r'Reused: \1'),
    (r'整句命中 (\d+) 条', r'Phrase matches: \1'),
    (r'缓存或整批复用 (\d+) 条', r'Reused from cache or batches: \1'),
    (r'(\d+ / \d+) 条疑似异常', r'Flagged cues: \1'),
    (r'检查 (\d+) 条', r'Checked: \1'),
    (r'复核 (\d+) 条', r'Reviewed: \1'),
    (r'修正 (\d+) 条', r'Corrected: \1'),
    (r'(\d+\.\d+) 秒', r'\1 s'),
    (r'成品未变，上次生成用时 (\d+\.\d+) 秒', r'Output unchanged. Previous run: \1 s'),
    (r'原文字幕第 (\d+) 条时间或内容错误', r'Invalid timing or text in source cue \1.'),
    (r'译文行数不符 (\d+/\d+)', r'Translated line count mismatch: \1'),
    (r'第 (\d+) 条译文格式错误', r'Invalid translation format for cue \1.'),
    (rf'请安装并登录 {_CLI}，然后重新检测环境', r'Install and sign in to \1, then recheck dependencies.'),
    (rf'{_CLI} 请求超时', r'\1 request timed out.'),
    (rf'{_CLI} 退出码 (-?\d+)，请检查登录、网络和额度',
     r'\1 exited with code \2. Check login, network and quota.'),
    (r'请选择完整的 CTranslate2 Whisper 模型目录，缺少 (.+)', r'Choose a complete CTranslate2 Whisper model folder. Missing: \1'),
    (r'模型配置格式错误 (.+)', r'Invalid model configuration: \1'),
    (r'术语库含重复键 (.+)', r'Duplicate glossary key: \1'),
    (r'(terms|phrases) 需要原文到目标语言的单行文本映射，最长 300 个字符',
     r'\1 must map source text to the target language using single lines of up to 300 characters.'),
    (r'原轨道 (\d+) 的 (\w+) 标签未保留', r'Track \1 lost its \2 tag.'),
    (r'原轨道 (\d+) 的 (\w+) 未保留', r'Track \1 lost its \2 property.'),
    (r'原轨道 (\d+) 默认标志变化', r'Track \1 default flag changed.'),
    (r'原轨道 (\d+) 起始时间变化', r'Track \1 start time changed.'),
)


_CHINESE = {
    'Invalid language code': '语言代码无效，请使用小写 ISO 639 语言代码，例如 fr。',
    'Use a separate folder for each Whisper model.': '每个 Whisper 模型请单独存放在一个目录中。',
    'Incomplete whisper.cpp model': 'whisper.cpp 模型文件不完整。',
    'Invalid whisper.cpp GGML model': '无效的 whisper.cpp GGML 模型。',
    'whisper-cli not found': '找不到 whisper-cli。请在「环境检测」中查看安装方式，或选择 CTranslate2 模型。',
    'Cannot start whisper-cli': '无法启动 whisper-cli。',
    'whisper-cli timed out': 'whisper-cli 运行超时。',
    'Invalid whisper-cli JSON output': 'whisper-cli 返回的 JSON 无效。',
    'Invalid whisper.cpp audio': 'whisper.cpp 输入音频无效。',
}


def _translation_stage(text, english):
    stages = text.split(' + ')
    translated = []
    for stage in stages:
        if match := re.fullmatch(r'(Translation|Proofread) · ([A-Z]{2,3})', stage):
            code = match[2].lower()
            review = match[1] == 'Proofread'
            if english:
                translated.append(('Proofread ' if review else 'Translate to ') + LANGUAGE_NAMES.get(code, code.upper()))
            else:
                translated.append(('校对 · ' if review else '翻译 · ') + LANGUAGES.get(code, code.upper()))
        elif stage in _MESSAGES:
            translated.append(_MESSAGES[stage] if english else stage)
        else:
            return text
    return ' + '.join(translated)


def chinese_message(text: str) -> str:
    if 'Translation · ' in text or 'Proofread · ' in text:
        return _translation_stage(text, False)
    if match := re.fullmatch(r'whisper-cli failed \(exit (-?\d+)\)', text):
        return f'whisper-cli 运行失败，退出码 {match[1]}'
    return _CHINESE.get(text, text)


def english_message(text: str) -> str:
    """Translate protocol fields without replacing words inside paths or diagnostics."""
    if text in _MESSAGES:
        return _MESSAGES[text]
    if 'Translation · ' in text or 'Proofread · ' in text:
        return _translation_stage(text, True)
    if text.isascii():
        return text
    note = '原文与译文语言相同，仅导出原文'
    if text.startswith(note + ' · '):
        return _MESSAGES[note] + ' · ' + english_message(text[len(note) + 3:])
    # File names can contain the same separators as parallel task messages.
    file_detail = re.fullmatch(r'(?:(\d+) 条 · )?(.+\.(?:srt|ass|mkv))( · 已译 .+)?', text, re.I)
    if file_detail:
        count, name, progress = file_detail.groups()
        return (f'Cues: {count} · ' if count else '') + name + english_message(progress or '')
    stages = text.split(' + ')
    if len(stages) > 1 and all(stage in _MESSAGES for stage in stages):
        return ' + '.join(_MESSAGES[stage] for stage in stages)
    failure = re.fullmatch(r'翻译第 (\d+) 条起失败，已保留进度。(.*)', text, re.S)
    if failure:
        return f'Translation failed at cue {failure[1]}. Progress saved. {english_message(failure[2])}'
    for pattern, replacement in _DETAILS:
        match = re.fullmatch(pattern, text)
        if match:
            return match.expand(replacement)
    if ' · ' in text:
        return ' · '.join(english_message(part) for part in text.split(' · '))
    return text

LABELS = {
    '翻译工具': 'Translation',
    'AI 模型': 'AI model',
    '跟随系统': 'System', '界面语言': 'Interface', '自动识别': 'Auto',
    **{label: LANGUAGE_NAMES[code] for code, label in LANGUAGES.items()},
    '通用': 'General',
    '外挂字幕文件': 'Sidecar file', '内挂至新 MKV': 'New MKV',
    '字幕样式': 'Style', '源语言': 'Source', '字幕内容': 'Subtitles', '字幕格式': 'Format',
    '输出方式': 'Output', '识别模型': 'Speech model', '导入模型…': 'Import model…',
    '下载模型': 'Download model', '领域库': 'Glossary', '导入领域库…': 'Import glossary…',
    '选择 CTranslate2 模型目录或包含一个 ggml-*.bin 的 whisper.cpp 模型目录。只记录路径。':
        'Choose a CTranslate2 folder or a whisper.cpp folder with one ggml-*.bin file. Only the path is saved.',
    '选择本机领域库 JSON，只保存路径，不复制文件。': 'Choose a local glossary JSON. Only the path is saved.',
    '保存到': 'Save to', '选择目录…': 'Browse…', '主字体': 'Main font', '第二行字体': 'Second line font',
    '字号': 'Size', '位置': 'Position', '上下边距': 'Vertical margin',
    '添加视频': 'Add videos', '添加文件夹': 'Add folder', '指定原文字幕…': 'Set source subtitles…',
    '上移': 'Up', '下移': 'Down', '移除所选': 'Remove selected', '清空列表': 'Clear queue',
    '拖入视频或文件夹': 'Drop videos or folders here',
    '快速配置': 'Quick setup', '恢复自动匹配': 'Match automatically',
    '字幕来源': 'Source subtitles', '输出设置': 'Output settings',
    '字幕和上下文可能发送至所选服务并消耗额度。':
        'Subtitles and context may be sent to the service and use your quota.',
    '设置': 'Settings', '更多选项': 'More options', '完成': 'Done',
    '暂停队列': 'Pause', '打开输出目录': 'Open output folder',
    '停止当前任务，保留可复用的识别和翻译结果': 'Stop the current job and keep reusable transcripts and translations.',
}
for vertical, v in [('底部', 'Bottom'), ('中部', 'Middle'), ('顶部', 'Top')]:
    for horizontal, h in [('居中', 'center'), ('靠左', 'left'), ('靠右', 'right')]:
        LABELS[vertical + horizontal] = v + ' ' + h
