#!/usr/bin/env python3
"""Build the standalone WORK IT-term vocabulary app from the JP UI baseline."""

from __future__ import annotations

import argparse
import collections
import hashlib
import html
import json
import re
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "standalone_jp_vocab.html"
TARGET = ROOT / "standalone_work_vocab.html"
SEED_DATA = ROOT / "data" / "work_vocab_seed.json"

EXPECTED_SOURCE_SHA256 = "ecaac89dd6d62655e8b40e89c20eb25e3d552fa18b9681810215462898f12b59"
EXPECTED_WORKSHEET = "★IT常用★"
FIRST_DATA_ROW = 1
LAST_DATA_ROW = 2957
EXPECTED_RAW_ROWS = 2817
EXPECTED_SKIPPED_ROWS = 140
EXPECTED_DUPLICATE_GROUPS = 78
EXPECTED_MERGED_DUPLICATE_ROWS = 85
EXPECTED_ENTRY_COUNT = 2732
EXPECTED_BLANK_MEANING_COUNT = 189
EXPECTED_BLANK_EN_MEANING_COUNT = 487
IMPORT_CREATED_AT_BASE = 1797552000000
SOURCE_KIND = "userSpreadsheetImport"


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


def normalize_spreadsheet_cell(value: object) -> str:
    if value is None:
        return ""
    normalized = str(value).replace("\r\n", "\n").replace("\r", "\n")
    return "/".join(segment.strip() for segment in normalized.split("\n") if segment.strip())


def stable_append(values: list[str], value: str) -> None:
    if value and value not in values:
        values.append(value)


def import_seed_workbook(workbook_path: Path) -> dict[str, Any]:
    try:
        import openpyxl
    except ImportError as error:  # pragma: no cover - only used for an explicit import command
        raise RuntimeError("Importing the WORK workbook requires openpyxl") from error

    workbook_bytes = workbook_path.read_bytes()
    workbook_sha256 = hashlib.sha256(workbook_bytes).hexdigest()
    if workbook_sha256 != EXPECTED_SOURCE_SHA256:
        raise ValueError(
            f"Unexpected workbook SHA-256: {workbook_sha256}; expected {EXPECTED_SOURCE_SHA256}"
        )

    workbook = openpyxl.load_workbook(workbook_path, data_only=False, read_only=False)
    if EXPECTED_WORKSHEET not in workbook.sheetnames:
        raise ValueError(f"Workbook is missing worksheet {EXPECTED_WORKSHEET!r}")
    sheet = workbook[EXPECTED_WORKSHEET]

    grouped: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()
    raw_rows_with_word = 0
    skipped_rows = 0
    for source_row in range(FIRST_DATA_ROW, LAST_DATA_ROW + 1):
        word = normalize_spreadsheet_cell(sheet.cell(source_row, 3).value)
        if not word:
            skipped_rows += 1
            continue
        raw_rows_with_word += 1
        meaning = normalize_spreadsheet_cell(sheet.cell(source_row, 1).value)
        en_meaning = normalize_spreadsheet_cell(sheet.cell(source_row, 2).value)
        group = grouped.setdefault(
            word,
            {
                "firstSourceRow": source_row,
                "sourceRows": [],
                "meanings": [],
                "enMeanings": [],
            },
        )
        group["sourceRows"].append(source_row)
        stable_append(group["meanings"], meaning)
        stable_append(group["enMeanings"], en_meaning)

    entries: list[dict[str, Any]] = []
    for word, group in grouped.items():
        first_source_row = int(group["firstSourceRow"])
        entries.append(
            {
                "id": f"work_benkyou_{first_source_row:04d}",
                "word": word,
                "reading": "",
                "meaning": "/".join(group["meanings"]),
                "enMeaning": "/".join(group["enMeanings"]),
                "partOfSpeech": "",
                "tags": [],
                "example": "",
                "exampleTrans": "",
                "examples": [],
                "mastered": False,
                "reviewCount": 0,
                "rating": 0,
                # Higher timestamps for earlier rows preserve the workbook order
                # under the application's default newest-to-oldest sort.
                "createdAt": IMPORT_CREATED_AT_BASE + (LAST_DATA_ROW - first_source_row),
                "contentRevision": 1,
                "sourceKind": SOURCE_KIND,
                "sourceRows": group["sourceRows"],
                "manualSimilarWordIds": [],
                "hiddenSimilarWordIds": [],
                "autoSimilarWordIds": [],
            }
        )

    duplicate_groups = sum(len(entry["sourceRows"]) > 1 for entry in entries)
    merged_duplicate_rows = sum(len(entry["sourceRows"]) - 1 for entry in entries)
    payload = {
        "manifest": {
            "schemaVersion": 1,
            "sourceKind": SOURCE_KIND,
            "sourceWorkbook": workbook_path.name,
            "sourceWorkbookSha256": workbook_sha256,
            "worksheet": EXPECTED_WORKSHEET,
            "firstDataRow": FIRST_DATA_ROW,
            "lastDataRow": LAST_DATA_ROW,
            "columnMapping": {"A": "meaning", "B": "enMeaning", "C": "word"},
            "ignoredColumns": ["D-and-later"],
            "lineNormalization": "normalize-CRLF-and-CR-to-LF-trim-non-empty-segments-join-in-source-order",
            "multilineDelimiter": "/",
            "rawRowsWithNonEmptyWord": raw_rows_with_word,
            "skippedRowsWithEmptyWord": skipped_rows,
            "duplicateWordGroups": duplicate_groups,
            "mergedDuplicateRows": merged_duplicate_rows,
            "outputWordCount": len(entries),
            "blankMeaningCount": sum(not entry["meaning"] for entry in entries),
            "blankEnMeaningCount": sum(not entry["enMeaning"] for entry in entries),
            "duplicateMerge": "stable-source-order-deduplicate-non-empty-meaning-and-enMeaning-then-join-with-slash",
            "defaultMastered": False,
            "preserveNonKoreanWordContent": True,
            "allowedEmptyFields": [
                "meaning",
                "enMeaning",
                "reading",
                "partOfSpeech",
                "examples",
                "example",
                "exampleTrans",
            ],
        },
        "entries": entries,
    }
    validate_seed_payload(payload)
    return payload


