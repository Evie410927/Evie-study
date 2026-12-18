#!/usr/bin/env python3
"""Build the standalone WORK IT-term vocabulary app from the JP UI baseline."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "standalone_jp_vocab.html"
TARGET = ROOT / "standalone_work_vocab.html"


def replace_required(source: str, old: str, new: str, minimum: int = 1) -> str:
    count = source.count(old)
    if count < minimum:
        raise ValueError(f"Expected at least {minimum} occurrence(s) of {old!r}, found {count}")
    return source.replace(old, new)


def regex_replace_required(source: str, pattern: str, replacement: str, minimum: int = 1) -> str:
    result, count = re.subn(pattern, replacement, source)
    if count < minimum:
        raise ValueError(f"Expected at least {minimum} match(es) for {pattern!r}, found {count}")
    return result


def find_array_end(source: str, marker: str) -> tuple[int, int]:
    marker_index = source.index(marker)
    start = source.index("[", marker_index)
    depth = 0
    quote = ""
    escaped = False
    for index in range(start, len(source)):
        character = source[index]
        if quote:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == quote:
                quote = ""
            continue
        if character in "'\"`":
            quote = character
        elif character == "[":
            depth += 1
        elif character == "]":
            depth -= 1
            if depth == 0:
                return start, index + 1
    raise ValueError(f"Unclosed array after {marker!r}")


def replace_array(source: str, marker: str, replacement: str = "[]") -> str:
    start, end = find_array_end(source, marker)
    return source[:start] + replacement + source[end:]


def clear_built_in_data(source: str) -> str:
    source = replace_array(source, "window.WORK_NOTE_ADDITIONS = [")
    source = replace_array(source, "    const samples = [")
    source = replace_array(source, "        var fallbackWords = [")

    fallback_marker = "        var fallbackWords = "
    _fallback_start, fallback_end = find_array_end(source, fallback_marker)
    normalize_start = source.index("        function normalizeFallbackReadings", fallback_end)
    source = source[:fallback_end] + ";\n\n" + source[normalize_start:]

    list_start_marker = '        <div id="wordList" class="word-list">'
    list_start = source.index(list_start_marker) + len(list_start_marker)
    pagination_start = source.index('      <div id="paginationBar"', list_start)
    source = source[:list_start] + "\n      </div>\n" + source[pagination_start:]

    source = replace_required(source, '<span id="count-learning">494</span>', '<span id="count-learning">0</span>')
    source = replace_required(source, '<span id="count-all">494</span>', '<span id="count-all">0</span>')

    # Keep the empty WORK review shell structurally identical to JP without
    # leaking JP's demo term or example into the initial page.
    review_placeholders = (
        ('<div class="card-main-word" id="cardFrontWord">一体</div>', '<div class="card-main-word" id="cardFrontWord"></div>'),
        ('<div class="card-reading-text" id="cardFrontReading">[一体]</div>', '<div class="card-reading-text" id="cardFrontReading"></div>'),
        ('<div class="card-meaning-text" id="cardBackMeaning">到底；究竟</div>', '<div class="card-meaning-text" id="cardBackMeaning"></div>'),
        ('<div class="word-example" id="cardBackExample">一体 바쁜데 일이 더 생겼다.</div>', '<div class="word-example" id="cardBackExample"></div>'),
        ('<div class="word-example-trans" id="cardBackExampleTrans">你到底打算去哪里？</div>', '<div class="word-example-trans" id="cardBackExampleTrans"></div>'),
        ('<div class="card-notes-block" id="cardBackNotes" style="display:none;">Tag分类：#单词</div>', '<div class="card-notes-block" id="cardBackNotes" style="display:none;"></div>'),
    )
    for old, new in review_placeholders:
        source = replace_required(source, old, new)

    load_start = source.index("  loadSampleData(showNotification = true) {")
    load_end = source.index("\n  clearAllData()", load_start)
    load_source = source[load_start:load_end]
    old_tail = """    this.renderWordList();
    this.updateStats();
    if (showNotification) {
      this.showToast(`🎉 成功载入 ${count} 个韩语精选单词！`);
    }"""
    new_tail = """    if (samples.length > 0) this.renderWordList();
    this.updateStats();
    if (showNotification) {
      this.showToast(samples.length > 0 ? `🎉 成功载入 ${count} 个 WORK 韩语术语！` : '当前 WORK 术语词库为空，可新增词条');
    }"""
    if old_tail not in load_source:
        raise ValueError("Unable to locate loadSampleData render/toast tail")
    load_source = load_source.replace(old_tail, new_tail, 1)
    return source[:load_start] + load_source + source[load_end:]


def main() -> None:
    source = SOURCE.read_text(encoding="utf-8")

    identity_replacements = (
        ("standalone_jp_vocab.html", "standalone_work_vocab.html"),
        ("JpVocabApp", "WorkVocabApp"),
        ("JP_CONTENT_REPAIRS", "WORK_CONTENT_REPAIRS"),
        ("JP_NOTE_ADDITIONS", "WORK_NOTE_ADDITIONS"),
        ("applyJpContentRepairs", "applyWorkContentRepairs"),
        ("jp_user_", "work_user_"),
        ("'jp_'", "'work_'"),
        ("evie_jp_", "evie_work_"),
        ("createSupabaseSyncMethods('jp')", "createSupabaseSyncMethods('work')"),
        ("this.RESOURCE_LANGUAGE = 'jp';", "this.RESOURCE_LANGUAGE = 'work';"),
        ("this.EXAMPLE_OCR_LANGUAGES = ['jpn', 'chi_sim'];", "this.EXAMPLE_OCR_LANGUAGES = ['kor', 'chi_sim'];"),
        ("utterance.lang = 'ja-JP';", "utterance.lang = 'ko-KR';"),
        ("'019fd11f-c603-7033-b9dd-807e1554c295'", "'work-supabase-only'"),
    )
    for old, new in identity_replacements:
        source = replace_required(source, old, new)

    # WORK uses its own storage/cloud partition, while its content language follows
    # the Korean OCR, script-validation, word-boundary, and 다/하다 anchor paths.
    source = replace_required(source, "this.RESOURCE_LANGUAGE === 'kr'", "this.RESOURCE_LANGUAGE === 'work'")
    source = replace_required(source, "this.RESOURCE_LANGUAGE === 'jp'", "this.RESOURCE_LANGUAGE === 'work'")
    source = replace_required(source, "this.RESOURCE_LANGUAGE !== 'jp'", "this.RESOURCE_LANGUAGE !== 'work'")

    # JP's second-language slot is structurally reused, but WORK stores English
    # equivalents in a semantically independent enMeaning field.
    field_replacements = (
        ("inputKrMeaning", "inputEnMeaning"),
        ("excelExportKrMeaningOption", "excelExportEnMeaningOption"),
        ("matchKrMeaning", "matchEnMeaning"),
        ("krMeaningInput", "enMeaningInput"),
        ("krMeaningOption", "enMeaningOption"),
        ("krMeaning", "enMeaning"),
        ("kr-meaning-badge", "en-meaning-badge"),
        ("kr-badge", "en-badge"),
        ("krBadgeHtml", "enBadgeHtml"),
        ("isJapanese", "isWork"),
    )
    for old, new in field_replacements:
        source = replace_required(source, old, new)
    source = replace_required(
        source,
        "const contentFields = new Set(['word', 'reading', 'meaning', 'partOfSpeech', 'example', 'exampleTrans', 'examples', 'notes', 'userNote', 'pronunciationNote']);",
        "const contentFields = new Set(['word', 'reading', 'meaning', 'partOfSpeech', 'example', 'exampleTrans', 'examples', 'notes', 'userNote', 'pronunciationNote', 'enMeaning']);",
    )

    text_replacements = (
        ("<title>卡欧随身日语单词本 JP v5.0</title>", "<title>卡欧随身韩语 IT 术语单词本 WORK v5.0</title>"),
        ('<meta name="apple-mobile-web-app-title" content="卡欧每天学JP💪">', '<meta name="apple-mobile-web-app-title" content="卡欧每天学WORK💪">'),
        ("随身日语单词本 - iOS Mobile Design System", "随身韩语 IT 术语单词本 - iOS Mobile Design System"),
        ("卡欧每天学JP💪", "卡欧每天学WORK💪"),
        ("/* JP 特有韩文对应表达徽章样式 (enMeaning) */", "/* WORK 特有英文对应表达徽章样式 (enMeaning) */"),
        ("韩文对应表达", "英文对应表达"),
        ("韩文释义", "英文释义"),
        ("如：행복하다，기쁘다", "如：Shard / Thread Pinning"),
        ("Japanese_Vocab", "Work_Vocab"),
        ("日中", "韩中"),
        ("日语", "韩语"),
        ("日文", "韩文"),
        ("日本語", "韩语"),
        ("假名", "发音"),
    )
    for old, new in text_replacements:
        if old in source:
            source = source.replace(old, new)

    source = source.replace("添加韩语单词", "添加韩语术语")
    source = source.replace("保存韩语单词", "保存韩语术语")
    source = source.replace("韩语单词 / 词组", "韩语 IT 术语 / 词组")
    source = source.replace("搜索韩语单词、发音、中文或英文释义...", "搜索韩语 IT 术语、发音、中文或英文释义...")
    source = source.replace("搜索当前词库中的韩语表达", "搜索当前词库中的韩语术语")
    source = source.replace("发音 / 罗马音标注", "发音标注")
    source = source.replace("如：haeng-bok-ha-da（系统自动添加 [ ]）", "如：샤드（系统自动添加 [ ]）")
    source = source.replace("如：행복하다 / 설레다 / 응원하다", "如：샤드 / 스레드 피닝 / 헬스 체크")
    source = source.replace("如：幸福的，快乐的", "如：分片；线程固定；健康检查")
    source = source.replace("韩语词库备份与 HTML 导出", "WORK 术语词库备份与 HTML 导出")
    source = source.replace("韩语单词", "韩语术语")
    source = source.replace(
        "随身韩语术语本 - iOS Mobile Design System",
        "随身韩语 IT 术语单词本 - iOS Mobile Design System",
    )
    source = replace_required(
        source,
        "先选择词条范围，再勾选需要的列；默认勾选单词、词性、释义和第一组例句。",
        "先选择词条范围，再勾选需要的列；默认勾选单词、词性、中文释义、英文释义和第一组例句。",
    )
    source = replace_required(
        source,
        "选择导出列（默认勾选前四列，可取消）",
        "选择导出列（默认勾选前五列，可取消）",
    )
    source = replace_required(
        source,
        'console.log("JP words list is empty! Auto loading sample cards...");',
        'console.log("WORK terms list is empty; keeping the initial library empty.");',
    )
    source = replace_required(
        source,
        'console.log("Executing fail-safe DOM hard-render for 465 cards...");',
        'console.log("Executing fail-safe DOM render for 0 WORK terms...");',
    )

    # Persist Korean example sources under the same `kr` key used by KR.
    source = regex_replace_required(source, r"\.jp\b", ".kr")
    source = regex_replace_required(source, r"(?<![A-Za-z0-9_])jp:", "kr:")
    source = replace_required(
        source,
        "item.example || item.kr || item.kr || item.korean || item.japanese || ''",
        "item.example || item.kr || item.korean || ''",
    )

    repair_start = source.index("window.WORK_CONTENT_REPAIRS = Object.freeze({")
    repair_end = source.index("function applyWorkContentRepairs", repair_start)
    source = source[:repair_start] + "window.WORK_CONTENT_REPAIRS = Object.freeze({});\n\n" + source[repair_end:]

    source = clear_built_in_data(source)

    source = replace_required(
        source,
        "    const filename = this.STORAGE_KEY.includes('kr') ? 'standalone_work_vocab.html' : 'standalone_work_vocab.html';",
        "    const filename = 'standalone_work_vocab.html';",
    )

    # The generated WORK artifact must never retain JP's field or identity.
    forbidden = (
        "class JpVocabApp",
        "this.RESOURCE_LANGUAGE = 'jp'",
        "createSupabaseSyncMethods('jp')",
        "inputKrMeaning",
        "krMeaning",
        "standalone_jp_vocab.html",
        "evie_jp_vocab",
        "ja-JP",
        "['jpn', 'chi_sim']",
        "JP words list is empty",
        "465 cards",
        "item.japanese",
        "jp_",
    )
    leftovers = [token for token in forbidden if token in source]
    if leftovers:
        raise ValueError(f"WORK artifact still contains forbidden identity tokens: {leftovers}")

    required = (
        "class WorkVocabApp",
        "this.RESOURCE_LANGUAGE = 'work'",
        "createSupabaseSyncMethods('work')",
        "inputEnMeaning",
        "enMeaning",
        "excelExportEnMeaningOption",
        "this.EXAMPLE_OCR_LANGUAGES = ['kor', 'chi_sim'];",
        "utterance.lang = 'ko-KR';",
        "卡欧每天学WORK💪",
        "当前 WORK 术语词库为空，可新增词条",
        "搜索韩语 IT 术语、发音、中文或英文释义...",
        '<span id="count-learning">0</span>',
        '<span id="count-all">0</span>',
        "window.WORK_NOTE_ADDITIONS = [];",
        "const samples = [];",
        "var fallbackWords = [];",
    )
    missing = [token for token in required if token not in source]
    if missing:
        raise ValueError(f"WORK artifact is missing required tokens: {missing}")

    source = "\n".join(line.rstrip() for line in source.splitlines()) + "\n"
    TARGET.write_text(source, encoding="utf-8", newline="\n")
    print(f"Built {TARGET.name} as an empty Korean IT-term vocabulary app")


if __name__ == "__main__":
    main()
