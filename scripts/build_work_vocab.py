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


def replace_exact(source: str, old: str, new: str, expected: int = 1) -> str:
    count = source.count(old)
    if count != expected:
        raise ValueError(f"Expected exactly {expected} occurrence(s) of {old!r}, found {count}")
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


def apply_work_optional_field_contract(source: str) -> str:
    """Apply WORK-only sparse-card behavior without weakening the JP baseline."""

    # WORK is the only profile whose manual editor permits every user-facing
    # field to be empty. Keep native validation disabled as well as removing
    # required decorations, so pointer, keyboard, and scripted saves agree.
    source = replace_exact(source, '<form id="wordForm">', '<form id="wordForm" novalidate>')
    source = replace_exact(
        source,
        'class="form-group required-field"',
        'class="form-group"',
        expected=3,
    )
    form_markup_replacements = (
        (
            '<label class="form-label" for="inputWord">韩语 IT 术语 / 词组 * <span class="required-badge">必填</span></label>',
            '<label class="form-label" for="inputWord">韩语 IT 术语 / 词组</label>',
        ),
        (
            '<label class="form-label" for="inputMeaning">中文释义 * <span class="required-badge">必填</span></label>',
            '<label class="form-label" for="inputMeaning">中文释义</label>',
        ),
        (
            '<label class="form-label" for="inputPartOfSpeech">单词词性 *（可多选） <span class="required-badge">必填</span></label>',
            '<label class="form-label" for="inputPartOfSpeech">单词词性（可多选）</label>',
        ),
        (
            'id="inputWord" class="form-input" placeholder="如：샤드 / 스레드 피닝 / 헬스 체크" required>',
            'id="inputWord" class="form-input" placeholder="如：샤드 / 스레드 피닝 / 헬스 체크">',
        ),
        (
            'id="inputMeaning" class="form-input" placeholder="如：分片；线程固定；健康检查" required>',
            'id="inputMeaning" class="form-input" placeholder="如：分片；线程固定；健康检查">',
        ),
        (
            'onblur="setTimeout(() => { if(window.app) window.app.closePartOfSpeechOptions(); }, 120)" required>',
            'onblur="setTimeout(() => { if(window.app) window.app.closePartOfSpeechOptions(); }, 120)">',
        ),
        (
            '<textarea class="form-input example-pair-input example-source-input" rows="1" autocomplete="off" required></textarea>',
            '<textarea class="form-input example-pair-input example-source-input" rows="1" autocomplete="off"></textarea>',
        ),
        (
            '<textarea class="form-input example-pair-input example-translation-input" rows="1" autocomplete="off" required></textarea>',
            '<textarea class="form-input example-pair-input example-translation-input" rows="1" autocomplete="off"></textarea>',
        ),
    )
    for old, new in form_markup_replacements:
        source = replace_exact(source, old, new)

    source = replace_exact(
        source,
        """    if (!wordText || !meaning || !partOfSpeech) {
      this.showToast('请填写韩语术语、词性与释义');
      return false;
    }

""",
        "",
    )
    source = replace_exact(
        source,
        """    if (collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))) {
      this.showToast('每条例句都需要同时填写韩语原句与中文翻译');
      return false;
    }
    const examplePairs = collectedExamplePairs.filter(pair => pair.example && pair.trans);""",
        """    const examplePairs = collectedExamplePairs.filter(pair => pair.example || pair.trans);""",
    )

    # Empty part-of-speech is a stable WORK value, not a signal to migrate the
    # first custom tag into partOfSpeech. Apply the same rule to fail-safe data.
    source = replace_exact(
        source,
        "const partOfSpeechValues = existingPartOfSpeechValues.length ? existingPartOfSpeechValues : sourceTags.slice(0, 1);",
        "const partOfSpeechValues = existingPartOfSpeechValues;",
    )
    source = replace_exact(
        source,
        "const customTagSource = existingPartOfSpeechValues.length ? sourceTags : sourceTags.slice(1);",
        "const customTagSource = sourceTags;",
    )
    source = replace_exact(
        source,
        "var partOfSpeechValues = existingPartOfSpeechValues.length ? Array.from(new Set(existingPartOfSpeechValues)) : sourceTags.slice(0, 1);",
        "var partOfSpeechValues = Array.from(new Set(existingPartOfSpeechValues));",
    )
    source = replace_exact(
        source,
        "var customTags = existingPartOfSpeechValues.length ? sourceTags : sourceTags.slice(1);",
        "var customTags = sourceTags;",
    )

    # Structured examples already preserve empty sides. Legacy parallel text
    # fields must retain row indexes too, otherwise translation-only rows shift.
    source = replace_exact(
        source,
        r"""    let exLines = rawEx.split(/\n+/).map(s => s.trim()).filter(Boolean);
    let trLines = rawTr.split(/\n+/).map(s => s.trim()).filter(Boolean);

    // 3. 智能翻译对齐：如果例句切出了多行，而翻译未换行只有 1 行但包含句号 '。'
    if (exLines.length > 1 && trLines.length === 1) {
      let splitTr = trLines[0].split(/(?<=。)/).map(s => s.trim()).filter(Boolean);
      if (splitTr.length === exLines.length) {
        trLines = splitTr;
      }
    }

    return exLines.map((ex, idx) => ({
      example: ex,
      trans: trLines[idx] || ''
    }));""",
        r"""    let exLines = rawEx.split(/\n/).map(s => s.trim());
    let trLines = rawTr.split(/\n/).map(s => s.trim());

    // 3. 智能翻译对齐：如果例句切出了多行，而翻译未换行只有 1 行但包含句号 '。'
    if (exLines.length > 1 && trLines.length === 1) {
      let splitTr = trLines[0].split(/(?<=。)/).map(s => s.trim()).filter(Boolean);
      if (splitTr.length === exLines.length) {
        trLines = splitTr;
      }
    }

    const rowCount = Math.max(exLines.length, trLines.length);
    return Array.from({ length: rowCount }, (_, idx) => ({
      example: exLines[idx] || '',
      trans: trLines[idx] || ''
    })).filter(pair => pair.example || pair.trans);""",
    )
    source = replace_exact(
        source,
        "parsed.map(item => item.example).filter(Boolean).join('\\n')",
        "parsed.map(item => item.example).join('\\n')",
        expected=2,
    )
    source = replace_exact(
        source,
        "parsed.map(item => item.trans).filter(Boolean).join('\\n')",
        "parsed.map(item => item.trans).join('\\n')",
        expected=2,
    )

    source = replace_exact(
        source,
        """      const exampleHtml = firstEx && firstEx.example ? `
        <div class="word-example-preview">
          <div class="ex-preview-text">${this.highlightSearchMatch(firstEx.example)}</div>
          ${firstEx.trans ? `<div class="ex-preview-trans">${this.highlightSearchMatch(firstEx.trans)}</div>` : ''}
        </div>
      ` : '';""",
        """      const exampleHtml = firstEx && (firstEx.example || firstEx.trans) ? `
        <div class="word-example-preview">
          ${firstEx.example ? `<div class="ex-preview-text">${this.highlightSearchMatch(firstEx.example)}</div>` : ''}
          ${firstEx.trans ? `<div class="ex-preview-trans">${this.highlightSearchMatch(firstEx.trans)}</div>` : ''}
        </div>
      ` : '';""",
    )

    # Empty words remain empty in data. A display-only label keeps such cards
    # editable and distinguishable without leaking into search/export/sync.
    source = replace_exact(
        source,
        """  renderPartOfSpeechLabel(word) {""",
        """  getWordDisplayText(word) {
    const value = String(word?.word || '').trim();
    return value || '（空白词条）';
  }

  renderPartOfSpeechLabel(word) {""",
    )
    source = replace_exact(
        source,
        "this.escapeHtml(word.word)",
        "this.escapeHtml(this.getWordDisplayText(word))",
        expected=6,
    )
    display_replacements = (
        (
            'aria-label="${this.escapeHtml(w.word)}，可直接拖动排序"',
            'aria-label="${this.escapeHtml(this.getWordDisplayText(w))}，可直接拖动排序"',
        ),
        (
            'aria-label="从当前词的相近表达中删除 ${this.escapeHtml(w.word)}"',
            'aria-label="从当前词的相近表达中删除 ${this.escapeHtml(this.getWordDisplayText(w))}"',
        ),
        (
            '<span class="similar-word-text" style="font-size:15px; font-weight:700; color:var(--text-primary);">${this.escapeHtml(w.word)}</span>',
            '<span class="similar-word-text" style="font-size:15px; font-weight:700; color:var(--text-primary);">${this.escapeHtml(this.getWordDisplayText(w))}</span>',
        ),
        (
            '<span class="word-text">${this.highlightSearchMatch(w.word)}</span>',
            '<span class="word-text">${this.highlightSearchMatch(this.getWordDisplayText(w))}</span>',
        ),
        (
            "    document.getElementById('detailWord').textContent = word.word;",
            "    const detailWord = document.getElementById('detailWord');\n    if (detailWord) detailWord.textContent = this.getWordDisplayText(word);",
        ),
        (
            "      setText('cardFrontWord', word.word);",
            "      setText('cardFrontWord', this.getWordDisplayText(word));",
        ),
        (
            "    setText('cardBackAnswerWord', word.word || '');",
            "    setText('cardBackAnswerWord', this.getWordDisplayText(word));",
        ),
    )
    for old, new in display_replacements:
        source = replace_exact(source, old, new)

    source = replace_exact(
        source,
        """  resolveReviewQuestionMode(word) {
    const mixedModes = ['recognition', 'meaning-input', 'example-cloze'];
    let mode = this.reviewQuestionMode === 'mixed'
      ? mixedModes[this.currentReviewIndex % mixedModes.length]
      : this.reviewQuestionMode;
    if (mode === 'example-cloze' && !this.getReviewCloze(word)) mode = 'meaning-input';
    return mode;
  }""",
        """  resolveReviewQuestionMode(word) {
    if (!String(word?.word || '').trim()) return 'recognition';
    const mixedModes = ['recognition', 'meaning-input', 'example-cloze'];
    let mode = this.reviewQuestionMode === 'mixed'
      ? mixedModes[this.currentReviewIndex % mixedModes.length]
      : this.reviewQuestionMode;
    if (mode === 'example-cloze' && !this.getReviewCloze(word)) mode = 'meaning-input';
    if (mode === 'meaning-input' && !String(word?.meaning || '').trim()) mode = 'recognition';
    return mode;
  }""",
    )
    source = replace_exact(
        source,
        """  speakWord(text) {
    if (!('speechSynthesis' in window)) {
      this.showToast('当前浏览器不支持语音');
      return;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = 'ko-KR';
    utterance.rate = 0.88;
    window.speechSynthesis.speak(utterance);
  }""",
        """  speakWord(text) {
    const speechText = String(text || '').trim();
    if (!speechText) {
      this.showToast('⚠️ 当前词条没有可朗读内容');
      return false;
    }
    if (!('speechSynthesis' in window)) {
      this.showToast('当前浏览器不支持语音');
      return false;
    }
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(speechText);
    utterance.lang = 'ko-KR';
    utterance.rate = 0.88;
    window.speechSynthesis.speak(utterance);
    return true;
  }""",
    )

    # The Excel first-example cell always reserves source and translation lines
    # when either side exists. Leading/trailing newlines encode a blank side.
    source = replace_exact(
        source,
        """        const firstExample = this.getParsedExamples(word)[0] || { example: '', trans: '' };
        return [String(firstExample.example || '').trim(), String(firstExample.trans || '').trim()].filter(Boolean).join('\\n');""",
        """        const firstExample = this.getParsedExamples(word)[0] || { example: '', trans: '' };
        const example = String(firstExample.example || '').trim();
        const trans = String(firstExample.trans || '').trim();
        return example || trans ? `${example}\\n${trans}` : '';""",
    )

    # Stable IDs make empty visible Excel fields safe. Legacy files without the
    # hidden ID must still provide a non-empty word to locate an existing card.
    source = replace_exact(
        source,
        """      } else {
        const matches = currentByWord.get(visibleWord) || [];
        if (matches.length !== 1) throw new Error(`第 ${item.excelRow} 行无法按单词唯一匹配现有词条`);
        targetId = String(matches[0].id);
      }""",
        """      } else {
        if (!visibleWord) throw new Error(`第 ${item.excelRow} 行的单词不能为空：旧版文件没有稳定词条标识，无法安全定位`);
        const matches = currentByWord.get(visibleWord) || [];
        if (matches.length !== 1) throw new Error(`第 ${item.excelRow} 行无法按单词唯一匹配现有词条`);
        targetId = String(matches[0].id);
      }""",
    )
    source = replace_exact(
        source,
        "return { targetId, excelRow: item.excelRow, values };",
        "return { targetId, excelRow: item.excelRow, values, hasStableId: Boolean(stableId) };",
    )
    source = replace_exact(
        source,
        """        if (key === 'word') {
          const word = value.trim();
          if (!word) throw new Error(`第 ${instruction.excelRow} 行的单词不能为空`);
          target.word = word;
        } else if (key === 'partOfSpeech') {
          const partOfSpeech = this.formatPartOfSpeechValues(value);
          if (!partOfSpeech) throw new Error(`第 ${instruction.excelRow} 行的词性不能为空`);
          target.partOfSpeech = partOfSpeech;
          const partOfSpeechKeys = new Set(this.getPartOfSpeechValues(partOfSpeech).map(item => item.toLowerCase()));
          target.tags = Array.isArray(target.tags) ? target.tags.filter(tag => !partOfSpeechKeys.has(this.normalizeTaxonomyText(tag).toLowerCase())) : [];
        } else if (key === 'meaning') {
          const meaning = value.trim();
          if (!meaning) throw new Error(`第 ${instruction.excelRow} 行的中文释义不能为空`);
          target.meaning = meaning;""",
        """        if (key === 'word') {
          const word = value.trim();
          if (!word && !instruction.hasStableId) throw new Error(`第 ${instruction.excelRow} 行的单词不能为空：旧版文件没有稳定词条标识，无法安全定位`);
          target.word = word;
        } else if (key === 'partOfSpeech') {
          const partOfSpeech = this.formatPartOfSpeechValues(value);
          target.partOfSpeech = partOfSpeech;
          const partOfSpeechKeys = new Set(this.getPartOfSpeechValues(partOfSpeech).map(item => item.toLowerCase()));
          target.tags = Array.isArray(target.tags) ? target.tags.filter(tag => !partOfSpeechKeys.has(this.normalizeTaxonomyText(tag).toLowerCase())) : [];
        } else if (key === 'meaning') {
          target.meaning = value.trim();""",
    )
    source = replace_exact(
        source,
        """            const lines = value.split('\\n');
            const example = String(lines.shift() || '').trim();
            const trans = lines.join('\\n').trim();
            if (!example || !trans) throw new Error(`第 ${instruction.excelRow} 行的例句必须同时包含原句和中文翻译`);
            if (existingPairs.length) existingPairs[0] = { example, trans };""",
        """            const lines = value.split('\\n');
            const example = String(lines.shift() || '').trim();
            const trans = lines.join('\\n').trim();
            if (existingPairs.length) existingPairs[0] = { example, trans };""",
    )

    # JSON backups use IDs as their only identity. Sparse and completely empty
    # cards are valid; records without an ID receive a collision-checked one.
    source = replace_exact(
        source,
        """          imported.forEach(item => {
            if (item.word && item.meaning) {
              if (!this.words.some(w => w.id === item.id || (w.word === item.word && w.meaning === item.meaning))) {
                this.words.unshift({
                  ...item,
                  id: item.id || ('work_' + Date.now() + '_' + Math.random().toString(36).substr(2, 4))
                });
                count++;
              }
            }
          });""",
        """          imported.forEach(item => {
            if (!item || typeof item !== 'object' || Array.isArray(item)) return;
            const requestedId = String(item.id || '').trim();
            if (requestedId && this.words.some(word => String(word?.id || '') === requestedId)) return;
            let stableId = requestedId;
            while (!stableId || this.words.some(word => String(word?.id || '') === stableId)) {
              stableId = 'work_' + Date.now() + '_import_' + Math.random().toString(36).slice(2, 8);
            }
            const examples = Array.isArray(item.examples) ? item.examples.map(pair => ({
              example: String(pair?.example ?? pair?.kr ?? pair?.korean ?? ''),
              trans: String(pair?.trans ?? pair?.cn ?? pair?.chinese ?? pair?.meaning ?? '')
            })).filter(pair => pair.example || pair.trans) : [];
            this.words.unshift({
              ...item,
              id: stableId,
              word: String(item.word ?? ''),
              reading: String(item.reading ?? ''),
              pronunciationNote: String(item.pronunciationNote ?? ''),
              meaning: String(item.meaning ?? ''),
              enMeaning: String(item.enMeaning ?? ''),
              partOfSpeech: String(item.partOfSpeech ?? ''),
              userNote: String(item.userNote ?? ''),
              notes: String(item.notes ?? ''),
              example: String(item.example ?? ''),
              exampleTrans: String(item.exampleTrans ?? ''),
              examples,
              tags: Array.isArray(item.tags) ? item.tags.map(tag => String(tag || '')).filter(Boolean) : [],
              manualSimilarWordIds: Array.isArray(item.manualSimilarWordIds) ? item.manualSimilarWordIds.map(String) : [],
              hiddenSimilarWordIds: Array.isArray(item.hiddenSimilarWordIds) ? item.hiddenSimilarWordIds.map(String) : [],
              autoSimilarWordIds: []
            });
            count++;
          });""",
    )

    form_start = source.index('<form id="wordForm" novalidate>')
    form_end = source.index('</form>', form_start)
    form_markup = source[form_start:form_end]
    if 'required-field' in form_markup or 'required-badge' in form_markup:
        raise ValueError("WORK word form still contains required decorations")
    if re.search(r"\srequired(?:\s|>)", form_markup):
        raise ValueError("WORK word form still contains a native required attribute")

    required_tokens = (
        '<form id="wordForm" novalidate>',
        'const examplePairs = collectedExamplePairs.filter(pair => pair.example || pair.trans);',
        "const partOfSpeechValues = existingPartOfSpeechValues;",
        "var customTags = sourceTags;",
        "getWordDisplayText(word) {",
        "return value || '（空白词条）';",
        "if (!String(word?.word || '').trim()) return 'recognition';",
        "const speechText = String(text || '').trim();",
        "return example || trans ? `${example}\\n${trans}` : '';",
        "hasStableId: Boolean(stableId)",
        "if (!word && !instruction.hasStableId)",
        "if (!visibleWord) throw new Error(`第 ${item.excelRow} 行的单词不能为空：旧版文件没有稳定词条标识，无法安全定位`);",
        "const requestedId = String(item.id || '').trim();",
        "id: stableId,",
        "parsed.map(item => item.example).join('\\n')",
        "firstEx && (firstEx.example || firstEx.trans)",
    )
    missing = [token for token in required_tokens if token not in source]
    if missing:
        raise ValueError(f"WORK optional-field transform is missing required tokens: {missing}")

    forbidden_tokens = (
        'class="form-group required-field"',
        'class="required-badge">必填</span>',
        'collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))',
        'collectedExamplePairs.filter(pair => pair.example && pair.trans)',
        'sourceTags.slice(0, 1)',
        'sourceTags.slice(1)',
        "parsed.map(item => item.example).filter(Boolean).join('\\n')",
        "parsed.map(item => item.trans).filter(Boolean).join('\\n')",
        'if (item.word && item.meaning)',
        "if (!partOfSpeech) throw new Error(`第 ${instruction.excelRow} 行的词性不能为空`);",
        "if (!meaning) throw new Error(`第 ${instruction.excelRow} 行的中文释义不能为空`);",
        'firstEx && firstEx.example ? `',
    )
    leftovers = [token for token in forbidden_tokens if token in source]
    if leftovers:
        raise ValueError(f"WORK optional-field transform retained forbidden tokens: {leftovers}")

    return source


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
        ("this.SIMILAR_SEARCH_SECONDARY_FIELD = null;", "this.SIMILAR_SEARCH_SECONDARY_FIELD = 'enMeaning';"),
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
    source = source.replace("搜索当前词库中的韩语表达", "搜索韩语术语、读音、中文或英文释义")
    source = source.replace("输入单词、读音或释义进行搜索", "输入单词、读音、中文或英文释义进行搜索")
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

    source = apply_work_optional_field_contract(source)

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