def validate_seed_payload(payload: dict[str, Any]) -> list[dict[str, Any]]:
    manifest = payload.get("manifest")
    entries = payload.get("entries")
    if not isinstance(manifest, dict) or not isinstance(entries, list):
        raise ValueError("WORK seed data must contain manifest and entries")

    expected_manifest = {
        "schemaVersion": 1,
        "sourceKind": SOURCE_KIND,
        "sourceWorkbook": "べんきょう 副本.xlsx",
        "sourceWorkbookSha256": EXPECTED_SOURCE_SHA256,
        "worksheet": EXPECTED_WORKSHEET,
        "firstDataRow": FIRST_DATA_ROW,
        "lastDataRow": LAST_DATA_ROW,
        "columnMapping": {"A": "meaning", "B": "enMeaning", "C": "word"},
        "ignoredColumns": ["D-and-later"],
        "lineNormalization": "normalize-CRLF-and-CR-to-LF-trim-non-empty-segments-join-in-source-order",
        "multilineDelimiter": "/",
        "rawRowsWithNonEmptyWord": EXPECTED_RAW_ROWS,
        "skippedRowsWithEmptyWord": EXPECTED_SKIPPED_ROWS,
        "duplicateWordGroups": EXPECTED_DUPLICATE_GROUPS,
        "mergedDuplicateRows": EXPECTED_MERGED_DUPLICATE_ROWS,
        "outputWordCount": EXPECTED_ENTRY_COUNT,
        "blankMeaningCount": EXPECTED_BLANK_MEANING_COUNT,
        "blankEnMeaningCount": EXPECTED_BLANK_EN_MEANING_COUNT,
        "duplicateMerge": "stable-source-order-deduplicate-non-empty-meaning-and-enMeaning-then-join-with-slash",
        "defaultMastered": False,
        "preserveNonKoreanWordContent": True,
        "allowedEmptyFields": [
            "meaning",
            "enMeaning",
            "reading",
            "partOfSpeech",
            "examples",
            "example",
            "exampleTrans",
        ],
    }
    if manifest != expected_manifest:
        raise ValueError(f"WORK seed manifest mismatch: {manifest!r}")
    if len(entries) != EXPECTED_ENTRY_COUNT:
        raise ValueError(f"Expected {EXPECTED_ENTRY_COUNT} WORK entries, found {len(entries)}")

    ids: set[str] = set()
    words: set[str] = set()
    previous_first_row = 0
    source_row_count = 0
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("Every WORK seed entry must be an object")
        entry_id = str(entry.get("id") or "")
        word = str(entry.get("word") or "")
        source_rows = entry.get("sourceRows")
        if not isinstance(source_rows, list) or not source_rows or source_rows != sorted(set(source_rows)):
            raise ValueError(f"Invalid sourceRows for {entry_id!r}")
        first_source_row = int(source_rows[0])
        if entry_id != f"work_benkyou_{first_source_row:04d}":
            raise ValueError(f"Unstable WORK seed ID {entry_id!r}")
        if first_source_row <= previous_first_row:
            raise ValueError("WORK seed entries must preserve first-source-row order")
        previous_first_row = first_source_row
        source_row_count += len(source_rows)
        if not word or entry_id in ids or word in words:
            raise ValueError(f"Duplicate or empty WORK seed identity: {entry_id!r} / {word!r}")
        ids.add(entry_id)
        words.add(word)
        for field in ("word", "meaning", "enMeaning"):
            value = entry.get(field)
            if not isinstance(value, str) or "\r" in value or "\n" in value:
                raise ValueError(f"Unnormalized {field} in {entry_id!r}")
        expected_empty_lists = (
            "tags",
            "examples",
            "manualSimilarWordIds",
            "hiddenSimilarWordIds",
            "autoSimilarWordIds",
        )
        if any(entry.get(field) != [] for field in expected_empty_lists):
            raise ValueError(f"Imported relationship/example fields must be empty for {entry_id!r}")
        if any(entry.get(field) != "" for field in ("reading", "partOfSpeech", "example", "exampleTrans")):
            raise ValueError(f"Imported sparse text fields must remain empty for {entry_id!r}")
        if (
            entry.get("sourceKind") != SOURCE_KIND
            or entry.get("mastered") is not False
            or entry.get("reviewCount") != 0
            or entry.get("rating") != 0
            or entry.get("contentRevision") != 1
        ):
            raise ValueError(f"Invalid imported defaults for {entry_id!r}")

    if source_row_count != EXPECTED_RAW_ROWS:
        raise ValueError(f"Expected {EXPECTED_RAW_ROWS} source row references, found {source_row_count}")
    if sum(not entry["meaning"] for entry in entries) != EXPECTED_BLANK_MEANING_COUNT:
        raise ValueError("Unexpected blank WORK meaning count")
    if sum(not entry["enMeaning"] for entry in entries) != EXPECTED_BLANK_EN_MEANING_COUNT:
        raise ValueError("Unexpected blank WORK English meaning count")
    if sum(len(entry["sourceRows"]) > 1 for entry in entries) != EXPECTED_DUPLICATE_GROUPS:
        raise ValueError("Unexpected duplicate WORK word group count")
    if sum(len(entry["sourceRows"]) - 1 for entry in entries) != EXPECTED_MERGED_DUPLICATE_ROWS:
        raise ValueError("Unexpected merged duplicate WORK row count")
    return entries


