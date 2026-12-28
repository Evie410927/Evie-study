#!/usr/bin/env python3
"""Validate architecture decisions that must stay synchronized across the app."""

from __future__ import annotations

import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
CONTRACT_PATH = PROJECT_ROOT / "config" / "quality-contract.json"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


class AppContractParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[dict[str, object]] = []
        self.pagination: dict[str, object] | None = None
        self.elements_by_id: dict[str, dict[str, object]] = {}
        self.review_options: list[dict[str, object]] = []
        self.page_size_options: list[dict[str, object]] = []
        self._inside_review_select = False
        self._inside_page_size_select = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key: value or "" for key, value in attrs}
        parent = self.stack[-1] if self.stack else None
        parent_children = parent["children"] if parent else []
        previous_sibling_id = parent_children[-1] if parent_children else None
        element_id = attr_map.get("id") or None
        if parent is not None:
            parent_children.append(element_id)

        if element_id == "paginationBar":
            self.pagination = {
                "parent_id": parent.get("id") if parent else None,
                "previous_sibling_id": previous_sibling_id,
                "class": attr_map.get("class", ""),
                "style": attr_map.get("style", ""),
            }

        if element_id:
            self.elements_by_id[element_id] = {
                "tag": tag,
                "parent_id": parent.get("id") if parent else None,
                "previous_sibling_id": previous_sibling_id,
                "attrs": attr_map,
            }

        if tag == "select" and element_id == "reviewRatingSortSelect":
            self._inside_review_select = True
        elif tag == "select" and element_id == "pageSizeSelect":
            self._inside_page_size_select = True
        elif tag == "option" and self._inside_review_select:
            self.review_options.append(
                {
                    "value": attr_map.get("value", ""),
                    "selected": "selected" in attr_map,
                }
            )
        elif tag == "option" and self._inside_page_size_select:
            self.page_size_options.append(
                {
                    "value": attr_map.get("value", ""),
                    "selected": "selected" in attr_map,
                }
            )

        if tag not in {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}:
            self.stack.append({"tag": tag, "id": element_id, "children": []})

    def handle_endtag(self, tag: str) -> None:
        while self.stack:
            element = self.stack.pop()
            if element["tag"] == tag:
                if tag == "select" and element.get("id") == "reviewRatingSortSelect":
                    self._inside_review_select = False
                elif tag == "select" and element.get("id") == "pageSizeSelect":
                    self._inside_page_size_select = False
                break


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def require_file(errors: list[str], relative_path: str) -> Path:
    path = PROJECT_ROOT / relative_path
    if not path.is_file():
        fail(errors, f"缺少契约要求的文件: {relative_path}")
    return path


def extract_literal_json_array(content: str, declaration: str) -> list[object] | None:
    match = re.search(rf"{re.escape(declaration)}\s*=\s*(\[.*?\]);", content, re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(1), strict=False)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, list) else None