def load_seed_payload() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    payload = json.loads(SEED_DATA.read_text(encoding="utf-8"))
    return payload, validate_seed_payload(payload)


def script_safe_json(value: object, *, indent: int = 2) -> str:
    if isinstance(value, list):
        # One compact object per line keeps a 2,732-card standalone page
        # reviewable without producing either one giant line or 100k+ lines.
        serialized = "[\n" + ",\n".join(
            "  " + json.dumps(item, ensure_ascii=False, separators=(",", ":")) for item in value
        ) + "\n]"
    else:
        serialized = json.dumps(value, ensure_ascii=False, indent=indent)
    serialized = serialized.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    if "<" in serialized or "\u2028" in serialized or "\u2029" in serialized:
        raise ValueError("WORK seed JSON is not safe for an inline script literal")
    return serialized


def render_static_seed_cards(entries: list[dict[str, Any]]) -> str:
    cards: list[str] = []
    for entry in entries[:20]:
        entry_id = str(entry["id"])
        word = str(entry["word"])
        meaning = str(entry["meaning"])
        en_meaning = str(entry["enMeaning"])
        safe_id = html.escape(entry_id, quote=True)
        safe_word = html.escape(word, quote=True)
        safe_meaning = html.escape(meaning, quote=True)
        safe_en_meaning = html.escape(en_meaning, quote=True)
        js_id = html.escape(json.dumps(entry_id, ensure_ascii=False), quote=True)
        js_word = html.escape(json.dumps(word, ensure_ascii=False), quote=True)
        en_badge = f'<span class="en-meaning-badge">{safe_en_meaning}</span>' if en_meaning else ""
        cards.append(
            f'''<div class="word-card" data-id="{safe_id}" onclick="(window.app||window.vocabApp).showDetailModal({js_id})" style="cursor:pointer;">
          <div class="word-header">
            <div class="word-title-group">
              <span class="word-text">{safe_word}</span>
              {en_badge}
            </div>
          </div>
          <div class="word-meaning">{safe_meaning}</div>
          <div class="word-footer" onclick="event.stopPropagation()">
            <div class="word-tags" onclick="event.stopPropagation()"><button class="add-tag-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).showInlineTagInput(event, {js_id})">+</button></div>
            <div class="card-actions" onclick="event.stopPropagation()">
              <button class="action-btn speak-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).speakWord({js_word})" title="韩语发音">🔊</button>
              <button class="action-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).editWord({js_id})" title="编辑">✏️</button>
              <button class="action-btn" onclick="event.stopPropagation(); (window.app||window.vocabApp).deleteWord({js_id})" title="删除">🗑️</button>
            </div>
          </div>
        </div>'''
        )
    return "\n".join(cards)


def inject_built_in_data(source: str, entries: list[dict[str, Any]]) -> str:
    migration_fragments = (
        "const stableIdOnlySeedMigration = samples.some(item => item && item.sourceKind === 'userSpreadsheetImport');",
        "if (!stableIdOnlySeedMigration) {",
        "(!stableIdOnlySeedMigration && deletedWords.has(item.word))",
        "const wordMatchIndex = stableIdOnlySeedMigration ? -1",
        "const idx = idMatchIndex !== -1 ? idMatchIndex : wordMatchIndex;",
        "const isProvenSpreadsheetSeed = !stableIdOnlySeedMigration || old.sourceKind === item.sourceKind;",
    )
    if not all(fragment in source for fragment in migration_fragments):
        raise ValueError("JP baseline is missing stable-ID-only spreadsheet seed migration protection")
    entries_json = script_safe_json(entries)
    source = replace_array(source, "window.WORK_NOTE_ADDITIONS = [")
    source = replace_array(source, "    const samples = [", entries_json)
    source = replace_array(source, "        var fallbackWords = [", entries_json)

    fallback_marker = "        var fallbackWords = "
    _fallback_start, fallback_end = find_array_end(source, fallback_marker)
    normalize_start = source.index("        function normalizeFallbackReadings", fallback_end)
    source = source[:fallback_end] + ";\n\n" + source[normalize_start:]

    list_start_marker = '        <div id="wordList" class="word-list">'
    list_start = source.index(list_start_marker) + len(list_start_marker)
    pagination_start = source.index('      <div id="paginationBar"', list_start)
    static_cards = render_static_seed_cards(entries)
    source = source[:list_start] + "\n" + static_cards + "\n      </div>\n" + source[pagination_start:]

    source = replace_required(
        source,
        '<span id="count-learning">494</span>',
        f'<span id="count-learning">{len(entries)}</span>',
    )
    source = replace_required(
        source,
        '<span id="count-all">494</span>',
        f'<span id="count-all">{len(entries)}</span>',
    )

    # Keep the WORK review shell structurally identical to JP without leaking
    # JP's demo term or example into the initial page before a review starts.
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


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--import-xlsx",
        type=Path,
        help="Regenerate data/work_vocab_seed.json from the audited source workbook before building",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.import_xlsx:
        payload = import_seed_workbook(args.import_xlsx.resolve())
        SEED_DATA.parent.mkdir(parents=True, exist_ok=True)
        SEED_DATA.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(f"Imported {len(payload['entries'])} audited WORK terms into {SEED_DATA.relative_to(ROOT)}")

    _seed_payload, seed_entries = load_seed_payload()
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
        f'console.log("WORK terms list is empty; loading {len(seed_entries)} built-in seed terms.");',
    )
    source = replace_required(
        source,
        'console.log("Executing fail-safe DOM hard-render for 465 cards...");',
        f'console.log("Executing fail-safe DOM render for {len(seed_entries)} WORK terms...");',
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

    source = inject_built_in_data(source, seed_entries)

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
        "搜索韩语 IT 术语、发音、中文或英文释义...",
        f'<span id="count-learning">{len(seed_entries)}</span>',
        f'<span id="count-all">{len(seed_entries)}</span>',
        "window.WORK_NOTE_ADDITIONS = [];",
        f'"id":"{seed_entries[0]["id"]}"',
        f'"id":"{seed_entries[-1]["id"]}"',
        f'data-id="{seed_entries[0]["id"]}"',
        f'loading {len(seed_entries)} built-in seed terms',
        f'fail-safe DOM render for {len(seed_entries)} WORK terms',
    )
    missing = [token for token in required if token not in source]
    if missing:
        raise ValueError(f"WORK artifact is missing required tokens: {missing}")

    source = "\n".join(line.rstrip() for line in source.splitlines()) + "\n"
    TARGET.write_text(source, encoding="utf-8", newline="\n")
    print(f"Built {TARGET.name} with {len(seed_entries)} Korean IT-term seed cards")


if __name__ == "__main__":
    main()