def validate_seed_import(
    errors: list[str],
    relative_path: str,
    content: str,
    language_profile: dict[str, object],
) -> None:
    seed_contract = language_profile.get("seedImport")
    if not isinstance(seed_contract, dict):
        return
    if language_profile.get("intentionalEmpty") is not False:
        fail(errors, f"{relative_path}: 非空表格种子 profile 不得继续声明 intentionalEmpty")
    data_file = str(seed_contract.get("dataFile") or "")
    seed_path = require_file(errors, data_file)
    if not seed_path.is_file():
        return
    try:
        seed_document = json.loads(seed_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        fail(errors, f"{data_file}: 无法解析 WORK 表格种子: {error}")
        return
    manifest = seed_document.get("manifest") if isinstance(seed_document, dict) else None
    entries = seed_document.get("entries") if isinstance(seed_document, dict) else None
    if not isinstance(manifest, dict) or not isinstance(entries, list):
        fail(errors, f"{data_file}: 顶层必须包含 manifest 对象与 entries 数组")
        return

    manifest_contract_keys = (
        "sourceKind",
        "sourceWorkbook",
        "sourceWorkbookSha256",
        "worksheet",
        "firstDataRow",
        "lastDataRow",
        "columnMapping",
        "ignoredColumns",
        "lineNormalization",
        "multilineDelimiter",
        "rawRowsWithNonEmptyWord",
        "skippedRowsWithEmptyWord",
        "duplicateWordGroups",
        "mergedDuplicateRows",
        "outputWordCount",
        "blankMeaningCount",
        "blankEnMeaningCount",
        "duplicateMerge",
        "defaultMastered",
        "preserveNonKoreanWordContent",
        "allowedEmptyFields",
    )
    if manifest.get("schemaVersion") != 1:
        fail(errors, f"{data_file}: manifest.schemaVersion 必须为 1")
    for key in manifest_contract_keys:
        if manifest.get(key) != seed_contract.get(key):
            fail(errors, f"{data_file}: manifest.{key} 与质量契约不一致")

    expected_migration_contract = {
        "existingEntryIdentity": "stable-id-only",
        "legacyUnmarkedEntryOwnership": "user-owned",
        "sameWordDifferentId": "preserve-both",
        "existingNonSeedEntryMutation": "forbidden",
        "migrationCreatesDeletionTombstones": False,
        "deletedSeedIdBehavior": "do-not-reinsert",
        "exactSeedIdUpgrade": "only-proven-seed-with-user-protection",
    }
    for key, expected_value in expected_migration_contract.items():
        if seed_contract.get(key) != expected_value:
            fail(errors, f"{relative_path}: seedImport.{key} 必须为 {expected_value!r}")

    migration_fragments = (
        "const stableIdOnlySeedMigration = samples.some(item => item && item.sourceKind === 'userSpreadsheetImport');",
        "if (!stableIdOnlySeedMigration) {",
        "(!stableIdOnlySeedMigration && deletedWords.has(item.word))",
        "const wordMatchIndex = stableIdOnlySeedMigration ? -1",
        "const idx = idMatchIndex !== -1 ? idMatchIndex : wordMatchIndex;",
        "const isProvenSpreadsheetSeed = !stableIdOnlySeedMigration || old.sourceKind === item.sourceKind;",
    )
    if not all(fragment in content for fragment in migration_fragments):
        fail(errors, f"{relative_path}: 缺少 WORK 表格种子的稳定 ID 追加式迁移保护")

    expected_count = int(seed_contract.get("outputWordCount") or 0)
    if expected_count <= 0 or language_profile.get("builtInWordCount") != expected_count or len(entries) != expected_count:
        fail(errors, f"{relative_path}: builtInWordCount、seed outputWordCount 与 entries 数量必须一致且非零")
    samples = extract_literal_json_array(content, "const samples")
    fallback_words = extract_literal_json_array(content, "var fallbackWords")
    if samples != entries or fallback_words != entries:
        fail(errors, f"{relative_path}: literal samples/fallbackWords 必须与版本化 WORK 种子完全一致")
    for element_id in ("count-all", "count-learning"):
        count_match = re.search(rf'id="{element_id}"[^>]*>(\d+)</span>', content)
        if not count_match or int(count_match.group(1)) != expected_count:
            fail(errors, f"{relative_path}: #{element_id} 必须静态显示 {expected_count}")

    allowed_entry_keys = {
        "id", "word", "reading", "meaning", "enMeaning", "partOfSpeech", "tags",
        "example", "exampleTrans", "examples", "mastered", "reviewCount", "rating",
        "manualSimilarWordIds", "hiddenSimilarWordIds", "autoSimilarWordIds",
        "contentRevision", "sourceKind", "sourceRows", "createdAt",
    }
    source_kind = seed_contract.get("sourceKind")
    ids: list[str] = []
    words: list[str] = []
    flattened_rows: list[int] = []
    previous_created_at: int | None = None
    entries_valid = True
    for entry in entries:
        source_rows = entry.get("sourceRows") if isinstance(entry, dict) else None
        if not isinstance(entry, dict) or not isinstance(source_rows, list) or not source_rows:
            entries_valid = False
            break
        if not all(isinstance(row, int) for row in source_rows):
            entries_valid = False
            break
        first_row = source_rows[0]
        created_at = entry.get("createdAt")
        entries_valid = entries_valid and (
            set(entry).issubset(allowed_entry_keys)
            and entry.get("sourceKind") == source_kind == "userSpreadsheetImport"
            and source_rows == sorted(source_rows)
            and entry.get("id") == f"work_benkyou_{first_row:04d}"
            and bool(str(entry.get("word") or "").strip())
            and not any(char in str(entry.get(field) or "") for field in ("word", "meaning", "enMeaning") for char in ("\r", "\n"))
            and entry.get("mastered") is False
            and entry.get("rating") == 0
            and entry.get("reviewCount") == 0
            and entry.get("contentRevision") == 1
            and entry.get("reading") == ""
            and entry.get("partOfSpeech") == ""
            and entry.get("example") == ""
            and entry.get("exampleTrans") == ""
            and entry.get("examples") == []
            and entry.get("tags") == []
            and entry.get("manualSimilarWordIds") == []
            and entry.get("hiddenSimilarWordIds") == []
            and entry.get("autoSimilarWordIds") == []
            and isinstance(created_at, int)
            and (previous_created_at is None or previous_created_at > created_at)
        )
        previous_created_at = created_at if isinstance(created_at, int) else previous_created_at
        ids.append(str(entry.get("id") or ""))
        words.append(str(entry.get("word") or ""))
        flattened_rows.extend(source_rows)
    if not entries_valid:
        fail(errors, f"{data_file}: 词条字段、稳定 ID、稀疏值、来源行或学习中默认状态不符合 ADR-026")
    if len(ids) != len(set(ids)) or len(words) != len(set(words)):
        fail(errors, f"{data_file}: 稳定 ID 与合并后的 word 必须各自唯一")
    if len(flattened_rows) != len(set(flattened_rows)) or len(flattened_rows) != seed_contract.get("rawRowsWithNonEmptyWord"):
        fail(errors, f"{data_file}: sourceRows 必须无重复覆盖全部 C 非空源行")
    first_row = int(seed_contract.get("firstDataRow") or 0)
    last_row = int(seed_contract.get("lastDataRow") or 0)
    if any(row < first_row or row > last_row for row in flattened_rows):
        fail(errors, f"{data_file}: sourceRows 超出契约数据行范围")
    duplicate_groups = sum(1 for entry in entries if len(entry.get("sourceRows") or []) > 1)
    merged_rows = sum(max(0, len(entry.get("sourceRows") or []) - 1) for entry in entries)
    if duplicate_groups != seed_contract.get("duplicateWordGroups") or merged_rows != seed_contract.get("mergedDuplicateRows"):
        fail(errors, f"{data_file}: 重复 C 合并组数或合并行数不符合契约")
    if sum(not str(entry.get("meaning") or "") for entry in entries) != seed_contract.get("blankMeaningCount"):
        fail(errors, f"{data_file}: 空 meaning 数量不符合契约")
    if sum(not str(entry.get("enMeaning") or "") for entry in entries) != seed_contract.get("blankEnMeaningCount"):
        fail(errors, f"{data_file}: 空 enMeaning 数量不符合契约")

    word_list_start = content.find('<div id="wordList" class="word-list">')
    pagination_start = content.find('<div id="paginationBar"', word_list_start)
    static_word_list = content[word_list_start:pagination_start] if word_list_start >= 0 and pagination_start >= 0 else ""
    static_ids = re.findall(r'<div class="word-card" data-id="([^"]+)"', static_word_list)
    if static_ids != ids[:20]:
        fail(errors, f"{relative_path}: 预渲染前 20 张卡必须与 WORK 种子源顺序一致")


def validate_app(errors: list[str], relative_path: str, contract: dict[str, object]) -> None:
    path = require_file(errors, relative_path)
    if not path.is_file():
        return
    content = path.read_text(encoding="utf-8")
    language_profile = contract.get("languageProfiles", {}).get(relative_path, {})
    language_code = str(language_profile.get("code", ""))
    if not language_code:
        fail(errors, f"{relative_path}: 质量契约缺少语言 profile")
    app_class = str(language_profile.get("appClass", ""))
    speech_locale = str(language_profile.get("speechLocale", ""))
    secondary_field = language_profile.get("secondaryMeaningField")
    secondary_title = language_profile.get("secondaryMeaningTitle")
    secondary_input_id = language_profile.get("secondaryMeaningInputId")
    secondary_option_id = language_profile.get("secondaryMeaningOptionId")
    secondary_badge_classes = list(language_profile.get("secondaryMeaningBadgeClasses", []))
    document_title = str(language_profile.get("documentTitle", ""))
    app_title = str(language_profile.get("appTitle", ""))
    if app_class and f"class {app_class}" not in content:
        fail(errors, f"{relative_path}: 应用类应为 {app_class}")
    if speech_locale and f"utterance.lang = '{speech_locale}'" not in content:
        fail(errors, f"{relative_path}: 朗读语言应为 {speech_locale}")
    if document_title and f"<title>{document_title}</title>" not in content:
        fail(errors, f"{relative_path}: 文档标题应为 {document_title!r}")
    if app_title and app_title not in content:
        fail(errors, f"{relative_path}: 页面应用标题应为 {app_title!r}")
    if language_profile.get("intentionalEmpty") is True:
        intentional_empty_tokens = (
            '<span id="count-learning">0</span>',
            '<span id="count-all">0</span>',
            "const samples = [];",
            "var fallbackWords = [];",
        )
        for token in intentional_empty_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 契约声明为空词库，但缺少空数据标记 {token}")
    validate_seed_import(errors, relative_path, content, language_profile)
    parser = AppContractParser()
    parser.feed(content)

    pagination_contract = contract["uiContracts"]["pagination"]
    pagination = parser.pagination
    if pagination is None:
        fail(errors, f"{relative_path}: 缺少 #paginationBar")
    else:
        expected_class = pagination_contract["class"]
        classes = str(pagination["class"]).split()
        checks = {
            "parentId": pagination["parent_id"],
            "previousSiblingId": pagination["previous_sibling_id"],
            "inlineStyle": pagination["style"],
        }
        for key, actual in checks.items():
            expected = pagination_contract[key]
            if actual != expected:
                fail(errors, f"{relative_path}: pagination {key} 应为 {expected!r}，实际为 {actual!r}")
        if expected_class not in classes:
            fail(errors, f"{relative_path}: #paginationBar 缺少类 {expected_class}")

    page_size_select = parser.elements_by_id.get(pagination_contract["pageSizeSelectId"])
    if page_size_select is None:
        fail(errors, f"{relative_path}: 缺少分页条数选择器 #{pagination_contract['pageSizeSelectId']}")
    actual_page_sizes = [int(option["value"]) for option in parser.page_size_options if str(option["value"]).isdigit()]
    if actual_page_sizes != pagination_contract["allowedPageSizes"]:
        fail(errors, f"{relative_path}: 每页条数选项应为 {pagination_contract['allowedPageSizes']}，实际为 {actual_page_sizes}")
    selected_page_sizes = [int(option["value"]) for option in parser.page_size_options if option["selected"] and str(option["value"]).isdigit()]
    if selected_page_sizes != [pagination_contract["defaultPageSize"]]:
        fail(errors, f"{relative_path}: 每页条数默认值应为 {pagination_contract['defaultPageSize']}，实际为 {selected_page_sizes}")
    default_page_size = pagination_contract["defaultPageSize"]
    required_page_size_tokens = (
        f"this.pageSize = {default_page_size};",
        f"this.pageSize = parseInt(e.target.value) || {default_page_size};",
        f"this.pageSize = parseInt(val) || {default_page_size};",
    )
    for token in required_page_size_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 分页条数默认/回退实现缺少 {token}")

    review_contract = contract["uiContracts"]["reviewOrder"]
    actual_values = [option["value"] for option in parser.review_options]
    if actual_values != review_contract["allowed"]:
        fail(errors, f"{relative_path}: 复习排序选项应为 {review_contract['allowed']}，实际为 {actual_values}")
    selected_values = [option["value"] for option in parser.review_options if option["selected"]]
    if selected_values != [review_contract["default"]]:
        fail(errors, f"{relative_path}: 复习默认排序应为 {review_contract['default']}，实际为 {selected_values}")
    if "this.reviewRatingSort = 'createdDesc'" not in content:
        fail(errors, f"{relative_path}: reviewRatingSort 运行时默认值不是 createdDesc")
    if "this.sortReviewWordsBySimilarity(this.reviewList)" in content:
        fail(errors, f"{relative_path}: 仍存在已废止的自动相似表达聚类调用")

    reset_contract = contract["uiContracts"]["partOfSpeechFilterReset"]
    reset_button = parser.elements_by_id.get(reset_contract["buttonId"])
    if reset_button is None:
        fail(errors, f"{relative_path}: 缺少词性筛选重置按钮 #{reset_contract['buttonId']}")
    else:
        if reset_button["parent_id"] != reset_contract["menuId"]:
            fail(errors, f"{relative_path}: 词性筛选重置按钮必须直属 #{reset_contract['menuId']}")
        if reset_button["previous_sibling_id"] != reset_contract["previousSiblingId"]:
            fail(errors, f"{relative_path}: 词性筛选重置按钮必须紧随 #{reset_contract['previousSiblingId']}")
        onclick = str(reset_button["attrs"].get("onclick", ""))
        if reset_contract["action"] not in onclick:
            fail(errors, f"{relative_path}: 词性筛选重置按钮未绑定 {reset_contract['action']}")

    quick_reset_button = parser.elements_by_id.get(reset_contract["quickButtonId"])
    if quick_reset_button is None:
        fail(errors, f"{relative_path}: 缺少收起状态词性快捷重置按钮 #{reset_contract['quickButtonId']}")
    else:
        if quick_reset_button["parent_id"] != reset_contract["quickParentId"]:
            fail(errors, f"{relative_path}: 词性快捷重置按钮必须直属 #{reset_contract['quickParentId']}")
        if quick_reset_button["previous_sibling_id"] != reset_contract["quickPreviousSiblingId"]:
            fail(errors, f"{relative_path}: 词性快捷重置按钮必须紧随 #{reset_contract['quickPreviousSiblingId']}")
        onclick = str(quick_reset_button["attrs"].get("onclick", ""))
        if reset_contract["action"] not in onclick:
            fail(errors, f"{relative_path}: 词性快捷重置按钮未绑定 {reset_contract['action']}")
        if "display:none" not in str(quick_reset_button["attrs"].get("style", "")).replace(" ", ""):
            fail(errors, f"{relative_path}: 词性快捷重置按钮初始状态必须隐藏")
    quick_visibility_token = "quickResetButton.style.display = count > 0 ? 'inline-flex' : 'none';"
    if quick_visibility_token not in content:
        fail(errors, f"{relative_path}: 词性快捷重置按钮未按已选数量显隐")

    tag_reset_contract = contract["uiContracts"]["tagFilterReset"]
    tag_reset_button = parser.elements_by_id.get(tag_reset_contract["buttonId"])
    if tag_reset_button is None:
        fail(errors, f"{relative_path}: 缺少 Tag 筛选重置按钮 #{tag_reset_contract['buttonId']}")
    else:
        if tag_reset_button["parent_id"] != tag_reset_contract["menuId"]:
            fail(errors, f"{relative_path}: Tag 筛选重置按钮必须直属 #{tag_reset_contract['menuId']}")
        if tag_reset_button["previous_sibling_id"] != tag_reset_contract["previousSiblingId"]:
            fail(errors, f"{relative_path}: Tag 筛选重置按钮必须紧随 #{tag_reset_contract['previousSiblingId']}")
        onclick = str(tag_reset_button["attrs"].get("onclick", ""))
        if tag_reset_contract["action"] not in onclick:
            fail(errors, f"{relative_path}: Tag 筛选重置按钮未绑定 {tag_reset_contract['action']}")

    tag_quick_reset_button = parser.elements_by_id.get(tag_reset_contract["quickButtonId"])
    if tag_quick_reset_button is None:
        fail(errors, f"{relative_path}: 缺少收起状态 Tag 快捷重置按钮 #{tag_reset_contract['quickButtonId']}")
    else:
        if tag_quick_reset_button["parent_id"] != tag_reset_contract["quickParentId"]:
            fail(errors, f"{relative_path}: Tag 快捷重置按钮必须直属 #{tag_reset_contract['quickParentId']}")
        if tag_quick_reset_button["previous_sibling_id"] != tag_reset_contract["quickPreviousSiblingId"]:
            fail(errors, f"{relative_path}: Tag 快捷重置按钮必须紧随 #{tag_reset_contract['quickPreviousSiblingId']}")
        onclick = str(tag_quick_reset_button["attrs"].get("onclick", ""))
        if tag_reset_contract["action"] not in onclick:
            fail(errors, f"{relative_path}: Tag 快捷重置按钮未绑定 {tag_reset_contract['action']}")
        if "display:none" not in str(tag_quick_reset_button["attrs"].get("style", "")).replace(" ", ""):
            fail(errors, f"{relative_path}: Tag 快捷重置按钮初始状态必须隐藏")
    tag_quick_visibility_token = "tagQuickResetButton.style.display = count > 0 ? 'inline-flex' : 'none';"
    if tag_quick_visibility_token not in content:
        fail(errors, f"{relative_path}: Tag 快捷重置按钮未按已选数量显隐")

    active_tags_bar = parser.elements_by_id.get("activeTagsBar")
    if active_tags_bar is None:
        fail(errors, f"{relative_path}: 缺少兼容节点 #activeTagsBar")
    else:
        active_bar_style = str(active_tags_bar["attrs"].get("style", "")).replace(" ", "")
        if "display:none" not in active_bar_style or active_tags_bar["attrs"].get("aria-hidden") != "true":
            fail(errors, f"{relative_path}: #activeTagsBar 必须静态隐藏且对辅助技术隐藏")
    required_hidden_summary_tokens = (
        "bar.innerHTML = '';",
        "bar.style.display = 'none';",
        "bar.setAttribute('aria-hidden', 'true');",
    )
    for token in required_hidden_summary_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: Tag 旧摘要栏缺少持续隐藏实现 {token}")
    for forbidden_markup in ('<span class="active-tag-chip">', '<button class="clear-all-tags-chip-btn"'):
        if forbidden_markup in content:
            fail(errors, f"{relative_path}: 搜索框下方仍会渲染旧 Tag 摘要 {forbidden_markup}")

    search_contract = contract["uiContracts"]["searchMainFilter"]
    if (
        search_contract.get("nonEmptyQueryMainFilter") != "all"
        or search_contract.get("searchOriginCapture") != "empty-to-non-empty-transition-only"
        or search_contract.get("continuedTypingBehavior") != "preserve-search-origin"
        or search_contract.get("manualMainFilterDuringSearch") != "becomes-restore-target-and-remains-active"
        or search_contract.get("clearQueryBehavior") != "restore-search-origin-or-last-manual-main-filter"
        or search_contract.get("searchOriginPageCapture") != "empty-to-non-empty-transition-only"
        or search_contract.get("searchResultStartPage") != 1
        or search_contract.get("continuedTypingPageBehavior")
        != "reset-search-results-to-first-without-overwriting-origin-page"
        or search_contract.get("searchResultPagination") != "does-not-overwrite-origin-page"
        or search_contract.get("clearQueryPageBehavior")
        != "restore-search-origin-page-clamped-to-valid-range"
        or search_contract.get("manualMainFilterDuringSearchPageBehavior") != "replace-restore-page-with-1"
    ):
        fail(errors, "质量契约：搜索必须首次切换全部并保存来源页，持续输入保留来源，清空时恢复有效来源页")
    required_search_all_tokens = (
        "this.searchMainFilterBeforeSearch = null;",
        "this.searchPageBeforeSearch = null;",
        "const hadSearchQuery = Boolean(this.searchQuery);",
        "const startsSearch = !hadSearchQuery && Boolean(nextSearchQuery);",
        "if (startsSearch) {",
        "this.searchMainFilterBeforeSearch = this.currentFilter;",
        "this.searchPageBeforeSearch = this.currentPage;",
        "this.activateAllMainFilterForSearch();",
        "nextPage = 1;",
        "else if (hadSearchQuery && !this.searchQuery) {",
        "const restorePage = Number.isInteger(this.searchPageBeforeSearch) && this.searchPageBeforeSearch > 0",
        "this.restoreMainFilterAfterSearch();",
        "this.searchPageBeforeSearch = null;",
        "nextPage = restorePage;",
        "else if (this.searchQuery) {",
        "this.currentPage = nextPage;",
        "activateAllMainFilterForSearch() {",
        "this.currentFilter = 'all';",
        "const filterPills = document.getElementById('filterPills');",
        "filterPills.querySelectorAll('.pill-btn').forEach(pill => pill.classList.remove('active'));",
        "const allFilterButton = filterPills.querySelector('.pill-btn[data-filter=\"all\"]');",
        "if (allFilterButton) allFilterButton.classList.add('active');",
        "restoreMainFilterAfterSearch() {",
        "const validFilters = ['all', 'learning', 'mastered'];",
        "this.searchMainFilterBeforeSearch = null;",
        "this.searchPageBeforeSearch = 1;",
        "this.onSearchInput('');",
    )
    for token in required_search_all_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 搜索默认全部与清空恢复来源页契约缺少 {token}")

    required_word_fields_contract = contract["uiContracts"]["requiredWordFields"]
    default_required_word_fields = ["inputWord", "inputMeaning", "inputPartOfSpeech"]
    if (
        required_word_fields_contract.get("fields") != default_required_word_fields
        or required_word_fields_contract.get("fieldsSemantics")
        != "default-for-profiles-without-a-wordEditor.requiredFields-override"
        or required_word_fields_contract.get("profileOverrideProperty") != "wordEditor.requiredFields"
    ):
        fail(errors, "质量契约：词条编辑器默认三必填字段及 profile 覆盖路径不完整")

    expected_work_word_editor = {
        "requiredFields": [],
        "optionalContentFields": [
            "word",
            "reading",
            "pronunciationNote",
            "meaning",
            "enMeaning",
            "partOfSpeech",
            "userNote",
            "tags",
            "examples",
            "example",
            "exampleTrans",
            "manualSimilarWordIds",
        ],
        "allowCompletelyBlankEntry": True,
        "minimumPartOfSpeechSelections": 0,
        "emptyPartOfSpeechTagBackfill": False,
        "manualExamplePairPolicy": "preserve-when-either-example-or-trans-is-non-empty",
        "manualExampleExcelFormat": "two-positional-lines-preserve-leading-or-trailing-newline",
        "blankEntryIdentity": "stable-id-only",
        "allowMultipleBlankWordEntries": True,
        "blankDisplayText": "（空白词条）",
        "blankDisplayTextScope": "ui-only-never-persist-search-copy-speech-export-or-cloud-sync",
        "blankReviewFallback": "recognition",
        "emptyValueMutation": "intentional-field-update-with-field-timestamp-and-pending-cloud-sync",
        "excelRoundTripIdentity": "hidden-stable-id-required-when-word-is-empty",
        "jsonBackupIdentity": "stable-id-preserves-blank-entry",
        "systemManagedFields": [
            "id",
            "mastered",
            "rating",
            "createdAt",
            "updatedAt",
            "fieldUpdatedAt",
        ],
    }
    word_editor_profile = language_profile.get("wordEditor")
    if language_code == "work":
        if word_editor_profile != expected_work_word_editor:
            fail(errors, f"{relative_path}: WORK wordEditor profile 必须与全字段可空、单侧例句和稳定 ID 契约精确一致")
        expected_required_word_fields: list[str] = []
    else:
        if word_editor_profile not in (None, {}):
            fail(errors, f"{relative_path}: KR/JP/EN 不得继承 WORK 的全字段可空特例")
        expected_required_word_fields = default_required_word_fields

    word_form_match = re.search(r'<form id="wordForm"([^>]*)>(.*?)</form>', content, re.DOTALL)
    word_form_attributes = word_form_match.group(1) if word_form_match else ""
    word_form_markup = word_form_match.group(2) if word_form_match else ""
    if not word_form_match:
        fail(errors, f"{relative_path}: 缺少 #wordForm")
    editor_control_ids = [
        "inputWord",
        "inputReading",
        "inputPronunciationNote",
        "inputMeaning",
        "inputUserNote",
        "inputPartOfSpeech",
    ]
    if secondary_input_id:
        editor_control_ids.append(str(secondary_input_id))
    for control_id in editor_control_ids:
        control = parser.elements_by_id.get(control_id)
        if control is None:
            fail(errors, f"{relative_path}: 词条编辑器缺少 #{control_id}")
            continue
        has_required_attribute = "required" in control["attrs"]
        if has_required_attribute != (control_id in expected_required_word_fields):
            fail(errors, f"{relative_path}: #{control_id} 的 required 属性不符合当前语言 profile")

    required_group_count = word_form_markup.count('class="form-group required-field"')
    required_badge_count = word_form_markup.count('class="required-badge">必填</span>')
    if required_group_count != len(expected_required_word_fields) or required_badge_count != len(expected_required_word_fields):
        fail(errors, f"{relative_path}: 必填分组/胶囊数量与 profile.requiredFields 不一致")
    has_novalidate = "novalidate" in word_form_attributes.split()
    if has_novalidate != (language_code == "work"):
        fail(errors, f"{relative_path}: 仅 WORK 的全字段可空表单应声明 novalidate")
    for control_id in expected_required_word_fields:
        required_markup = re.search(
            rf'<div[^>]*class="[^"]*\brequired-field\b[^"]*"[^>]*>\s*'
            rf'<label[^>]*for="{re.escape(control_id)}"[^>]*>[^<]*\*[^<]*'
            rf'<span class="required-badge">必填</span>',
            word_form_markup,
            re.DOTALL,
        )
        if not required_markup:
            fail(errors, f"{relative_path}: #{control_id} 缺少必填分组、星号或必填胶囊")

    add_example_match = re.search(
        r'addExamplePairRow\(pair = null, focusNewRow = true\)\s*\{(.*?)\n\s*autoResizeExamplePairInput\(',
        content,
        re.DOTALL,
    )
    add_example_source = add_example_match.group(1) if add_example_match else ""
    if not add_example_match:
        fail(errors, f"{relative_path}: 无法定位动态例句输入行")
    elif language_code == "work":
        if re.search(r'<textarea[^>]*\srequired(?:\s|=|>)', add_example_source):
            fail(errors, f"{relative_path}: WORK 手工例句两侧不得带 HTML required")
    elif len(re.findall(r'<textarea[^>]*\srequired(?:\s|=|>)', add_example_source)) != 2:
        fail(errors, f"{relative_path}: KR/JP/EN 新增的手工例句仍须保持原文和译文成对必填")

    part_of_speech_contract = contract["uiContracts"]["wordEditorPartOfSpeechDropdown"]
    if (
        part_of_speech_contract.get("minimumSelections") != 1
        or part_of_speech_contract.get("minimumSelectionsSemantics")
        != "default-for-profiles-without-a-wordEditor.minimumPartOfSpeechSelections-override"
        or part_of_speech_contract.get("profileOverrideProperty")
        != "wordEditor.minimumPartOfSpeechSelections"
    ):
        fail(errors, "质量契约：词性默认至少一项及 WORK profile 零项覆盖路径不完整")

    word_editor_save_contract = contract["uiContracts"]["wordEditorSave"]
    save_button = parser.elements_by_id.get(word_editor_save_contract["buttonId"])
    if save_button is None:
        fail(errors, f"{relative_path}: 缺少词条编辑保存按钮 #{word_editor_save_contract['buttonId']}")
    required_direct_save_tokens = (
        "document.getElementById('saveWordBtn')?.addEventListener('pointerdown', (e) => {",
        "this._wordModalPointerSaveHandled = true;",
        "this._wordModalPointerSaveHandled = false;",
        "if (this._wordModalPointerSaveHandled) return;",
        "this.commitWordModalDraftAndSave(true);",
        "async commitWordModalDraftAndSave(settleFocusedInput = false) {",
        "const activeElement = document.activeElement;",
        "const liveDraftBeforeBlur = this.captureWordFormDraft();",
        "const focusedControlNeedsCommit = Boolean(settleFocusedInput && form && activeElement && form.contains(activeElement));",
        "form.contains(activeElement)",
        "activeElement.blur();",
        "if (focusedControlNeedsCommit) await this.waitForWordModalInputCommit();",
        "const settledDraft = focusedControlNeedsCommit ? this.captureWordFormDraft() : liveDraftBeforeBlur;",
        "return await this.saveWordFromForm(settledDraft || liveDraftBeforeBlur);",
        "captureWordFormDraft() {",
        "examplePairs: this.collectExamplePairsFromEditor()",
        "if (this._wordModalSaveInFlight) return false;",
        "saveButton.disabled = true;",
        "saveButton.setAttribute('aria-busy', 'true');",
        "saveData(options = {})",
        "const saveAttemptId = (Number(this._saveDataAttemptId) || 0) + 1;",
        "this._lastSaveDataFailureFeedbackPromise = null;",
        "this._lastSaveDataDurablePromise = this.queueDurableSnapshot();",
        "this.reportSaveDataFailureAfterDurableFallback(",
        "reportSaveDataFailureAfterDurableFallback(pendingSnapshot, saveAttemptId, failureMessage)",
        "indexedDbPersisted === true ? true : reportCurrentFailure()",
        "this._lastSaveDataFailureFeedbackPromise = feedbackPromise;",
        "async confirmLastSaveDataDurableFallback()",
        "async saveWordFromForm(draftOverride = null)",
        "this.saveData({ reportFailure: false });",
        "await this.confirmLastSaveDataDurableFallback();",
        "this.words = JSON.parse(wordsBeforeSave);",
        "this.savePendingCloudChanges(pendingBeforeSave);",
        "pendingIds: Object.keys(pending)",
        "if (durablePendingOnly > 0 && localPendingOnly === 0) return true;",
        "localStorage 与 IndexedDB 均未能持久保存",
    )
    for token in required_direct_save_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 词条编辑首次交互直接保存契约缺少 {token}")

    save_word_match = re.search(
        r'async saveWordFromForm\(draftOverride = null\)\s*\{(.*?)\n\s*toggleMastered\(',
        content,
        re.DOTALL,
    )
    save_word_source = save_word_match.group(1) if save_word_match else ""
    if not save_word_match:
        fail(errors, f"{relative_path}: 无法定位词条编辑保存实现")
    elif language_code == "work":
        forbidden_work_save_tokens = (
            "if (!wordText || !meaning || !partOfSpeech)",
            "collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))",
            "const examplePairs = collectedExamplePairs.filter(pair => pair.example && pair.trans)",
            "每条例句都需要同时填写韩语原句与中文翻译",
        )
        for token in forbidden_work_save_tokens:
            if token in save_word_source:
                fail(errors, f"{relative_path}: WORK 全字段可空保存仍残留旧拦截 {token}")
        required_work_save_tokens = (
            "const examplePairs = collectedExamplePairs.filter(pair => pair.example || pair.trans);",
            "id: 'work_' + Date.now() + '_' + Math.random().toString(36).substr(2, 4)",
            "word: wordText,",
            "partOfSpeech,",
            "example,",
            "exampleTrans,",
            "examples,",
        )
        for token in required_work_save_tokens:
            if token not in save_word_source:
                fail(errors, f"{relative_path}: WORK 空白稳定 ID 或单侧例句保存缺少 {token}")
    else:
        required_paired_save_tokens = (
            "if (!wordText || !meaning || !partOfSpeech)",
            "collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))",
            "const examplePairs = collectedExamplePairs.filter(pair => pair.example && pair.trans)",
        )
        for token in required_paired_save_tokens:
            if token not in save_word_source:
                fail(errors, f"{relative_path}: KR/JP/EN 三必填或成对例句保存拦截缺少 {token}")

    if language_code == "work":
        work_optional_ui_tokens = (
            "getWordDisplayText(word) {",
            "return value || '（空白词条）';",
            '<span class="word-text">${this.highlightSearchMatch(this.getWordDisplayText(w))}</span>',
            "if (detailWord) detailWord.textContent = this.getWordDisplayText(word);",
            "setText('cardFrontWord', this.getWordDisplayText(word));",
            "if (!String(word?.word || '').trim()) return 'recognition';",
            "{ key: 'word', title: '单词', width: 24, value: word => String(word?.word || '').trim() }",
            "speakWord('${this.escapeHtml(w.word)}')",
        )
        for token in work_optional_ui_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: WORK 空白词条 UI-only 标题或空卡复习回退缺少 {token}")
        if "word: this.getWordDisplayText" in content or "word = this.getWordDisplayText" in content:
            fail(errors, f"{relative_path}: UI 空白标题不得写回 word 数据字段")

        taxonomy_match = re.search(
            r'normalizeWordTaxonomy\(word\)\s*\{(.*?)\n\s*refreshPronunciationNoteTagViews\(',
            content,
            re.DOTALL,
        )
        taxonomy_source = taxonomy_match.group(1) if taxonomy_match else ""
        if not taxonomy_match:
            fail(errors, f"{relative_path}: 无法定位 WORK 词性/Tag 归一化")
        else:
            for token in (
                "const partOfSpeechValues = existingPartOfSpeechValues;",
                "const customTagSource = sourceTags;",
            ):
                if token not in taxonomy_source:
                    fail(errors, f"{relative_path}: WORK 空词性必须保留为空且 Tag 不得回填为词性，缺少 {token}")
            if "sourceTags.slice(0, 1)" in taxonomy_source:
                fail(errors, f"{relative_path}: WORK 仍会把首个 Tag 提升为空词条的词性")

        excel_export_match = re.search(
            r'getExcelExportColumnDefinitions\(\)\s*\{(.*?)\n\s*getExcelColumnName\(',
            content,
            re.DOTALL,
        )
        excel_export_source = excel_export_match.group(1) if excel_export_match else ""
        excel_import_match = re.search(
            r'prepareVocabularyExcelImport\(rows\)\s*\{(.*?)\n\s*async importVocabularyExcelFile\(',
            content,
            re.DOTALL,
        )
        excel_import_source = excel_import_match.group(1) if excel_import_match else ""
        work_excel_tokens = (
            "return example || trans ? `${example}\\n${trans}` : '';",
            "return { targetId, excelRow: item.excelRow, values, hasStableId: Boolean(stableId) };",
            "if (!word && !instruction.hasStableId)",
            "target.word = word;",
            "target.partOfSpeech = partOfSpeech;",
            "target.meaning = value.trim();",
            "if (existingPairs.length) existingPairs[0] = { example, trans };",
            "target.example = existingPairs.map(pair => pair.example).join('\\n');",
            "target.exampleTrans = existingPairs.map(pair => pair.trans).join('\\n');",
        )
        if not excel_export_match or not excel_import_match:
            fail(errors, f"{relative_path}: 无法定位 WORK Excel 导入导出实现")
        else:
            for token in work_excel_tokens[:1]:
                if token not in excel_export_source:
                    fail(errors, f"{relative_path}: WORK Excel 单侧例句导出未保留两行位置")
            for token in work_excel_tokens[1:]:
                if token not in excel_import_source:
                    fail(errors, f"{relative_path}: WORK Excel 稳定 ID 清空或单侧例句回导缺少 {token}")
            for forbidden_token in (
                "行的词性不能为空",
                "行的中文释义不能为空",
                "行的例句必须同时包含原句和中文翻译",
            ):
                if forbidden_token in excel_import_source:
                    fail(errors, f"{relative_path}: WORK Excel 稳定 ID 回导仍拒绝清空或单侧例句")

        import_json_match = re.search(r'importJSON\(event\)\s*\{(.*?)\n\s*loadSampleData\(', content, re.DOTALL)
        import_json_source = import_json_match.group(1) if import_json_match else ""
        required_json_tokens = (
            "const requestedId = String(item.id || '').trim();",
            "if (requestedId && this.words.some(word => String(word?.id || '') === requestedId)) return;",
            "while (!stableId || this.words.some(word => String(word?.id || '') === stableId))",
            "word: String(item.word ?? ''),",
            "meaning: String(item.meaning ?? ''),",
            ".filter(pair => pair.example || pair.trans)",
        )
        if not import_json_match:
            fail(errors, f"{relative_path}: 无法定位 WORK JSON 备份回导")
        else:
            for token in required_json_tokens:
                if token not in import_json_source:
                    fail(errors, f"{relative_path}: WORK JSON 空白词条稳定 ID 回导缺少 {token}")

    ocr_contract = contract["uiContracts"]["wordEditorExampleImageOcr"]
    if ocr_contract.get("lineAccuracyRefinement") != "mixed-language-layout-detection-then-source-and-chinese-single-line-and-raw-line-standalone-line-image-consensus-vote":
        fail(errors, "例句 OCR 单语言复核必须使用独立实体行图执行双模式共识投票")
    if ocr_contract.get("lineImageVariants") != ["original", "grayscale-high-contrast", "otsu-binary"]:
        fail(errors, "例句 OCR 必须声明原图、高对比和 Otsu 黑白三个外文/中文图像家族")
    if ocr_contract.get("lineCropPolicy") != "prefer-pixel-projection-detected-full-width-text-lines-and-never-derive-horizontal-crop-from-incomplete-ocr-bounds":
        fail(errors, "例句 OCR 单语言逐行复核必须优先使用像素文字行和实际图片全宽")
    if ocr_contract.get("lineGeometryFallback") != "decode-actual-image-dimensions-sort-layout-lines-by-visual-position-and-select-a-valid-alternating-sequence-when-pixel-line-count-is-not-exact":
        fail(errors, "例句 OCR 像素行不精确时必须按视觉位置排序并验证外文/中文交替布局")
    if ocr_contract.get("lineRecognitionInput") != "materialize-each-full-width-line-as-a-padded-standalone-image-blob-and-never-use-tesseract-rectangle-recognition":
        fail(errors, "例句 OCR 必须把视觉行实体裁成带留白的独立图片，禁止使用 Tesseract rectangle 识别")
    if ocr_contract.get("lineVariantVoting") != "source-and-translation-near-equivalent-sentence-consensus-across-independent-image-families-without-defaulting-to-the-mixed-layout-result":
        fail(errors, "例句 OCR 外文与中文都必须跨独立图像家族做扁平候选共识，不能默认退回首轮混合识别")
    if ocr_contract.get("lineConsensusClustering") != "group-script-valid-candidates-with-edit-distance-ratio-at-most-0.18-and-rank-within-cluster-by-exact-family-support-then-completeness":
        fail(errors, "例句 OCR 跨图像家族候选必须按安全近似完整句聚类，并在同等支持下优先完整候选")
    if ocr_contract.get("sourceConsensusSafety") != "allow-large-difference-from-mixed-layout-only-when-a-normalized-source-candidate-is-supported-by-at-least-two-image-families-and-passes-language-script-quality":
        fail(errors, "例句 OCR 只有至少两个图像家族支持且通过当前语言文字质量的外文句才允许大幅覆盖首轮结果")
    if ocr_contract.get("translationConsensusSafety") != "allow-large-difference-from-mixed-layout-only-when-a-normalized-translation-candidate-is-supported-by-at-least-two-image-families":
        fail(errors, "例句 OCR 只有至少两个图像家族支持相同规范化中文句时才允许大幅覆盖首轮结果")
    if ocr_contract.get("currentWordContextAnchor") != "correct-one-unique-best-single-edit-substitution-insertion-or-deletion-ocr-near-match-ranked-by-safe-start-and-shared-edges-using-current-word-korean-stem-or-two-syllable-hada-root-without-hardcoded-replacements":
        fail(errors, "例句 OCR 当前词条锚点必须只校正词首安全且首尾一致度唯一最高的一次替换、漏字或多字候选")
    if ocr_contract.get("lineRefinementFallback") != "resolve-each-source-and-translation-field-independently-so-one-unsafe-field-never-discards-safe-refinements-from-other-fields":
        fail(errors, "例句 OCR 必须按单字段独立采用或回退，不能因一处失败丢弃同图其他安全结果")
    if ocr_contract.get("finalPairSafety") != "reject-before-draft-fill-when-source-script-is-contaminated-or-source-translation-lengths-are-catastrophically-imbalanced":
        fail(errors, "例句 OCR 写入草稿前必须拒绝外文脚本污染与原译文长度灾难性失衡")
    if ocr_contract.get("lineVariantReview") != "mark-source-or-translation-draft-for-review-when-corresponding-image-family-candidates-disagree":
        fail(errors, "例句 OCR 图像家族候选分歧时必须只标记对应原句或译文草稿")
    ocr_button = parser.elements_by_id.get(ocr_contract["buttonId"])
    ocr_file_button = parser.elements_by_id.get(ocr_contract["fileButtonId"])
    ocr_input = parser.elements_by_id.get(ocr_contract["fileInputId"])
    ocr_status = parser.elements_by_id.get(ocr_contract["statusId"])
    ocr_paste_zone = parser.elements_by_id.get(ocr_contract["pasteZoneId"])
    text_paste_button = parser.elements_by_id.get(ocr_contract["textPasteButtonId"])
    text_paste_input = parser.elements_by_id.get(ocr_contract["textPasteInputId"])
    if ocr_button is None or ocr_button["tag"] != "button":
        fail(errors, f"{relative_path}: 缺少例句截图 OCR 按钮 #{ocr_contract['buttonId']}")
    if ocr_contract.get("clipboardButtonPresentation") != "icon-only-30px-square-matching-file-button-footprint":
        fail(errors, "例句截图剪贴板入口必须是与相邻选图入口同尺寸的 30px 纯图标方形按钮")
    if not re.search(r'id="exampleImageOcrBtn"[^>]*>📋</button>', content):
        fail(errors, f"{relative_path}: 例句截图剪贴板入口必须只显示 📋 图标")
    if '.example-image-ocr-btn,\n.example-image-file-btn {' not in content:
        fail(errors, f"{relative_path}: 例句截图剪贴板入口与选图入口必须共用方形尺寸样式")
    if ocr_input is None or ocr_input["tag"] != "input":
        fail(errors, f"{relative_path}: 缺少例句截图文件输入 #{ocr_contract['fileInputId']}")
    else:
        input_attrs = ocr_input["attrs"]
        if input_attrs.get("type") != "file" or "multiple" not in input_attrs:
            fail(errors, f"{relative_path}: 例句截图输入必须是支持多选的 file input")
        for accepted_type in ocr_contract["acceptedMimeTypes"]:
            if accepted_type not in input_attrs.get("accept", ""):
                fail(errors, f"{relative_path}: 例句截图输入缺少格式 {accepted_type}")
    if ocr_status is None:
        fail(errors, f"{relative_path}: 缺少例句 OCR 进度节点 #{ocr_contract['statusId']}")
    if ocr_file_button is None or ocr_file_button["tag"] != "button":
        fail(errors, f"{relative_path}: 缺少例句 OCR 图片文件备用按钮 #{ocr_contract['fileButtonId']}")
    if ocr_paste_zone is None or ocr_paste_zone["attrs"].get("contenteditable") != "true":
        fail(errors, f"{relative_path}: 缺少可聚焦的例句图片页内粘贴区 #{ocr_contract['pasteZoneId']}")
    if text_paste_button is None or text_paste_button["tag"] != "button":
        fail(errors, f"{relative_path}: 缺少例句纯文本粘贴按钮 #{ocr_contract['textPasteButtonId']}")
    if not re.search(r'id="exampleTextPasteBtn"[^>]*>📝 <span>粘贴文本</span></button>', content):
        fail(errors, f"{relative_path}: 例句纯文本入口必须继续保留图标和可见文字")
    if text_paste_input is None or text_paste_input["tag"] != "textarea":
        fail(errors, f"{relative_path}: 缺少例句纯文本后备输入区 #{ocr_contract['textPasteInputId']}")
    if ocr_contract.get("textClipboardApi") != "navigator.clipboard.readText-on-user-gesture":
        fail(errors, "例句纯文本入口必须在用户手势中优先读取剪贴板文字")
    if ocr_contract.get("textPairFormat") != "plain-two-effective-lines-or-markdown-table-two-content-cells-or-one-content-cell-with-single-right-arrow-in-either-source-chinese-order-or-one-source-line-with-one-terminal-parenthesized-chinese-translation":
        fail(errors, "例句纯文本必须兼容普通两行、Markdown 表格和行尾括号译文配对")
    if ocr_contract.get("textMarkupNormalization") != [
        "blank-lines",
        "markdown-hard-break-backslash",
        "html-whitespace-entities",
        "markdown-table-boundaries-and-separators",
        "standalone-backslash",
        "standalone-arrow",
        "known-leading-list-marker-followed-by-whitespace",
        "whole-line-balanced-markdown-strong-emphasis",
        "validated-terminal-parenthesized-translation-wrapper",
    ]:
        fail(errors, "例句纯文本 Markdown 归一化必须只清理契约允许的结构噪声")
    if ocr_contract.get("textLeadingListMarkers") != ["-", "+", "*", "•", "◦", "▪", "▫", "‣", "⁃"]:
        fail(errors, "例句纯文本只允许清理约定的 Markdown/Unicode 行首列表标记")
    if ocr_contract.get("textLeadingListMarkerPolicy") != "strip-at-most-one-trimmed-line-start-marker-only-when-followed-by-whitespace":
        fail(errors, "例句纯文本列表标记必须只在行首且后跟空白时最多剥离一个")
    if ocr_contract.get("textWholeLineStrongEmphasisWrappers") != ["**"]:
        fail(errors, "例句纯文本只允许解包完整整行的双星号 Markdown 强强调，不得改写双下划线标识符")
    if ocr_contract.get("textWholeLineStrongEmphasisPolicy") != "unwrap-only-balanced-matching-wrapper-covering-the-entire-non-empty-line":
        fail(errors, "例句纯文本强强调解包必须要求首尾平衡、覆盖整行且内部非空")
    if ocr_contract.get("textDecorationSafety") != "preserve-negative-values-no-space-prefixed-forms-double-underscore-identifiers-quotes-nonterminal-or-unvalidated-parentheses-inline-or-unbalanced-markup-and-unknown-symbols":
        fail(errors, "例句纯文本必须保留负值、无空格前缀、双下划线标识符、未验证括号、正常标点和未知符号")
    if ocr_contract.get("textTerminalParenthesizedPair") != "source-followed-by-one-terminal-full-width-or-ascii-parenthesized-chinese-translation-on-the-same-line":
        fail(errors, "例句纯文本必须声明原句后行尾全角或半角括号中文译文格式")
    if ocr_contract.get("textTerminalParenthesisPolicy") != "strip-only-the-single-outer-terminal-wrapper-after-source-and-inner-text-form-exactly-one-script-valid-pair-and-preserve-all-other-parentheses":
        fail(errors, "例句纯文本只能在唯一安全配对后移除单层行尾结构括号")
    if ocr_contract.get("textMarkupExtraction") != "preserve-validated-data-row-even-before-table-separator-ignore-only-unsafe-adjacent-header-and-reject-ambiguous-content-columns":
        fail(errors, "例句纯文本表格提取必须保留可验证的数据首行并拒绝不明确内容列")
    if ocr_contract.get("textPairOrientation") != "accept-exactly-one-script-valid-orientation-per-pair-and-normalize-to-source-plus-chinese":
        fail(errors, "例句纯文本必须只采用唯一通过文字系统安全校验的方向")
    if ocr_contract.get("textPairValidation") != "reject-the-entire-paste-before-draft-mutation-when-effective-plain-lines-are-unpaired-or-any-plain-or-markdown-pair-has-zero-or-multiple-script-valid-orientations":
        fail(errors, "例句纯文本有效内容未配对或配对方向不明确时必须整批拒绝且不得部分填入")
    if ocr_contract.get("textDraftFillPolicy") != "reuse-empty-pair-first-then-append-without-overwriting-existing-example-drafts":
        fail(errors, "例句纯文本必须复用完整空行后追加且不得覆盖已有草稿")
    expected_ocr_languages = repr(language_profile.get("ocrLanguages", []))
    required_ocr_tokens = (
        f"this.EXAMPLE_OCR_MAX_FILES = {ocr_contract['maximumFilesPerSelection']};",
        f"this.EXAMPLE_OCR_MAX_FILE_SIZE = {ocr_contract['maximumFileSizeMiB']} * 1024 * 1024;",
        f"this.EXAMPLE_OCR_LANGUAGES = {expected_ocr_languages};",
        "https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.min.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/worker.min.js",
        "https://cdn.jsdelivr.net/npm/tesseract.js-core@7.0.0",
        "async handleExampleOcrFiles(fileInput)",
        "worker = await tesseract.createWorker(this.EXAMPLE_OCR_LANGUAGES, 1, {",
        "for (let index = 0; index < validation.files.length; index += 1)",
        "const emptyRows = Array.from(editor.querySelectorAll('.example-pair-row')).filter(row => {",
        "source.value.trim() || translation.value.trim()",
        "try { await worker.terminate(); }",
        "if (this._exampleOcrBusy)",
        "async pasteExampleOcrImages()",
        "async pasteExampleTextPairs()",
        "await navigator.clipboard.readText()",
        "parseExampleTextPairs(rawText)",
        "decodeExampleTextPasteWhitespace(value)",
        "stripExampleTextPasteDecorations(value)",
        r"const listPrefixPattern = /^(?:[-+*•◦▪▫‣⁃])\s+(.+)$/u;",
        "const strongWrapper = '**';",
        "if (candidate && !listPrefixPattern.test(candidate)) line = candidate;",
        "if (inner && !inner.includes(strongWrapper)) line = inner;",
        "normalizeExampleTextPasteLine(value)",
        "return this.stripExampleTextPasteDecorations(normalized);",
        "splitExampleTextPasteTableCells(rawLine)",
        "isExampleTextPasteTableSeparator(rawLine)",
        "isExampleTextPasteStructuralNoise(value)",
        "splitExampleTextPasteInlinePair(value)",
        "splitExampleTextPasteTerminalParenthesizedPair(value)",
        "const wrappers = [",
        "{ open: '（', close: '）' }",
        "{ open: '(', close: ')' }",
        "const hasNestedParenthesis = ['（', '）', '(', ')'].some(mark => translation.includes(mark));",
        "if (!source || !translation || hasNestedParenthesis) continue;",
        "pair?.example === source && pair?.trans === translation",
        "const terminalParenthesized = this.splitExampleTextPasteTerminalParenthesizedPair(line);",
        "appendValidatedPair(terminalParenthesized.values[0], terminalParenthesized.values[1])",
        "validateExampleTextPastePair(first, second)",
        "handleExampleTextPaste(rawText)",
        "showExampleTextPasteInput(show = true)",
        "event?.target?.id === 'exampleTextPasteInput'",
        "line.split('→')",
        "this.isExampleTextPasteTableSeparator(rawLines[index + 1] || '')",
        "contentCells.length !== 2",
        "pendingPlainLines.length % 2 !== 0",
        "const candidatePairs = [",
        "const validPairs = candidatePairs.filter(pair => this.isSafeExampleOcrPairForDraft(pair));",
        "return validPairs.length === 1 ? validPairs[0] : null;",
        "pairs.push(pair);",
        "inserted !== pairs.length",
        "await navigator.clipboard.read()",
        "handleExampleOcrPaste(event)",
        "event?.clipboardData?.items",
        "modal.addEventListener('paste', event => this.handleExampleOcrPaste(event));",
        "showExampleOcrPasteZone(true)",
        "contenteditable=\"true\"",
        "splitExampleOcrMergedLine(value)",
        "async prepareExampleOcrImage(file)",
        "async createExampleOcrImageVariant(imageFile, mode)",
        "async createExampleOcrLineCropImages(imageFile, lines, result)",
        "const contrastImage = await this.createExampleOcrImageVariant(image, 'contrast');",
        "const binaryImage = await this.createExampleOcrImageVariant(image, 'binary');",
        "tesseract.PSM?.SINGLE_BLOCK || '6'",
        "tesseract.PSM?.SINGLE_LINE || '7'",
        "tesseract.PSM?.RAW_LINE || '13'",
        "user_defined_dpi: '300'",
        "preserve_interword_spaces: '1'",
        "preparedImage !== originalImage",
        "result = await worker.recognize(recognizedImage, {}, { text: true, blocks: true })",
        "getExampleOcrLayoutLines(result)",
        "selectExampleOcrAlternatingLayoutLines(lines, expectedPairCount)",
        "async detectExampleOcrPixelTextLines(imageFile, expectedLineCount)",
        "async getExampleOcrRefinementLayout(image, result, pairs)",
        "const refinementLayout = await this.getExampleOcrRefinementLayout(image, result, pairs)",
        "width: refinementLayout.width",
        "refineExampleOcrPairsByLanguage(worker, tesseract, image, result, mixedPairs)",
        "worker.reinitialize('chi_sim', 1)",
        "{ text: true, blocks: true }",
        "worker.recognize(targetLineImages[layoutIndex])",
        "word.endsWith('하다')",
        "wordCharacters.slice(0, -2)",
        "voteExampleOcrTranslation(originalValue, lineValue, rawValue)",
        "voteExampleOcrSource(originalValue, lineValue, rawValue)",
        "voteExampleOcrSourceImageFamily(originalValue, lineValue, rawValue)",
        "voteExampleOcrSourceImageFamilies(originalValue, originalLineValue, originalRawValue, contrastLineValue, contrastRawValue, binaryLineValue, binaryRawValue)",
        "getExampleOcrSourceQualityScore(value)",
        "selectExampleOcrSourceConsensus(families)",
        "isExampleOcrNearEquivalentCandidate(leftValue, rightValue, kind = 'source')",
        "exactFamilies: new Set(exactSupporters.map(other => other.familyIndex))",
        "this.isSafeExampleOcrSourceRefinement(lines[layoutIndex], sourceVote.text, sourceConfidence, sourceVote)",
        "voteExampleOcrTranslationImageFamily(originalValue, lineValue, rawValue)",
        "voteExampleOcrTranslationImageFamilies(originalValue, originalLineValue, originalRawValue, contrastLineValue, contrastRawValue, binaryLineValue, binaryRawValue)",
        "getExampleOcrTranslationQualityScore(value)",
        "selectExampleOcrTranslationConsensus(families)",
        "const left = hasPageWidth ? 0",
        "strongConsensus: consensus.strongConsensus",
        "consensusFamilySupport: consensus.consensusFamilySupport",
        "this.isSafeExampleOcrTranslationRefinement(lines[layoutIndex], translationVote.text, refinedConfidence, translationVote)",
        "source.classList.add('ocr-review-required');",
        "translation.classList.add('ocr-review-required');",
        "请重点核对黄色输入框",
        "worker.reinitialize(this.EXAMPLE_OCR_LANGUAGES[0], 1)",
        "anchorExampleOcrSourceToCurrentWord(sourceValue)",
        "getExampleOcrEditDistance(leftValue, rightValue)",
        "getExampleOcrSharedEdgeCount(leftValue, rightValue)",
        "[anchorCharacters.length - 1, anchorCharacters.length, anchorCharacters.length + 1]",
        "rankedCandidates[1]?.score === rankedCandidates[0].score",
        "this.anchorExampleOcrSourceToCurrentWord(pair?.example)",
        "isSafeExampleOcrPairForDraft(pair)",
        "this._lastExampleOcrRejectedPairCount = normalizedPairs.length - completePairs.length",
        "refined[index].sourceReviewRequired = Boolean(refined[index].sourceReviewRequired || sourceVote.reviewRequired || !sourceAccepted)",
        "refined[index].translationReviewRequired = Boolean(refined[index].translationReviewRequired || translationVote.reviewRequired || !translationAccepted)",
    )
    for token in required_ocr_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 例句截图 OCR 契约缺少实现标记 {token}")
    if "rectangle: this.getExampleOcrLineRectangle" in content:
        fail(errors, f"{relative_path}: 例句截图 OCR 仍在使用已证实失真的 Tesseract rectangle 识别")
    ocr_method_match = re.search(r"async handleExampleOcrFiles\(fileInput\)\s*\{(.*?)\n\s*addExamplePairRow\(", content, re.DOTALL)
    if not ocr_method_match:
        fail(errors, f"{relative_path}: 无法定位例句截图 OCR 处理方法")
    else:
        ocr_method = ocr_method_match.group(1)
        for forbidden_token in ("saveData(", "SafeStorage.setItem(", "indexedDB.open(", "scheduleCloudSync("):
            if forbidden_token in ocr_method:
                fail(errors, f"{relative_path}: OCR 草稿阶段不得调用 {forbidden_token}")
    text_paste_method_match = re.search(r"parseExampleTextPairs\(rawText\)\s*\{(.*?)\n\s*getExampleOcrClipboardExtension\(", content, re.DOTALL)
    if not text_paste_method_match:
        fail(errors, f"{relative_path}: 无法定位例句纯文本解析与填充方法")
    else:
        text_paste_method = text_paste_method_match.group(1)
        for forbidden_token in ("saveData(", "SafeStorage.setItem(", "indexedDB.open(", "scheduleCloudSync("):
            if forbidden_token in text_paste_method:
                fail(errors, f"{relative_path}: 纯文本例句草稿阶段不得调用 {forbidden_token}")

    resource_contract = contract["uiContracts"]["resourceLibrary"]
    excel_contract = contract["uiContracts"]["vocabularyExcelExport"]
    excel_import_contract = contract["uiContracts"]["vocabularyExcelImport"]
    cloud_sync_undo_contract = contract["uiContracts"]["cloudSyncUndo"]
    history_limit = cloud_sync_undo_contract.get("maximumSnapshots")
    if history_limit != 2:
        fail(errors, "质量契约：云同步撤销历史必须只保留最近 2 份")
    required_history_limit_tokens = (
        f"this.CLOUD_SYNC_UNDO_HISTORY_LIMIT = {history_limit};",
        ".slice(0, this.CLOUD_SYNC_UNDO_HISTORY_LIMIT)",
        "if (stored.length !== history.length)",
        f"最多保留最近 {history_limit} 份同步或 Excel 导入前快照",
    )
    for token in required_history_limit_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 云同步历史缺少最近 {history_limit} 份上限或旧历史裁剪实现 {token}")
    if excel_contract.get("allowedRatings") != [0, 1, 2, 3, 4, 5]:
        fail(errors, "质量契约：Excel 导出星级范围必须固定为 0～5 星")
    if excel_contract.get("customSaveLocationControl") != "automatic-no-visible-toggle":
        fail(errors, "质量契约：Excel 导出保存位置必须自动判断且不显示开关")
    if excel_contract.get("columns") != {
        "word": "单词",
        "partOfSpeech": "词性",
        "meaning": "释义",
        "krMeaning": "韩文释义（JP/EN）",
        "enMeaning": "英文释义（WORK）",
        "example": "例句",
        "reading": "发音",
        "pronunciationNote": "发音备注",
        "userNote": "说明",
        "similarWords": "相近词汇",
    }:
        fail(errors, "质量契约：Excel 导出必须包含八个通用字段与按语言隔离的第二释义字段")
    if (
        excel_contract.get("defaultSelectedColumns") != ["word", "partOfSpeech", "meaning", "example"]
        or excel_contract.get("additionalDefaultSelectedColumnsByLanguage") != {
            "kr": [],
            "jp": ["krMeaning"],
            "en": ["krMeaning"],
            "work": ["enMeaning"],
        }
        or excel_contract.get("secondaryMeaningColumnsByLanguage") != {
            "jp": "separate-meaning-and-krMeaning",
            "en": "separate-meaning-and-krMeaning",
            "work": "separate-meaning-and-enMeaning",
        }
        or excel_contract.get("minimumSelectedColumns") != 1
    ):
        fail(errors, "质量契约：通用默认列与各语言第二释义列必须按 profile 隔离，且至少保留一列")
    if (
        excel_import_contract.get("acceptedExtension") != "xlsx"
        or excel_import_contract.get("legacyWithoutStableIdRequiresFirstColumn") != "word"
        or excel_import_contract.get("newExportMayOmitWordColumn") is not True
    ):
        fail(errors, "质量契约：Excel 回导必须只接受 xlsx；新版按稳定 ID 导入，旧版无 ID 时第一列固定为单词")
    if excel_import_contract.get("preImportSnapshot") != "required-local-version-history-snapshot":
        fail(errors, "质量契约：Excel 回导必须在改写词库前保存本地版本快照")
    if cloud_sync_undo_contract.get("snapshotSources") != ["cloud-sync", "excel-import"]:
        fail(errors, "质量契约：版本历史必须同时覆盖云同步与 Excel 导入")
    resource_button = parser.elements_by_id.get(resource_contract["buttonId"])
    import_button = parser.elements_by_id.get(excel_import_contract["buttonId"])
    export_button = parser.elements_by_id.get(excel_contract["buttonId"])
    quick_add_button = parser.elements_by_id.get("quickAddBtn")
    if resource_button is None or import_button is None or export_button is None or quick_add_button is None:
        fail(errors, f"{relative_path}: Header 缺少资料库、Excel 导入、Excel 导出或新增词条按钮")
    else:
        if import_button["previous_sibling_id"] != resource_contract["buttonId"]:
            fail(errors, f"{relative_path}: Excel 导入按钮必须紧随资料库按钮")
        if export_button["previous_sibling_id"] != excel_import_contract["buttonId"]:
            fail(errors, f"{relative_path}: Excel 导出按钮必须紧随 Excel 导入按钮")
        if quick_add_button["previous_sibling_id"] != excel_contract["buttonId"]:
            fail(errors, f"{relative_path}: 新增词条按钮必须紧随 Excel 导出按钮")
    special_language_flag = {
        "en": "isEnglish",
        "work": "isWork",
    }.get(language_code, "isJapanese")
    implementation_secondary_field = str(secondary_field or "krMeaning")
    implementation_secondary_title = str(secondary_title or "韩文释义")
    implementation_secondary_option_id = str(secondary_option_id or "excelExportKrMeaningOption")
    required_excel_tokens = (
        'id="excelExportModal"',
        "this.excelExportScope = 'all'",
        "this.excelExportTags = new Set()",
        "this.excelExportRatings = new Set()",
        'value="ratings"',
        'id="excelExportRatingPanel"',
        'id="excelExportColumnsPanel"',
        'name="excelExportColumn"',
        f"? ['word', 'partOfSpeech', 'meaning', '{implementation_secondary_field}', 'example']",
        f"new Set(['word', 'partOfSpeech', 'meaning', '{implementation_secondary_field}', 'example', 'reading', 'pronunciationNote', 'userNote', 'similarWords'])",
        "this.excelExportSelectedColumns.size === 0",
        "请至少选择一个导出列",
        "some(tag => selected.has(",
        "this.excelExportRatings.has(this.normalizeExcelExportRating(word?.rating))",
        "const firstExample = this.getParsedExamples(word)[0]",
        f"{special_language_flag} ? '中文释义' : '中文意思'",
        f"title: '{implementation_secondary_title}'",
        f'id="{implementation_secondary_option_id}"',
        "window.showSaveFilePicker",
        "await fileHandle.createWritable()",
        "浏览器默认下载位置",
        "title: '相近词汇'",
        "this.getSimilarWords(word, Number.POSITIVE_INFINITY).map(similarWord =>",
        ".join('：')",
        "const lastColumnName = columnNames[columnNames.length - 1]",
        "name: 'xl/worksheets/sheet1.xml'",
        "name: 'xl/styles.xml'",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".xlsx`",
    )
    for token in required_excel_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: Excel 导出缺少实现标记 {token}")
    if 'excelExportChooseLocation' in content or 'excel-export-save-location' in content:
        fail(errors, f"{relative_path}: Excel 导出不得显示保存位置开关")
    required_excel_import_tokens = (
        'id="importExcelBtn"',
        'id="importExcelFileInput"',
        'accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"',
        "importVocabularyExcelFile(event)",
        "getVocabularyExcelImportDefinitions()",
        "readVocabularyXlsxEntries(file)",
        "parseVocabularyWorksheetRows(sheetXml, sharedStringsXml = '')",
        "parseVocabularyXlsxFile(file)",
        "prepareVocabularyExcelImport(rows)",
        "'__EVIE_WORD_ID__'",
        f"if ({special_language_flag}) definitions.push({{ key: '{implementation_secondary_field}', title: '{implementation_secondary_title}' }})",
        f"target.{implementation_secondary_field} = value.trim()",
        "旧版文件没有词条标识时，第一列表头必须保持为“单词”",
        "第一行字段名称被修改、重复或顺序不正确",
        "第 ${item.excelRow} 行的词条标识不存在",
        "this.saveLocalVersionUndoSnapshot('Excel 导入')",
        "this.markPendingCloudChanges(plan.changedIds, plan.changedAt, 'user', plan.changedFieldsById)",
        "this.saveData({ reportFailure: false })",
        "await this.confirmLastSaveDataDurableFallback()",
        "await this.discardCloudSyncUndoSnapshot(snapshotId)",
        "cloud: { rows: [], revision: this.getCloudBaselineRevision(), available: false }",
        "此版本只记录了本浏览器状态，不能恢复云端",
    )
    for token in required_excel_import_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: Excel 严格回导缺少实现标记 {token}")
    if secondary_field:
        secondary_field = str(secondary_field)
        if not secondary_input_id or parser.elements_by_id.get(str(secondary_input_id)) is None:
            fail(errors, f"{relative_path}: 缺少第二释义输入框 #{secondary_input_id}")
        if secondary_title and f">{secondary_title}</" not in content:
            fail(errors, f"{relative_path}: 缺少第二释义标题 {secondary_title}")
        for badge_class in secondary_badge_classes:
            if f".{badge_class}" not in content or f'class="{badge_class}"' not in content:
                fail(errors, f"{relative_path}: 第二释义缺少 {badge_class} 样式或渲染")
        secondary_tokens = (
            f"word.{secondary_field}",
            f"w.{secondary_field}",
            f"target.{secondary_field} = value.trim()",
            f"'{secondary_field}'",
        )
        for token in secondary_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 第二释义未完整接入展示、保存、云字段或 Excel：缺少 {token}")
        if language_code == "work":
            for forbidden_token in ('id="inputKrMeaning"', 'value="krMeaning"', "word.krMeaning", "w.krMeaning"):
                if forbidden_token in content:
                    fail(errors, f"{relative_path}: WORK 必须只使用 enMeaning，仍残留 {forbidden_token}")

    main_search_contract = contract.get("dataContracts", {}).get("mainSearch", {})
    expected_search_fields = main_search_contract.get(f"{language_code}Fields", [])
    required_main_search_excluded_fields = [
        "tags",
        "userNote",
        "pronunciationNote",
        "partOfSpeech",
    ]
    if (
        main_search_contract.get("matching") != "trimmed-case-insensitive-substring"
        or main_search_contract.get("comparisonNormalization") != "query-and-candidate-fields-lowercased-before-includes"
        or main_search_contract.get("excludedAuxiliaryFields") != required_main_search_excluded_fields
        or main_search_contract.get("exampleFields") != ["examples[].example", "examples[].trans", "example", "exampleTrans"]
        or main_search_contract.get("priority") != ["word", "reading", "meaning-and-profile-secondary", "examples"]
        or main_search_contract.get("withinPriorityOrder") != "preserve-active-created-or-rating-sort"
        or main_search_contract.get("exampleScope") != "all-parsed-source-and-translation-pairs"
        or main_search_contract.get("examplePreview") != "first-matching-pair-when-example-is-highest-match"
        or main_search_contract.get("highlight") != "safe-escaped-mark-elements-in-visible-search-fields"
    ):
        fail(errors, "质量契约：主搜索匹配、字段优先级、例句预览或安全高亮契约不完整")
    required_main_search_tokens = [
        "normalizeMainSearchText(value) {",
        "getMainSearchMatch(word, query = this.searchQuery) {",
        "const q = this.normalizeMainSearchText(query).trim();",
        "this.getParsedExamples(word).findIndex",
        "this.normalizeMainSearchText(pair?.example).includes(q)",
        "this.normalizeMainSearchText(pair?.trans).includes(q)",
        "return exampleIndex >= 0 ? { rank: 3, field: 'example', exampleIndex } : null;",
        "sortWordsBySearchPriority(items) {",
        "|| left.index - right.index",
        "filtered = this.sortWordsBySearchPriority(filtered);",
        "highlightSearchMatch(value) {",
        "this.escapeHtml(text.slice(matchIndex, matchIndex + query.length))",
        '<mark class="search-match-highlight">',
        "searchMatch?.rank === 3",
        "parsedExamples[searchMatch.exampleIndex]",
        "this.highlightSearchMatch(firstEx.example)",
        "this.highlightSearchMatch(firstEx.trans)",
    ]
    for token in required_main_search_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 主搜索优先级、例句检索或安全高亮实现不完整：缺少 {token}")
    for rank, field in enumerate(expected_search_fields[:3]):
        if f"this.normalizeMainSearchText(word.{field}).includes(q)" not in content:
            fail(errors, f"{relative_path}: 主搜索字段 {field} 未与小写查询执行同尺度比较")
        if f"return {{ rank: {rank}, field: '{field}', exampleIndex: -1 }};" not in content:
            fail(errors, f"{relative_path}: 主搜索字段 {field} 优先级不符合契约")
    for field in expected_search_fields[3:]:
        if f"this.normalizeMainSearchText(word.{field}).includes(q)" not in content:
            fail(errors, f"{relative_path}: 主搜索缺少 profile 第二释义字段 {field}")
        if f"return {{ rank: 2, field: '{field}', exampleIndex: -1 }};" not in content:
            fail(errors, f"{relative_path}: profile 第二释义 {field} 未归入释义优先级")

    similar_search_contract = contract.get("dataContracts", {}).get("similarWordSearch", {})
    expected_similar_fields = similar_search_contract.get(f"{language_code}Fields", [])
    base_similar_fields = ["word", "reading", "meaning"]
    expected_profile_secondary_field = "enMeaning" if language_code == "work" else None
    if expected_similar_fields != (
        base_similar_fields + ([expected_profile_secondary_field] if expected_profile_secondary_field else [])
    ):
        fail(errors, f"质量契约：{language_code} 相近词候选搜索字段不符合 profile 隔离规则")
    if (
        similar_search_contract.get("matching") != "trimmed-case-insensitive-substring"
        or similar_search_contract.get("resultLimit") != 20
        or similar_search_contract.get("contexts") != ["word-editor", "detail-modal", "review-back"]
    ):
        fail(errors, "质量契约：相近词候选搜索必须覆盖编辑器、详情与复习，并使用忽略大小写的 20 条子串匹配")
    excluded_similar_fields = list(similar_search_contract.get("excludedAuxiliaryFields", []))
    required_excluded_similar_fields = [
        "examples",
        "example",
        "exampleTrans",
        "tags",
        "userNote",
        "pronunciationNote",
        "partOfSpeech",
    ]
    if excluded_similar_fields != required_excluded_similar_fields:
        fail(errors, "质量契约：相近词候选搜索的辅助字段排除清单不完整或顺序漂移")

    expected_secondary_assignment = (
        "this.SIMILAR_SEARCH_SECONDARY_FIELD = 'enMeaning';"
        if expected_profile_secondary_field
        else "this.SIMILAR_SEARCH_SECONDARY_FIELD = null;"
    )
    if expected_secondary_assignment not in content:
        fail(errors, f"{relative_path}: 相近词搜索第二释义 profile 配置不正确")

    similar_values_match = re.search(
        r"getSimilarWordSearchValues\(word\)\s*\{(.*?)\n\s*\}\n\s*\n\s*matchesSimilarWordSearch\(",
        content,
        re.DOTALL,
    )
    similar_matcher_match = re.search(
        r"matchesSimilarWordSearch\(word, query\)\s*\{(.*?)\n\s*\}\n\s*\n\s*searchModalSimilarWordOptions\(",
        content,
        re.DOTALL,
    )
    modal_similar_search_match = re.search(
        r"searchModalSimilarWordOptions\(input\)\s*\{(.*?)\n\s*\}\n\s*\n\s*addModalSimilarWord\(",
        content,
        re.DOTALL,
    )
    panel_similar_search_match = re.search(
        r"searchSimilarWordOptions\(input, targetWordId\)\s*\{(.*?)\n\s*\}\n\s*\n\s*restoreSimilarWordResultsScroll\(",
        content,
        re.DOTALL,
    )
    if not all((similar_values_match, similar_matcher_match, modal_similar_search_match, panel_similar_search_match)):
        fail(errors, f"{relative_path}: 无法定位相近词候选搜索的共享 helper 或两个调用入口")
    else:
        similar_values_body = similar_values_match.group(1)
        similar_matcher_body = similar_matcher_match.group(1)
        modal_similar_body = modal_similar_search_match.group(1)
        panel_similar_body = panel_similar_search_match.group(1)
        required_similar_value_tokens = (
            "word?.word",
            "word?.reading",
            "word?.meaning",
            "this.SIMILAR_SEARCH_SECONDARY_FIELD",
            "word?.[secondaryField]",
        )
        for token in required_similar_value_tokens:
            if token not in similar_values_body:
                fail(errors, f"{relative_path}: 相近词搜索字段 helper 缺少 {token}")
        for field in excluded_similar_fields:
            if field in similar_values_body:
                fail(errors, f"{relative_path}: 相近词搜索错误纳入辅助字段 {field}")
        required_matcher_tokens = (
            "String(query || '').trim().toLowerCase()",
            "this.getSimilarWordSearchValues(word).some",
            "String(value || '').trim().toLowerCase().includes(normalizedQuery)",
        )
        for token in required_matcher_tokens:
            if token not in similar_matcher_body:
                fail(errors, f"{relative_path}: 相近词搜索大小写无关子串匹配缺少 {token}")
        for context_name, method_body in (
            ("完整编辑器", modal_similar_body),
            ("详情/复习", panel_similar_body),
        ):
            if "this.matchesSimilarWordSearch(word, query)" not in method_body:
                fail(errors, f"{relative_path}: {context_name}没有复用相近词搜索共享 matcher")
            if f".slice(0, {similar_search_contract.get('resultLimit')})" not in method_body:
                fail(errors, f"{relative_path}: {context_name}相近词搜索未遵守结果上限")
            for field in excluded_similar_fields:
                if f"word.{field}" in method_body or f"word?.{field}" in method_body:
                    fail(errors, f"{relative_path}: {context_name}错误直接搜索辅助字段 {field}")
    if resource_contract.get("localIsolation") == "filter-by-current-language":
        allowed_resource_languages = resource_contract.get("allowedLanguages", [])
        required_resource_language_tokens = (
            "this.RESOURCE_DB_VERSION = 3",
            f"this.RESOURCE_LANGUAGE = '{language_code}'",
            "this.RESOURCE_LEGACY_LANGUAGE = 'jp'",
            "store.createIndex('language', 'language', { unique: false })",
            "deletionStore.createIndex('language', 'language', { unique: false })",
            "normalizedRecords.filter(record => record.language === this.RESOURCE_LANGUAGE)",
            "language=eq.${encodeURIComponent(this.RESOURCE_LANGUAGE)}",
            "on_conflict=user_id,language,resource_id",
            "${userId}/${this.RESOURCE_LANGUAGE}/${record.id}/${record.id}.${extension}",
            f"{repr(allowed_resource_languages)}.includes",
        )
        for token in required_resource_language_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 学习资料语言隔离缺少实现标记 {token}")
    if resource_contract.get("manualOrderField") == "sortOrder":
        required_resource_order_tokens = (
            ".resource-file-drag-handle {",
            "touch-action: none;",
            "dragHandle.addEventListener('pointerdown'",
            "dragHandle.addEventListener('keydown'",
            "async persistResourceFileOrder(orderedIds, focusResourceId = '')",
            "await this.putResourceRecords(reordered);",
            "sortOrder: index,",
            "orderUpdatedAt,",
            "orderDirty: true",
            "isResourceOrderSchemaError(data, status = 0)",
            "async upsertResourceOrderRows(accessToken, userId, records)",
            "missing=default",
            "sort_order",
            "order_updated_at",
            "orderSynced === false",
        )
        for token in required_resource_order_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 学习资料手动排序缺少实现标记 {token}")
        if resource_contract.get("manualOrderCloudFallback") == "local-order-remains-pending-when-columns-unavailable":
            fallback_tokens = (
                "this._resourceOrderCloudSupported = false;",
                "return fetchPages(false);",
                "await writeRows(false);",
                "Boolean(pendingRecord.orderDirty)",
            )
            for token in fallback_tokens:
                if token not in content:
                    fail(errors, f"{relative_path}: 旧资料云表排序字段降级缺少实现标记 {token}")
    if resource_contract.get("renameButtonPlacement") == "immediately-before-download-button":
        required_resource_rename_tokens = (
            f'id="{resource_contract["renameModalId"]}"',
            f'id="{resource_contract["renameInputId"]}"',
            "renameButton.className = 'resource-file-action rename'",
            "actions.append(dragHandle, renameButton, downloadButton, deleteButton)",
            "openResourceRenameModal(resourceId, trigger = null)",
            "async renameResourceFile()",
            "metadataDirty: true",
            "if (record.metadataDirty &&",
            "metadataDirty: false",
            "当前资料库中已存在同名文件",
            "文件名不能包含",
        )
        for token in required_resource_rename_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 学习资料重命名缺少实现标记 {token}")
        needs_upload_match = re.search(r"const needsUpload = record\?\.blob instanceof Blob && \((.*?)\);", content, re.DOTALL)
        if not needs_upload_match or "updatedAt" in needs_upload_match.group(1):
            fail(errors, f"{relative_path}: 资料改名不得通过 updatedAt 触发 Blob 重复上传")

    similar_contract = contract["dataContracts"]["similarWords"]
    if similar_contract["mode"] == "manual-only":
        required_manual_tokens = (
            "newWord.autoSimilarWordIds = [];",
            "w.autoSimilarWordIds = [];",
            "manualSimilarWordIds",
            "暂无相近表达，可点击右上角＋添加",
        )
        for token in required_manual_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 人工相近表达契约缺少实现标记 {token}")
        forbidden_automatic_tokens = (
            "calculateAutomaticSimilarWords(",
            "automaticWords.concat(",
            "targetWord.autoSimilarWordIds = this.",
        )
        for token in forbidden_automatic_tokens:
            if token in content:
                fail(errors, f"{relative_path}: 仍包含自动相近表达实现 {token}")
    if similar_contract.get("directMutationDurability") == "verified-localStorage-or-confirmed-IndexedDB-before-result":
        required_similar_durability_tokens = (
            "captureDirectWordMutationState()",
            "restoreDirectWordMutationState(snapshot)",
            "persistDirectWordMutationWithFallback(snapshot, failureMessage)",
            "const locallyPersisted = this.saveData({ reportFailure: false });",
            "this.confirmLastSaveDataDurableFallback().then(indexedDbPersisted =>",
            "const mutationSnapshot = this.captureDirectWordMutationState();",
            "this._lastSimilarWordMutationPromise = guardedPersistence;",
        )
        for token in required_similar_durability_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 相近表达直接变更双层耐久缺少实现标记 {token}")
    if similar_contract.get("directMutationFailureBehavior") == "rollback-relations-order-metadata-and-pending-cloud-state":
        for token in (
            "this.words = JSON.parse(snapshot.wordsJson);",
            "this.savePendingCloudChanges(JSON.parse(snapshot.pendingJson || '{}'))",
            "相近表达保存失败：浏览器的 localStorage 与 IndexedDB 均未能持久保存",
        ):
            if token not in content:
                fail(errors, f"{relative_path}: 相近表达直接变更失败回滚缺少实现标记 {token}")
    if similar_contract.get("directMutationInFlightGuard") is True and "if (this._similarWordMutationInFlight) return false;" not in content:
        fail(errors, f"{relative_path}: 相近表达直接变更缺少等待期间防重复事务守卫")

    card_actions_contract = contract["uiContracts"]["cardActions"]
    if card_actions_contract.get("statusMutationDurability") == "verified-localStorage-or-confirmed-IndexedDB-before-result":
        for token in (
            "setMasteredMutationPending(wordId, pending)",
            "if (this._masteredMutationInFlight) return false;",
            "const mutationSnapshot = this.captureDirectWordMutationState();",
            "this.persistDirectWordMutationWithFallback(mutationSnapshot, '⚠️ 学习状态保存失败",
            "this._lastMasteredMutationPromise = guardedPersistence;",
        ):
            if token not in content:
                fail(errors, f"{relative_path}: 学习状态切换双层耐久缺少实现标记 {token}")
    if card_actions_contract.get("statusMutationFailureBehavior") == "rollback-mastered-metadata-and-pending-cloud-state":
        toggle_match = re.search(r"toggleMastered\(id\)\s*\{(.*?)\n\s*deleteWord\(id\)", content, re.DOTALL)
        toggle_body = toggle_match.group(1) if toggle_match else ""
        for token in (
            "captureDirectWordMutationState()",
            "persistDirectWordMutationWithFallback",
            "if (!persisted) return false;",
            "this.syncMasteredWidgets(id);",
        ):
            if token not in toggle_body:
                fail(errors, f"{relative_path}: 学习状态切换失败回滚或视图恢复缺少实现标记 {token}")
    if card_actions_contract.get("statusMutationInFlightGuard") is True and "this.setMasteredMutationPending(id, true);" not in content:
        fail(errors, f"{relative_path}: 学习状态切换等待备用存储时未禁用同词条控件")

    if card_actions_contract.get("deleteMutationDurability") == "verified-localStorage-or-confirmed-IndexedDB-before-result":
        for token in (
            "&& !SafeStorage.hasVolatileValue(this.DELETED_KEY);",
            "const deletedRecords = this.getDeletedRecords ? this.getDeletedRecords() : {};",
            "deletedJson: JSON.stringify(deletedRecords || {})",
            "this.saveDeletedRecords(JSON.parse(snapshot.deletedJson || '{}'))",
            "const mutationSnapshot = this.captureDirectWordMutationState();",
            "this.persistDirectWordMutationWithFallback(",
            "'⚠️ 删除失败：浏览器的 localStorage 与 IndexedDB 均未能持久保存，请重试'",
            "this._lastWordDeletionMutationPromise = guardedPersistence;",
        ):
            if token not in content:
                fail(errors, f"{relative_path}: 词条删除双层耐久事务缺少实现标记 {token}")
    if card_actions_contract.get("deleteMutationInFlightGuard") is True:
        for token in (
            "if (this._wordDeletionMutationInFlight || !id) return false;",
            "setWordDeletionPending(wordId, pending)",
            "this._wordDeletionMutationInFlight = true;",
            "deleteButton.disabled = Boolean(pending);",
            "deleteButton.setAttribute('aria-busy', 'true');",
            "deleteButton.removeAttribute('aria-busy');",
            "this._wordDeletionMutationInFlight = false;",
        ):
            if token not in content:
                fail(errors, f"{relative_path}: 词条删除等待期防重复或按钮忙碌态缺少实现标记 {token}")
    if card_actions_contract.get("deleteMutationFailureBehavior") == "rollback-words-deleted-records-and-pending-cloud-state-refresh-all-views":
        for token in (
            "this.words = JSON.parse(snapshot.wordsJson);",
            "this.savePendingCloudChanges(JSON.parse(snapshot.pendingJson || '{}'))",
            "this.saveDeletedRecords(JSON.parse(snapshot.deletedJson || '{}'))",
            "this.renderWordList();",
            "this.updateStats();",
        ):
            if token not in content:
                fail(errors, f"{relative_path}: 词条删除双层失败回滚三份状态或刷新视图缺少实现标记 {token}")

    detail_actions_contract = contract["uiContracts"]["detailModalActions"]
    detail_delete_id = str(detail_actions_contract.get("deleteButtonId") or "")
    detail_speak_id = str(detail_actions_contract.get("speakButtonId") or "")
    detail_edit_id = str(detail_actions_contract.get("editButtonId") or "")
    detail_delete_element = parser.elements_by_id.get(detail_delete_id)
    detail_speak_element = parser.elements_by_id.get(detail_speak_id)
    detail_edit_element = parser.elements_by_id.get(detail_edit_id)
    if not detail_delete_element:
        fail(errors, f"{relative_path}: 详情底栏缺少紧凑删除按钮 #{detail_delete_id}")
    else:
        delete_attrs = detail_delete_element.get("attrs", {})
        expected_accessible_name = str(detail_actions_contract.get("deleteAccessibleName") or "")
        if detail_delete_element.get("tag") != "button" or delete_attrs.get("type") != "button":
            fail(errors, f"{relative_path}: #{detail_delete_id} 必须是 type=button 的独立按钮")
        if delete_attrs.get("aria-label") != expected_accessible_name or delete_attrs.get("title") != expected_accessible_name:
            fail(errors, f"{relative_path}: #{detail_delete_id} 的 title 与 aria-label 必须为 {expected_accessible_name!r}")
        if "detail-delete-btn" not in str(delete_attrs.get("class", "")).split():
            fail(errors, f"{relative_path}: #{detail_delete_id} 缺少 detail-delete-btn 紧凑危险操作类")
    if not detail_speak_element or detail_speak_element.get("previous_sibling_id") != detail_delete_id:
        fail(errors, f"{relative_path}: 详情删除按钮必须紧邻位于发音按钮左侧")
    if not detail_edit_element or detail_edit_element.get("previous_sibling_id") != detail_speak_id:
        fail(errors, f"{relative_path}: 详情底栏顺序必须为删除、发音、编辑")

    detail_delete_css = re.search(r"\.detail-delete-btn\s*\{([^}]*)\}", content, re.DOTALL)
    detail_delete_css_body = detail_delete_css.group(1) if detail_delete_css else ""
    expected_delete_size = int(detail_actions_contract.get("deleteControlSizePx") or 0)
    for css_token in (
        f"flex: 0 0 {expected_delete_size}px;",
        f"width: {expected_delete_size}px;",
        f"min-width: {expected_delete_size}px;",
        f"height: {expected_delete_size}px;",
        "color: var(--accent-danger);",
    ):
        if css_token not in detail_delete_css_body:
            fail(errors, f"{relative_path}: 详情删除按钮缺少紧凑危险样式 {css_token}")

    required_detail_delete_tokens = (
        "document.getElementById('detailDeleteBtn')?.addEventListener('click', (e) => {",
        "e.stopPropagation();",
        "this.deleteCurrentDetailWord();",
        "deleteCurrentDetailWord() {",
        "const wordId = this.currentDetailWordId;",
        "if (!wordId) return false;",
        "const deletion = this.deleteWord(wordId);",
        "const finish = deleted => {",
        "if (!deletion || typeof deletion.then !== 'function') return finish(deletion);",
        "const uiCompletion = Promise.resolve(deletion).then(finish);",
        "this._lastWordDeletionUiPromise = uiCompletion;",
        "return uiCompletion;",
    )
    for token in required_detail_delete_tokens:
        if token not in content:
            fail(errors, f"{relative_path}: 详情删除交互缺少实现标记 {token}")

    expected_detail_delete_contract = {
        "nestedSuccessBehavior": "pop-stale-history-until-nearest-existing-parent-rerender-parent-and-preserve-earlier-history",
        "rootSuccessBehavior": "close-detail-and-clear-history-and-current-detail-id-when-no-valid-parent-remains",
        "staleHistoryBehavior": "skip-missing-and-deleted-history-entries-before-returning-or-closing",
        "contextChangedDuringPendingBehavior": "do-not-reopen-or-overwrite-a-different-current-detail-context",
    }
    for field, expected_value in expected_detail_delete_contract.items():
        if detail_actions_contract.get(field) != expected_value:
            fail(errors, f"质量契约：详情删除字段 {field} 必须为 {expected_value!r}")

    go_back_match = re.search(
        r"\n\s*goBackDetailModal\(\)\s*\{(.*?)\n\s*closeDetailModal\(",
        content,
        re.DOTALL,
    )
    go_back_body = go_back_match.group(1) if go_back_match else ""
    for token in (
        "if (!Array.isArray(this.detailModalHistory))",
        "while (this.detailModalHistory.length > 0)",
        "this.detailModalHistory.pop()",
        "String(word.id) === String(prevWordId)",
        "if (!previousWord) continue;",
        "this.showDetailModal(previousWord.id, true);",
        "return true;",
        "return false;",
    ):
        if token not in go_back_body:
            fail(errors, f"{relative_path}: 详情返回栈未实现陈旧历史跳过或最近有效上级返回 {token}")

    detail_delete_match = re.search(
        r"\n\s*deleteCurrentDetailWord\(\)\s*\{(.*?)\n\s*deleteWord\(id\)",
        content,
        re.DOTALL,
    )
    detail_delete_body = detail_delete_match.group(1) if detail_delete_match else ""
    delete_failure_index = detail_delete_body.find("if (!deleted) return false;")
    context_guard_index = detail_delete_body.find("if (String(this.currentDetailWordId || '') !== String(wordId)) return true;")
    return_parent_index = detail_delete_body.find("if (!this.goBackDetailModal()) this.closeDetailModal();")
    if min(delete_failure_index, context_guard_index, return_parent_index) < 0:
        fail(errors, f"{relative_path}: 详情删除成功结算缺少失败保护、上下文变化保护或条件式上级返回")
    elif not (delete_failure_index < context_guard_index < return_parent_index):
        fail(errors, f"{relative_path}: 详情删除必须先拒绝失败，再保护已变化上下文，最后执行返回上级或关闭根详情")

    delete_word_match = re.search(
        r"\n\s*deleteWord\(id\)\s*\{(.*?)\n\s*getSearchFilteredWords\(",
        content,
        re.DOTALL,
    )
    delete_word_body = delete_word_match.group(1) if delete_word_match else ""
    if not delete_word_body:
        fail(errors, f"{relative_path}: 无法定位共享 deleteWord(id) 删除管线")
    else:
        confirmation_index = delete_word_body.find("confirm(")
        snapshot_index = delete_word_body.find("const mutationSnapshot = this.captureDirectWordMutationState()")
        tombstone_index = delete_word_body.find("this.recordDeletedWord(target)")
        filter_index = delete_word_body.find("this.words = this.words.filter")
        persistence_index = delete_word_body.find("this.persistDirectWordMutationWithFallback(")
        if confirmation_index < 0 or any(index < 0 for index in (snapshot_index, tombstone_index, filter_index, persistence_index)):
            fail(errors, f"{relative_path}: deleteWord 缺少确认、删除前快照、墓碑、过滤或双层持久化步骤")
        elif not (confirmation_index < snapshot_index < tombstone_index < filter_index < persistence_index):
            fail(errors, f"{relative_path}: deleteWord 必须先确认和快照，再依次写墓碑、过滤词库并启动双层持久化")
        for token in (
            "if (!confirm(",
            "if (!target) return false;",
            "this.showToast('⏳ 正在删除…');",
            "if (!persisted) return false;",
            "this.showToast('🗑️ 已删除');",
            "const guardedPersistence = Promise.resolve(persistence).then(finish).finally(release);",
        ):
            if token not in delete_word_body:
                fail(errors, f"{relative_path}: deleteWord 取消、失败或成功返回语义缺少 {token}")

    word_copy_contract = contract["uiContracts"]["wordCopyControl"]
    expected_copy_contexts = ["list-card-title", "detail-modal-title", "similar-word-card-title"]
    if word_copy_contract.get("contexts") != expected_copy_contexts:
        fail(errors, "质量契约：词条复制控件必须精确覆盖列表、详情和相近表达卡片标题")
    if word_copy_contract.get("copiedValue") != "word-field-only":
        fail(errors, "质量契约：复制控件只允许复制真实 word 字段")
    copy_handler = str(word_copy_contract.get("sharedHandler") or "")
    if copy_handler != "copyWordText":
        fail(errors, "质量契约：三类复制控件必须共用 copyWordText 管线")
    similar_copy_class = str(word_copy_contract.get("similarCardClass") or "")
    if similar_copy_class != "similar-word-copy-btn":
        fail(errors, "质量契约：相近表达复制按钮必须使用独立 similar-word-copy-btn 标记")
    similar_copy_hosts = list(word_copy_contract.get("similarCardSharedHosts", []))
    if similar_copy_hosts != ["detailSimilarBlock", "cardBackSimilarBlock"]:
        fail(errors, "质量契约：相近表达复制按钮必须同时覆盖详情与复习背面宿主")

    copy_method_match = re.search(
        rf"async\s+{re.escape(copy_handler)}\(event, wordId = null, button = null\)\s*\{{(.*?)\n\s*openExcelExportModal\(",
        content,
        re.DOTALL,
    )
    copy_method_body = copy_method_match.group(1) if copy_method_match else ""
    for token in (
        "event.preventDefault();",
        "event.stopPropagation();",
        "const text = String(word?.word || '').trim();",
        "navigator.clipboard.writeText(text)",
        "document.createElement('textarea')",
        "document.execCommand('copy')",
        "button.textContent = '✓';",
        "this.showToast(`✅ 已复制：${text}`)",
    ):
        if token not in copy_method_body:
            fail(errors, f"{relative_path}: 共用复制管线缺少 word-only、事件隔离、兼容回退或反馈标记 {token}")

    similar_copy_match = re.search(
        r"renderSimilarBlockHtml\(similarWords, targetWord\)\s*\{(.*?)\n\s*isSimilarWordSortInteractiveTarget\(",
        content,
        re.DOTALL,
    )
    similar_copy_source = similar_copy_match.group(1) if similar_copy_match else ""
    if not similar_copy_source:
        fail(errors, f"{relative_path}: 无法定位相近表达卡片共享模板")
    else:
        copy_button_markup = f'class="word-copy-btn {similar_copy_class}"'
        if not re.search(
            r'<span class="similar-word-text"[^>]*>.*?</span>\s*'
            + re.escape(f'<button type="button" {copy_button_markup}'),
            similar_copy_source,
            re.DOTALL,
        ):
            fail(errors, f"{relative_path}: 相近表达复制按钮必须紧邻位于词条文字右侧")
        for token in (
            copy_button_markup,
            'data-copy-word-id="${this.escapeHtml(String(w.id))}"',
            'aria-label="复制相近词条"',
            'title="复制词条"',
            'onpointerdown="event.stopPropagation()"',
            'ontouchstart="event.stopPropagation()"',
            'onkeydown="event.stopPropagation()"',
            f'{copy_handler}(event, this.dataset.copyWordId, this)',
        ):
            if token not in similar_copy_source:
                fail(errors, f"{relative_path}: 相近表达复制按钮缺少字段身份、无障碍或父级事件隔离标记 {token}")
    for host_id in similar_copy_hosts:
        if not re.search(
            rf"(?:getElementById|byId)\('{re.escape(host_id)}'\).{{0,500}}renderSimilarBlockHtml",
            content,
            re.DOTALL,
        ):
            fail(errors, f"{relative_path}: #{host_id} 未使用包含复制按钮的相近表达共享模板")

    word_copy_css_match = re.search(r"\.word-copy-btn\s*\{([^}}]*)\}", content, re.DOTALL)
    word_copy_css = word_copy_css_match.group(1) if word_copy_css_match else ""
    expected_copy_size = int(word_copy_contract.get("controlSizePx") or 0)
    for css_token in (
        f"flex: 0 0 {expected_copy_size}px;",
        f"width: {expected_copy_size}px;",
        f"height: {expected_copy_size}px;",
    ):
        if css_token not in word_copy_css:
            fail(errors, f"{relative_path}: 复制按钮缺少契约规定的紧凑样式 {css_token}")
    similar_copy_css_match = re.search(
        rf"\.{re.escape(similar_copy_class)}\s*\{{([^}}]*)\}}",
        content,
        re.DOTALL,
    )
    if not similar_copy_css_match or "align-self: center;" not in similar_copy_css_match.group(1):
        fail(errors, f"{relative_path}: 相近表达复制按钮缺少标题行居中对齐样式")

    user_note_selection_contract = contract["uiContracts"]["userNoteTextSelection"]
    expected_user_note_contexts = ["list-card", "detail-modal", "review-card", "similar-word-card"]
    if user_note_selection_contract.get("contexts") != expected_user_note_contexts:
        fail(errors, "质量契约：只读说明文本选择必须覆盖列表、详情、复习和相近表达")
    if user_note_selection_contract.get("eventIsolation") != ["pointerdown", "touchstart", "click"]:
        fail(errors, "质量契约：说明选区必须隔离指针、触屏和点击冒泡")
    if user_note_selection_contract.get("storageMutation") is not False:
        fail(errors, "质量契约：选择只读说明不得写入词库或存储")
    user_note_selection_css_match = re.search(
        r"\.user-note-row,\s*\.user-note-display,\s*\.user-note-text\s*\{([^}]*)\}",
        content,
        re.DOTALL,
    )
    user_note_selection_css = user_note_selection_css_match.group(1) if user_note_selection_css_match else ""
    for css_token in ("user-select: text;", "-webkit-user-select: text;", "-webkit-touch-callout: default;"):
        if css_token not in user_note_selection_css:
            fail(errors, f"{relative_path}: 说明文本选择作用域缺少 {css_token}")
    user_note_text_css_blocks = re.findall(r"\.user-note-text\s*\{([^}]*)\}", content, re.DOTALL)
    if not any("cursor: text;" in block for block in user_note_text_css_blocks):
        fail(errors, f"{relative_path}: 说明正文缺少文本选择光标")
    user_note_renderer_match = re.search(
        r"renderUserNoteHtml\(word, context = 'card'\)\s*\{(.*?)\n\s*renderPronunciationNoteHtml\(",
        content,
        re.DOTALL,
    )
    user_note_renderer = user_note_renderer_match.group(1) if user_note_renderer_match else ""
    for token in (
        'class="user-note-row"',
        'onpointerdown="event.stopPropagation()"',
        'ontouchstart="event.stopPropagation()"',
        'onclick="event.stopPropagation()"',
    ):
        if token not in user_note_renderer:
            fail(errors, f"{relative_path}: 说明共享模板缺少选区父手势隔离标记 {token}")
    if "preventDefault" in user_note_renderer:
        fail(errors, f"{relative_path}: 说明共享模板不得取消浏览器默认文本选择")

    pronunciation_contract = contract["uiContracts"]["inlinePronunciationNote"]
    if pronunciation_contract.get("emptyActivationPersistence") == "no-write-no-failure-feedback":
        start_note_match = re.search(
            r"async\s+startWordCardPronunciationNoteEdit\([^)]*\)\s*\{(.*?)\n\s*async\s+saveWordCardPronunciationNote",
            content,
            re.DOTALL,
        )
        start_note_body = start_note_match.group(1) if start_note_match else ""
        if not start_note_body or "this.saveData(" in start_note_body:
            fail(errors, f"{relative_path}: 发音备注＋打开空白编辑器时不得直接写存储")
    if pronunciation_contract.get("indexedDbFallback") == "await-queued-transaction-before-success-or-failure":
        required_note_durability_tokens = (
            "async saveWordCardPronunciationNote(input, wordId)",
            "async deleteWordCardPronunciationNote(event, wordId)",
            "let persisted = this.saveData({ reportFailure: false });",
            "persisted = await this.confirmLastSaveDataDurableFallback();",
            "浏览器的 localStorage 与 IndexedDB 均未能持久保存",
        )
        for token in required_note_durability_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 发音备注双层耐久保存缺少实现标记 {token}")
    if "similar-word-card-title" in pronunciation_contract["contexts"]:
        required_similar_note_tokens = (
            "const cleanPronunciationNote = typeof w.pronunciationNote === 'string' ? w.pronunciationNote.trim() : '';",
            '<span class="similar-word-pronunciation-note"',
            'title="${this.escapeHtml(cleanPronunciationNote)}"',
            '>${this.escapeHtml(cleanPronunciationNote)}</span>',
            ".similar-word-pronunciation-note {",
            "color: #f6a96b;",
            "text-overflow: ellipsis;",
        )
        for token in required_similar_note_tokens:
            if token not in content:
                fail(errors, f"{relative_path}: 相近表达发音备注展示缺少实现标记 {token}")
        if pronunciation_contract.get("similarWordVerticalAlignment") == "typographic-baseline":
            baseline_title_css = ".similar-word-title {\n  display: flex;\n  align-items: baseline;"
            if baseline_title_css not in content:
                fail(errors, f"{relative_path}: 相近表达标题中的词条、读音与发音备注必须按文字基线对齐")
        if pronunciation_contract.get("similarWordSharedLineHeight") == 1.25:
            for selector in (".similar-word-text", ".similar-word-reading", ".similar-word-pronunciation-note"):
                css_block = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", content, re.DOTALL)
                if not css_block or "line-height: 1.25;" not in css_block.group(1):
                    fail(errors, f"{relative_path}: {selector} 必须使用契约规定的 1.25 统一行高")
        if pronunciation_contract.get("similarWordWordAndReadingLayout") == "complete-single-line-non-shrinking":
            nowrap_requirements = {
                ".similar-word-title": ("min-width: 0;", "overflow: hidden;", "white-space: nowrap;"),
                ".similar-word-text": ("flex: 0 0 auto;", "white-space: nowrap;"),
                ".similar-word-reading": ("flex: 0 0 auto;", "white-space: nowrap;"),
            }
            for selector, required_tokens in nowrap_requirements.items():
                css_block = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", content, re.DOTALL)
                if not css_block or any(token not in css_block.group(1) for token in required_tokens):
                    fail(errors, f"{relative_path}: {selector} 未保证相近表达词条与读音完整单行且不可收缩")
        if (
            pronunciation_contract.get("similarWordShrinkPriority") == "pronunciation-note-before-word-or-reading"
            and pronunciation_contract.get("similarWordPronunciationNoteOverflow") == "remaining-width-ellipsis"
        ):
            note_css = re.search(r"\.similar-word-pronunciation-note\s*\{([^}]*)\}", content, re.DOTALL)
            note_tokens = (
                "flex: 1 1 auto;",
                "min-width: 0;",
                "overflow: hidden;",
                "text-overflow: ellipsis;",
                "white-space: nowrap;",
            )
            if not note_css or any(token not in note_css.group(1) for token in note_tokens):
                fail(errors, f"{relative_path}: 相近表达发音备注未按契约优先收缩并使用省略号")
        reading_markup = '${cleanReading ? `<span class="similar-word-reading"'
        note_markup = '${cleanPronunciationNote ? `<span class="similar-word-pronunciation-note"'
        if reading_markup not in content or note_markup not in content or content.index(reading_markup) > content.index(note_markup):
            fail(errors, f"{relative_path}: 相近表达发音备注必须紧随读音标注之后")


def main() -> None:
    errors: list[str] = []
    if not CONTRACT_PATH.is_file():
        print("[CONTRACT][FAIL] 缺少 config/quality-contract.json")
        raise SystemExit(1)
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))

    authority = contract["authority"]
    for key in ("architecture", "dataContract"):
        require_file(errors, authority[key])
    for decision in authority["decisions"]:
        decision_path = require_file(errors, decision)
        if decision_path.is_file() and "状态：Accepted" not in decision_path.read_text(encoding="utf-8"):
            fail(errors, f"{decision}: ADR 尚未标记为 Accepted")

    for app in contract["mirroredApps"]:
        validate_app(errors, app, contract)

    agents_path = require_file(errors, "AGENTS.md")
    if agents_path.is_file():
        agents = agents_path.read_text(encoding="utf-8")
        required_markers = (
            "config/quality-contract.json",
            "python scripts/run_quality_gate.py",
            "ADR-001",
            "ADR-002",
        )
        for marker in required_markers:
            if marker not in agents:
                fail(errors, f"AGENTS.md 缺少质量契约标记: {marker}")
        forbidden_markers = (
            "放置在 `#wordList` 容器内部的最末尾",
            "必须根据单词/表达的中文释义与标签进行语义相似度聚类",
            "已有存量词条保留既有自动快照不动",
            "加入 note 时双向持久关联",
            "包含 `🔊` 发音朗读、`✅ 掌握 / 🔄 学习中` 状态切换",
        )
        for marker in forbidden_markers:
            if marker in agents:
                fail(errors, f"AGENTS.md 仍包含已被 ADR 替代的规则: {marker}")

    test_path = require_file(errors, "test_vocab_apps.py")
    if test_path.is_file():
        test_source = test_path.read_text(encoding="utf-8")
        if "PROJECT_ROOT = Path(__file__).resolve().parent" not in test_source:
            fail(errors, "test_vocab_apps.py 未使用跨平台项目根路径")
        if "C:\\Users\\" in test_source:
            fail(errors, "test_vocab_apps.py 仍包含用户机器绝对路径")

    workflow_path = require_file(errors, ".github/workflows/quality.yml")
    if workflow_path.is_file() and "python scripts/run_quality_gate.py" not in workflow_path.read_text(encoding="utf-8"):
        fail(errors, "GitHub Actions 未运行完整质量门禁")

    if errors:
        print("[CONTRACT][FAIL] 项目质量契约不一致：")
        for error in errors:
            print(f"  - {error}")
        raise SystemExit(1)

    print("[CONTRACT][PASS] 架构决策、四端 DOM 和质量门禁配置一致。")


if __name__ == "__main__":
    main()
