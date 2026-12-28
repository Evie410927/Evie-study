#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
===============================================================================
单词本自动化测试脚本 (test_vocab_apps.py)
===============================================================================
用途: 对 standalone_kr_vocab.html (韩语)、standalone_jp_vocab.html (日语)、
     standalone_en_vocab.html (英语) 和 standalone_work_vocab.html (工作术语)
     进行 UI 布局、Header 按钮点击、DOM 节点、事件绑定、DOM 空安全、筛选联动、卡片复习纵向绝对撑满及全量卡片宽度的自动化断言测试。

触发方式: 当用户输入 "单词本自动化测试" 或 "note auto test" 时自动运行此脚本。
===============================================================================
"""

import os
import json
import re
import sys
import io
import tempfile
import time
import zipfile
from pathlib import Path

# 强制标准输出使用 UTF-8
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')

PROJECT_ROOT = Path(__file__).resolve().parent
KR_FILE = str(PROJECT_ROOT / "standalone_kr_vocab.html")
JP_FILE = str(PROJECT_ROOT / "standalone_jp_vocab.html")
EN_FILE = str(PROJECT_ROOT / "standalone_en_vocab.html")
WORK_FILE = str(PROJECT_ROOT / "standalone_work_vocab.html")
SUPABASE_SQL_FILE = str(PROJECT_ROOT / "supabase_vocab_sync.sql")

LANGUAGE_PROFILES = {
    "韩语": {"code": "kr", "app_class": "KrVocabApp", "ocr": "['kor', 'chi_sim']", "tts": "ko-KR", "secondary_field": None, "secondary_title": None, "secondary_input_id": None, "secondary_option_id": None, "secondary_badges": (), "source_label": "韩中例句", "expected_taxonomy_datasets": 2, "document_title": "卡欧随身韩语单词本 KR v5.0", "app_title": "卡欧每天学KR💪", "search_hint": "搜索韩语单词、发音或中文释义..."},
    "日语": {"code": "jp", "app_class": "JpVocabApp", "ocr": "['jpn', 'chi_sim']", "tts": "ja-JP", "secondary_field": "krMeaning", "secondary_title": "韩文释义", "secondary_input_id": "inputKrMeaning", "secondary_option_id": "excelExportKrMeaningOption", "secondary_badges": ("kr-meaning-badge", "kr-badge"), "source_label": "日中例句", "expected_taxonomy_datasets": 3, "document_title": "卡欧随身日语单词本 JP v5.0", "app_title": "卡欧每天学JP💪", "search_hint": "搜索日语单词、假名、中文或韩文释义..."},
    "英语": {"code": "en", "app_class": "EnVocabApp", "ocr": "['eng', 'chi_sim']", "tts": "en-US", "secondary_field": "krMeaning", "secondary_title": "韩文释义", "secondary_input_id": "inputKrMeaning", "secondary_option_id": "excelExportKrMeaningOption", "secondary_badges": ("kr-meaning-badge", "kr-badge"), "source_label": "英中例句", "expected_taxonomy_datasets": 3, "document_title": "卡欧随身英语单词本 EN v5.0", "app_title": "卡欧每天学EN💪", "search_hint": "搜索英语单词、音标、中文或韩文释义..."},
    "工作术语": {"code": "work", "app_class": "WorkVocabApp", "ocr": "['kor', 'chi_sim']", "tts": "ko-KR", "secondary_field": "enMeaning", "secondary_title": "英文释义", "secondary_input_id": "inputEnMeaning", "secondary_option_id": "excelExportEnMeaningOption", "secondary_badges": ("en-meaning-badge", "en-badge"), "source_label": "韩中例句", "expected_taxonomy_datasets": 3, "document_title": "卡欧随身韩语 IT 术语单词本 WORK v5.0", "app_title": "卡欧每天学WORK💪", "search_hint": "搜索韩语 IT 术语、发音、中文或英文释义..."},
}

class VocabAppTester:
    def __init__(self):
        self.passed_count = 0
        self.failed_count = 0
        self.errors = []
        self.quality_contract = json.loads(
            (PROJECT_ROOT / "config" / "quality-contract.json").read_text(encoding="utf-8")
        )

    def is_work_spreadsheet_import(self, item, lang_code):
        work_profile = self.quality_contract["languageProfiles"]["standalone_work_vocab.html"]
        seed_import = work_profile.get("seedImport") or {}
        return bool(
            lang_code == "work"
            and item.get("sourceKind") == seed_import.get("sourceKind") == "userSpreadsheetImport"
        )

    def spreadsheet_import_allows_empty(self, item, field, lang_code):
        work_profile = self.quality_contract["languageProfiles"]["standalone_work_vocab.html"]
        seed_import = work_profile.get("seedImport") or {}
        return self.is_work_spreadsheet_import(item, lang_code) and field in set(seed_import.get("allowedEmptyFields") or [])

    def get_contract_language_profile(self, filepath):
        return self.quality_contract["languageProfiles"][os.path.basename(filepath)]

    def get_required_word_field_ids(self, filepath):
        language_profile = self.get_contract_language_profile(filepath)
        word_editor_profile = language_profile.get("wordEditor") or {}
        default_fields = self.quality_contract["uiContracts"]["requiredWordFields"]["fields"]
        return list(word_editor_profile.get("requiredFields", default_fields))

    def assert_true(self, condition, test_name, error_msg):
        if condition:
            self.passed_count += 1
            print(f"  [PASS] {test_name}")
        else:
            self.failed_count += 1
            full_msg = f"  [FAIL] {test_name}: {error_msg}"
            self.errors.append(full_msg)
            print(full_msg)

    def test_file(self, filepath, lang_name):
        print(f"\n==================================================")
        print(f" 开始测试 [{lang_name}单词本]: {os.path.basename(filepath)}")
        print(f"==================================================")

        if not os.path.exists(filepath):
            self.assert_true(False, f"{lang_name} 文件存在性", f"文件未找到: {filepath}")
            return

        with open(filepath, 'r', encoding='utf-8') as f:
            content = f.read()

        profile = LANGUAGE_PROFILES[lang_name]
        lang_code = profile["code"]
        secondary_field = profile["secondary_field"]
        secondary_title = profile["secondary_title"]
        secondary_input_id = profile["secondary_input_id"]
        secondary_option_id = profile["secondary_option_id"]
        identity_contract = all(token in content for token in (
            f"class {profile['app_class']}",
            f"this.RESOURCE_LANGUAGE = '{lang_code}';",
            f"createSupabaseSyncMethods('{lang_code}')",
            f"<title>{profile['document_title']}</title>",
            f'<meta name="apple-mobile-web-app-title" content="{profile["app_title"]}">',
            f'<span>{profile["app_title"]}</span>',
        ))
        self.assert_true(identity_contract, f"[{lang_name}] 应用身份-文件标题、应用类与语言分区一致", "标题、应用类、RESOURCE_LANGUAGE 或同步语言代码不符合 profile")
        if secondary_field:
            secondary_identity = all(token in content for token in (
                secondary_field,
                f'id="{secondary_input_id}"',
                f'id="{secondary_option_id}"',
                secondary_title,
            ))
            if lang_code == 'work':
                secondary_identity = secondary_identity and 'id="inputKrMeaning"' not in content
            self.assert_true(secondary_identity, f"[{lang_name}] 第二释义-profile 字段、编辑器与导出入口一致", "第二释义字段或 DOM 仍沿用错误语言")

        # ---------------------------------------------------------------------
        # 测试点 1: Header 顶部图标按钮点击兜底测试 (Header Actions Buttons)
        # ---------------------------------------------------------------------
        btn_cloud_sync = bool(re.search(r'id="cloudSyncBtn"[^>]*onclick="[^"]*openCloudSyncOptionsModal', content))
        self.assert_true(btn_cloud_sync, f"[{lang_name}] Header-☁️云端同步按钮兜底点击", "cloudSyncBtn 缺少行内同步方向选择窗口兜底绑定")

        init_body = re.search(r'\n\s*init\(\)\s*\{(.*?)\n\s*\}\n\s*\n\s*loadData\(', content, re.S)
        save_data_body = re.search(r'\n\s*saveData\([^)]*\)\s*\{(.*?)\n\s*\}\n\s*\n\s*(?:async\s+)?confirmLastSaveDataDurableFallback\(', content, re.S)
        strict_manual_upload = (
            'title="选择云端同步方式"' in content
            and bool(init_body) and 'fetchFromCloud(' not in init_body.group(1)
            and bool(init_body) and 'scheduleCloudSync(' not in init_body.group(1)
            and bool(save_data_body) and 'this.scheduleCloudSync()' not in save_data_body.group(1)
            and 'scheduleCloudSync(delay = 350)' in content
            and '严格手动同步' in content
        )
        self.assert_true(strict_manual_upload, f"[{lang_name}] 云同步-编辑后仅入待上传队列且必须手动点击云朵", "页面仍可能在保存或启动时自动上传，绕过云端版本门禁")

        pending_waits_for_click = bool(init_body) and "只有点击云朵才执行版本门禁" in init_body.group(1)
        self.assert_true(pending_waits_for_click, f"[{lang_name}] 云同步-重新打开页面保留待上传修改但不自动抢占云端", "历史待上传修改仍可能在页面启动时绕过版本检查自动上传")

        # Supabase 双端同步回归矩阵：覆盖账号隔离、全字段编辑、删除与冲突合并。
        supabase_configured = (
            "https://orxkrmiqboumwbneworn.supabase.co" in content
            and "sb_publishable_YrhTciM7PjyCIJvdmu5OlA_I1fgsyU4" in content
            and "service_role" not in content
        )
        self.assert_true(supabase_configured, f"[{lang_name}] 云同步-Supabase Project URL 与安全 Publishable key 配置", "Supabase 配置缺失或错误暴露 service_role 高权限密钥")

        cloud_auth = all(token in content for token in (
            "cloudAuthModal", "cloudAuthEmail", "cloudAuthPassword",
            "submitCloudAuth('signin')", "submitCloudAuth('signup')",
            "token?grant_type=refresh_token", "cloudAuthStatus", "setCloudAuthStatus",
            "正在注册账号", "注册请求已提交", "button.disabled = false",
            "getCloudRedirectUrl", "signup?redirect_to=", "consumeCloudAuthCallback",
            "邮箱确认完成，已登录云同步",
        ))
        self.assert_true(cloud_auth, f"[{lang_name}] 云同步-同账号登录注册、弹窗内可见状态与过期令牌刷新", "缺少登录注册、弹窗内状态反馈、按钮恢复或 refresh token 续期逻辑")

        directional_sync_options = all(token in content for token in (
            "openCloudSyncOptionsModal()", "cloudSyncOptionsModal",
            "cloudUploadLocalCheckbox", "cloudDownloadLatestCheckbox", "cloudSyncResourcesCheckbox",
            "cloudSyncExecuteBtn", "cloudDownloadDiscardWarning",
            "词库上传/下载与学习资料同步彼此独立", "只同步云端将永久丢弃本浏览器未上传的修改",
            "上传当前本地版本", "只上传会以本浏览器完整词库覆盖云端",
            "async syncWithSupabase(showToastNotification = true, syncOptions = {})",
            "if (!uploadLocal && downloadCloud)", "if (uploadLocal && !downloadCloud)",
            "const syncResources = syncOptions.syncResources === true",
            "await this.syncResourceLibraryWithSupabase(session, userId)",
            "this.upsertCloudRows(session.access_token, userId, dataRows, true, true)",
            "const cloudOnlyTombstones = authoritative",
            "this.pendingCloudSyncSelection = syncOptions",
        ))
        self.assert_true(directional_sync_options, f"[{lang_name}] 云同步-点击云朵先明确选择上传、下载或双向同步", "缺少双 Checkbox 方向选择、下载覆盖警告或三种同步分支")

        cloud_sync_undo = all(token in content for token in (
            'id="cloudSyncUndoBtn"', 'id="cloudSyncHistoryBtn"',
            "modal.id = 'cloudSyncHistoryModal'", "modal.id = 'cloudSyncUndoConfirmModal'",
            "getCloudSyncUndoHistoryKey()", "saveCloudSyncUndoSnapshot(cloudRows, options, userId)",
            "this.CLOUD_SYNC_UNDO_HISTORY_LIMIT = 2",
            "[snapshot, ...history].slice(0, this.CLOUD_SYNC_UNDO_HISTORY_LIMIT)",
            "if (stored.length !== history.length)",
            "最多保留最近 2 份同步或 Excel 导入前快照",
            "async restoreCloudSyncSnapshot(restoreCloud = false)",
            "buildCloudUndoRestoreRows", "upsertRawCloudRows",
            "Math.max(currentRevision, Number(snapshot.cloud && snapshot.cloud.revision || 0)) + 1",
            "同步前安全快照未能保存，已停止本次词库同步以保护数据",
            "await this.applyLocalCloudSyncUndoSnapshot(snapshot, nextRevision)",
            "该快照属于另一个云同步账号",
        ))
        snapshot_before_word_mutation = (
            content.find("await this.saveCloudSyncUndoSnapshot(cloudRows") >= 0
            and content.find("await this.saveCloudSyncUndoSnapshot(cloudRows") < content.find("await this.replaceLocalWithCloudRows(dataRows)")
        )
        self.assert_true(
            cloud_sync_undo and snapshot_before_word_mutation,
            f"[{lang_name}] 云同步-同步前双端快照、最近两次历史与两种恢复模式",
            "缺少撤销/历史入口、同步前复合快照门禁、两份上限、旧历史裁剪、账号隔离或单调递增恢复 revision",
        )

        per_word_sync = all(token in content for token in (
            "word_id", "payload", "updated_at", "deleted_at",
            "on_conflict=user_id,language,word_id", "resolution=merge-duplicates",
        ))
        self.assert_true(per_word_sync, f"[{lang_name}] 云同步-逐词条全量 payload Upsert", "云端同步没有按 word_id 保存完整卡片字段或缺少 Upsert 防重复")

        paginated_cloud_read = all(token in content for token in (
            "const pageSize = 500", "for (let offset = 0; ; offset += pageSize)",
            "order=word_id.asc", "limit=${pageSize}&offset=${offset}",
            "allRows.push(...data)", "if (data.length < pageSize) break",
            "已停止同步以保护本地词库",
        ))
        self.assert_true(paginated_cloud_read, f"[{lang_name}] 云同步-超过 1000 行时固定排序并循环分页读取完整整库", "云端读取仍是单次请求，1053 个词条可能被 Supabase 1000 行上限截断")

        edit_tracking = all(token in content for token in (
            "wordFingerprint", "markLocallyChangedWords", "word.updatedAt = Math.max(now",
            "if (this.markLocallyChangedWords) this.markLocallyChangedWords()",
        ))
        self.assert_true(edit_tracking, f"[{lang_name}] 云同步-释义/例句/Tag/掌握状态等所有编辑统一更新时间追踪", "saveData 未通过全卡片指纹捕获所有字段修改")

        revision_protocol = all(token in content for token in (
            "CLOUD_BASE_REVISION_KEY", "CLOUD_DEVICE_KEY", "__sync_meta__",
            "getCloudBaselineRevision", "saveCloudBaselineRevision",
            "splitCloudRows", "upsertCloudMeta", "revision", "updatedBy",
        ))
        self.assert_true(revision_protocol, f"[{lang_name}] 云同步-整库版本号与设备同步基线协议", "缺少设备基线或云端整库版本号，无法判断另一设备是否已先上传")

        pending_field_migration = all(token in content for token in (
            "CLOUD_FIELD_PENDING_MIGRATION_KEY",
            "rebuildPendingFieldsFromWordMetadata()",
            "this.markPendingCloudChanges([String(word.id)], changedAt, 'user'",
            "if (this.rebuildPendingFieldsFromWordMetadata) this.rebuildPendingFieldsFromWordMetadata()",
        ))
        self.assert_true(pending_field_migration, f"[{lang_name}] 云同步-升级后从字段元数据一次性重建历史待上传修改", "升级前已改好的词名或星级在待上传队列清空后无法恢复上传权")

        tombstone_sync = all(token in content for token in (
            "getDeletedRecords", "saveDeletedRecords", "recordDeletedWord",
            "const deletedAt = Date.now()", "cloudDeletedAt >= localUpdatedAt",
        ))
        self.assert_true(tombstone_sync, f"[{lang_name}] 云同步-删除 Tombstone 跨设备传播并防止复活", "删除记录未携带时间戳，或云端删除不能覆盖旧的本地卡片")

        lossless_conflict_gate = all(token in content for token in (
            "if (metaRow && (localRevision !== cloudRevision || missingCloudWordCount > 0))",
            "this.mergeCloudRows(dataRows)",
            "const pendingAfterMerge = this.getPendingCloudChanges()",
            "const localOnlyAfterMergeIds = this.getLocalOnlyCloudWordIds(dataRows)",
            "const protectedLocalIds = [...new Set([...pendingAfterMergeIds, ...localOnlyAfterMergeIds])]",
            "await this.upsertCloudRows(session.access_token, userId, dataRows, false)",
            "protectedLocalIds.length > 0", "return true;",
        ))
        self.assert_true(lossless_conflict_gate, f"[{lang_name}] 云同步-版本变化或本地缺词时统一无损合并并补传本机数据", "残缺快照修复仍可能整库覆盖本机新增词，或没有把本地独有卡片补传为下一版本")

        explicit_download_replace = all(token in content for token in (
            "if (!uploadLocal && downloadCloud)",
            "this.replaceLocalWithCloudRows(dataRows)",
            "this.savePendingCloudChanges({})",
        ))
        self.assert_true(explicit_download_replace, f"[{lang_name}] 云同步-仅勾选下载时以云端整库覆盖并清空本机待上传项", "只下载模式没有明确丢弃本机修改，可能在之后重新误上传")

        simple_sync_success_notice = (
            "this.showToast('✅ 上传完成，同步完成')" in content
            and "this.showToast('✅ 同步完成')" in content
            and "this.showToast('✅ 上传完成')" in content
            and all(message not in content for message in (
                '当前已是云端最新版本 ${cloudRevision}',
                '生成云端版本 ${nextRevision}',
                '生成版本 ${nextRevision}',
                '保留并上传本机 ${protectedLocalIds.length} 项数据',
            ))
        )
        self.assert_true(simple_sync_success_notice, f"[{lang_name}] 云同步-成功提示仅显示上传完成或同步完成，不暴露版本号与数量", "点击云朵后的成功 Toast 仍包含云端版本号、词条数量或冗长同步细节")

        current_only_cloud_storage = all(token in content for token in (
            "word_id: '__sync_meta__'",
            'payload: { schema: 1, revision,',
            'on_conflict=user_id,language,word_id',
            '唯一 __sync_meta__ 行会被覆盖，不会保存历次整库快照',
        )) and all(token not in content for token in ('vocab_history', 'revision_history', 'cloud_snapshots'))
        self.assert_true(current_only_cloud_storage, f"[{lang_name}] 云存储-revision 仅覆盖唯一元数据行且不创建历史快照", "同步版本可能被误存为多份历史快照，导致云端容量随点击次数持续增长")

        truncated_snapshot_repair = all(token in content for token in (
            "countUnexplainedMissingCloudWords(rows)",
            "const missingCloudWordCount = this.countUnexplainedMissingCloudWords(dataRows)",
            "missingCloudWordCount > 0",
            "this.mergeCloudRows(dataRows)",
        ))
        self.assert_true(truncated_snapshot_repair, f"[{lang_name}] 云同步-版本相同但本机缺词时无损补全而不覆盖本地新增词", "旧手机快照缺词时仍提前退出，或修复方式会破坏本地独有卡片")

        local_only_recovery = all(token in content for token in (
            "getLocalOnlyCloudWordIds(rows)",
            "const localOnlyCloudWordIds = this.getLocalOnlyCloudWordIds(dataRows)",
            "pendingCount === 0 && localOnlyCloudWordIds.length === 0",
            "locallyPending && localWord && cloudPayload && !cloudDiffers",
            "delete pending[id]",
        ))
        self.assert_true(local_only_recovery, f"[{lang_name}] 云同步-本地独有词强制补传且已一致 pending 自动清理", "待上传标记丢失的本地卡片无法补传，或与云端相同的冗余队列阻断无损修复")

        sync_lock = "this._cloudSyncing" in content and "this._cloudSyncPending" in content
        self.assert_true(sync_lock, f"[{lang_name}] 云同步-并发请求锁与待同步补偿", "连续编辑可能并发上传并产生覆盖竞争")

        guarded_upload = all(token in content for token in (
            "PENDING_CLOUD_KEY", "getPendingCloudChanges", "markPendingCloudChanges",
            "clearUploadedCloudChanges", "forceAll || this.getPendingCloudMeta",
            "this.upsertCloudRows(session.access_token, userId, dataRows, forceAll)",
            "const nextRevision = cloudRevision + 1", "this.upsertCloudMeta",
        ))
        self.assert_true(guarded_upload, f"[{lang_name}] 云同步-基线一致后才差量上传并递增云端版本", "本机修改可能未经过版本门禁就上传，或上传后没有生成新云端版本")

        explicit_error = "PGRST205" in content and "supabase_vocab_sync.sql" in content and "云同步失败" in content
        self.assert_true(explicit_error, f"[{lang_name}] 云同步-缺表/断网/鉴权失败显式提示", "云端异常仍可能被误报为已经同步成功")

        other_langs = {"kr", "jp", "en", "work"} - {lang_code}
        storage_isolation = all(token in content for token in (
            f"this.STORAGE_KEY = 'evie_{lang_code}_vocab_data_v5000'",
            f"this.DELETED_KEY = 'evie_{lang_code}_vocab_deleted_v1'",
            f"k.startsWith('evie_{lang_code}_')",
        )) and all(
            f"k.startsWith('evie_{other}_')" not in content
            and f"this.STORAGE_KEY = 'evie_{other}_vocab_data_v5000'" not in content
            for other in other_langs
        )
        self.assert_true(storage_isolation, f"[{lang_name}] 本地存储-KR/JP/EN/WORK 主数据、墓碑与清理范围隔离", "当前页面的存储键或清理逻辑可能复用/误删另一语言页面数据")

        mirrored_mixin = f"Object.assign({profile['app_class']}.prototype, createSupabaseSyncMethods('{lang_code}'))" in content
        self.assert_true(mirrored_mixin, f"[{lang_name}] 云同步-语言隔离且四端共用镜像同步引擎", "同步引擎未正确挂载到当前语言应用")

        btn_theme_toggle = bool(re.search(r'id="themeToggleBtn"[^>]*onclick="[^"]*toggleTheme', content))
        self.assert_true(btn_theme_toggle, f"[{lang_name}] Header-🌙/☀️主题切换按钮兜底点击", "themeToggleBtn 缺少行内 toggleTheme 兜底绑定")

        btn_quick_add = bool(re.search(r'id="quickAddBtn"[^>]*onclick="[^"]*openWordModal', content))
        self.assert_true(btn_quick_add, f"[{lang_name}] Header-➕加词按钮兜底点击", "quickAddBtn 缺少行内 openWordModal 兜底绑定")

        resource_button = bool(re.search(r'id="resourceLibraryBtn"[^>]*onclick="[^"]*openResourceLibrary', content))
        import_excel_button = bool(re.search(r'id="importExcelBtn"[^>]*onclick="[^"]*importExcelFileInput', content))
        export_excel_button = bool(re.search(r'id="exportExcelBtn"[^>]*onclick="[^"]*openExcelExportModal', content))
        resource_import_export_add_order = (
            content.find('id="resourceLibraryBtn"') >= 0
            and content.find('id="resourceLibraryBtn"') < content.find('id="importExcelBtn"') < content.find('id="exportExcelBtn"') < content.find('id="quickAddBtn"')
        )
        self.assert_true(
            resource_button and import_excel_button and export_excel_button and resource_import_export_add_order,
            f"[{lang_name}] Header-资料库、Excel 导入、Excel 导出与新增词条按钮依次相邻且带点击兜底",
            "资料库/Excel 导入/Excel 导出/新增按钮缺失，或没有按规定顺序排列",
        )

        secondary_default_columns = (
            f"? ['word', 'partOfSpeech', 'meaning', '{secondary_field}', 'example']"
            if secondary_field else None
        )
        secondary_allowed_columns = (
            f"new Set(['word', 'partOfSpeech', 'meaning', '{secondary_field}', 'example', 'reading', 'pronunciationNote', 'userNote', 'similarWords'])"
            if secondary_field else None
        )
        secondary_flag = {'jp': 'isJapanese', 'en': 'isEnglish', 'work': 'isWork'}.get(lang_code)
        excel_secondary_contract = True
        if secondary_field:
            excel_secondary_contract = all(token in content for token in (
                f'value="{secondary_field}"',
                f'id="{secondary_option_id}"',
                secondary_default_columns,
                secondary_allowed_columns,
                f"title: '{secondary_title}'",
                f"if ({secondary_flag}) definitions.push({{ key: '{secondary_field}', title: '{secondary_title}' }})",
                f"target.{secondary_field} = value.trim()",
            ))

        excel_export_contract = all(token in content for token in (
            'id="excelExportModal"', 'id="excelExportScopeGrid"',
            'value="all"', 'value="learning"', 'value="mastered"', 'value="tags"', 'value="ratings"',
            'id="excelExportTagPanel"', 'id="excelExportTagList"',
            'id="excelExportRatingPanel"', 'id="excelExportRatingList"',
            'id="excelExportColumnsPanel"', 'name="excelExportColumn"',
            'value="word"', 'value="partOfSpeech"', 'value="meaning"', 'value="example"',
            'value="reading"', 'value="pronunciationNote"', 'value="userNote"', 'value="similarWords"',
            'id="confirmExcelExportBtn"', 'exportSelectedWordsToExcel()',
            "new Set(['all', 'learning', 'mastered', 'tags', 'ratings'])",
            "this.excelExportTags.size === 0", "some(tag => selected.has(",
            "this.excelExportRatings.size === 0",
            "this.excelExportRatings.has(this.normalizeExcelExportRating(word?.rating))",
            "this.excelExportSelectedColumns.size === 0", "请至少选择一个导出列",
            "const firstExample = this.getParsedExamples(word)[0]",
            profile['source_label'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            "window.showSaveFilePicker", "await fileHandle.createWritable()",
            "浏览器默认下载位置",
            "title: '相近词汇'", "this.getSimilarWords(word, Number.POSITIVE_INFINITY).map(similarWord =>",
            ".join('：')", "const lastColumnName = columnNames[columnNames.length - 1]",
            "name: 'xl/worksheets/sheet1.xml'", "name: 'xl/styles.xml'",
            '<b/><color rgb="FFFFFFFF"/>', '<fgColor rgb="FFD946EF"/>',
            'wrapText="1"', '.xlsx`',
            "rowIndex === 0 ? '__EVIE_WORD_ID__'", 'hidden="1"',
        )) and excel_secondary_contract and 'excelExportChooseLocation' not in content and 'excel-export-save-location' not in content
        self.assert_true(
            excel_export_contract,
            f"[{lang_name}] Excel 导出-筛选、语言列自选、相近词精简内容、自动保存位置且无可见开关及离线 XLSX 完整",
            "Excel 导出弹窗、筛选协议、语言列选择、相近词内容限制、自动保存位置、第一例句、JP 中韩释义拆列或 Open XML ZIP 缺失",
        )

        excel_import_contract = all(token in content for token in (
            'id="importExcelFileInput"', 'accept=".xlsx,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"',
            "importVocabularyExcelFile(event)", "readVocabularyXlsxEntries(file)",
            "parseVocabularyWorksheetRows(sheetXml, sharedStringsXml = '')", "prepareVocabularyExcelImport(rows)",
            "const stableIdMarker = '__EVIE_WORD_ID__'", "旧版文件没有词条标识时，第一列表头必须保持为“单词”",
            "第一行字段名称被修改、重复或顺序不正确", "this.saveLocalVersionUndoSnapshot('Excel 导入')",
            "this.markPendingCloudChanges(plan.changedIds, plan.changedAt, 'user', plan.changedFieldsById)",
            "await this.confirmLastSaveDataDurableFallback()", "await this.discardCloudSyncUndoSnapshot(snapshotId)",
            "cloud: { rows: [], revision: this.getCloudBaselineRevision(), available: false }",
            "此版本只记录了本浏览器状态，不能恢复云端",
        )) and excel_secondary_contract
        self.assert_true(
            excel_import_contract,
            f"[{lang_name}] Excel 回导-严格表头、稳定 ID、差异覆盖、导入前版本与失败回滚完整",
            "Excel 回导入口、格式校验、稳定词条匹配、导入前快照、双层持久化或仅本地恢复保护缺失",
        )

        resource_modal_contract = all(token in content for token in (
            'id="resourceLibraryModal"', 'id="closeResourceLibraryBtn"',
            'id="resourceUploadZone"', 'id="resourceFileInput"', 'multiple hidden',
            'id="resourceFileStatus"', 'id="resourceFileList"', 'resource-file-empty',
            '文件先安全保存在当前浏览器', '勾选云同步中的“学习资料”', '打开时再下载文件',
        ))
        self.assert_true(
            resource_modal_contract,
            f"[{lang_name}] 资料库-弹窗、多文件上传、空状态与本地保存边界说明完整",
            "资料库弹窗结构、空状态、上传入口或本地保存提示不完整",
        )

        resource_persistence_contract = all(token in content for token in (
            "this.RESOURCE_DB_NAME = 'evie_vocab_resource_library_v1'",
            "this.RESOURCE_STORE_NAME = 'files'", "this.RESOURCE_DELETION_STORE_NAME = 'deletions'",
            'this.RESOURCE_DB_VERSION = 3', 'openResourceDatabase()',
            "db.createObjectStore(this.RESOURCE_STORE_NAME, { keyPath: 'id' })",
            "db.createObjectStore(this.RESOURCE_DELETION_STORE_NAME, { keyPath: 'id' })",
            "store.createIndex('language', 'language', { unique: false })",
            "deletionStore.createIndex('language', 'language', { unique: false })",
            'transaction.oncomplete = () => resolve()',
            'this.resourceFiles = this.sortResourceRecords(normalizedRecords.filter(record => record.language === this.RESOURCE_LANGUAGE))',
            'this.RESOURCE_MAX_FILE_SIZE = 50 * 1024 * 1024',
            "new Set(['pdf', 'doc', 'docx', 'xls', 'xlsx', 'csv', 'txt', 'png', 'jpg', 'jpeg', 'webp'])",
        ))
        self.assert_true(
            resource_persistence_contract,
            f"[{lang_name}] 资料库-独立 IndexedDB 持久化、白名单与 50MB 上限",
            "资料附件没有使用独立 IndexedDB、缺少事务成功门禁、文件白名单或大小上限",
        )

        resource_language_isolation_contract = all(token in content for token in (
            f"this.RESOURCE_LANGUAGE = '{lang_code}'",
            "this.RESOURCE_LEGACY_LANGUAGE = 'jp'",
            'language: this.RESOURCE_LANGUAGE,',
            'language=eq.${encodeURIComponent(this.RESOURCE_LANGUAGE)}',
            'on_conflict=user_id,language,resource_id',
            '${userId}/${this.RESOURCE_LANGUAGE}/${record.id}/${record.id}.${extension}',
            '资料云同步尚未完成语言隔离升级，请先执行最新版 supabase_vocab_sync.sql',
        ))
        self.assert_true(
            resource_language_isolation_contract,
            f"[{lang_name}] 资料库-本地、云端元数据与 Storage 路径按当前语言隔离",
            "资料记录缺少语言字段、当前语言过滤、复合冲突键、分语言路径或旧云表安全失败提示",
        )

        resource_actions_contract = all(token in content for token in (
            'async openResourceFile(resourceId)', 'async downloadResourceFile(resourceId)',
            'async deleteResourceFile(resourceId)', 'window.confirm(`确定删除',
            'URL.createObjectURL(record.blob)', 'URL.revokeObjectURL(url)',
            "anchor.target = '_blank'", 'anchor.download = readyRecord.name',
            "exportedResourceList.innerHTML = '<div class=\"resource-file-empty\"",
        ))
        self.assert_true(
            resource_actions_contract,
            f"[{lang_name}] 资料库-打开、下载、确认删除、临时 URL 回收与 HTML 导出脱敏",
            "资料文件操作不完整，或导出 HTML 可能固化当前本地文件名",
        )

        resource_rename_contract = all(token in content for token in (
            'id="resourceRenameModal"', 'id="resourceRenameInput"',
            'id="resourceRenameExtension"', 'id="confirmResourceRenameBtn"',
            "renameButton.className = 'resource-file-action rename'",
            'actions.append(dragHandle, renameButton, downloadButton, deleteButton)',
            'openResourceRenameModal(resourceId, trigger = null)', 'async renameResourceFile()',
            'metadataDirty: true', 'if (record.metadataDirty &&', 'metadataDirty: false',
            '当前资料库中已存在同名文件', '文件名不能包含',
        ))
        needs_upload_match = re.search(r"const needsUpload = record\?\.blob instanceof Blob && \((.*?)\);", content, re.DOTALL)
        resource_rename_contract = resource_rename_contract and bool(needs_upload_match) and 'updatedAt' not in needs_upload_match.group(1)
        self.assert_true(
            resource_rename_contract,
            f"[{lang_name}] 资料库重命名-下载左侧入口、页内校验、扩展名保护与元数据独立待同步",
            "资料卡片缺少重命名入口/弹窗/校验，或改名仍会触发 Blob 重复上传",
        )

        resource_image_preview_contract = all(token in content for token in (
            'id="resourceImagePreviewModal"', 'id="resourceImagePreview"',
            'id="closeResourceImagePreviewBtn"', 'resource-image-preview-stage',
            'isResourceImage(record)', 'openResourceImagePreview(record)',
            'closeResourceImagePreview()', 'releaseResourceImagePreviewUrl()',
            "const previewWindow = imageFile || record.blob instanceof Blob ? null : window.open('', '_blank')",
            "this.setResourceFileStatus('已在当前页面打开图片预览')",
            "URL.revokeObjectURL(this._resourceImagePreviewObjectUrl)",
            "exportedResourcePreview.removeAttribute('src')",
        ))
        self.assert_true(
            resource_image_preview_contract,
            f"[{lang_name}] 资料库-图片使用当前页面预览层且关闭释放临时 URL",
            "图片仍可能打开新页面，或页内预览关闭/导出脱敏/Blob URL 释放不完整",
        )

        resource_cloud_contract = all(token in content for token in (
            "this.RESOURCE_STORAGE_BUCKET = 'vocab-resources'",
            'async fetchResourceCloudRows(accessToken)',
            'on_conflict=user_id,language,resource_id',
            'async syncResourceLibraryWithSupabase(session, userId)',
            'async ensureResourceBlob(record)',
            '/storage/v1/object/authenticated/',
            "cloudState: 'pending'", "cloudState: 'synced'",
        ))
        self.assert_true(
            resource_cloud_contract,
            f"[{lang_name}] 资料云同步-私有目录合并、待处理队列与按需下载缓存",
            "资料没有独立元数据同步、待处理状态或云端按需下载缓存",
        )

        resource_upload_resilience = all(token in content for token in (
            'new XMLHttpRequest()', 'request.upload.onprogress', "request.setRequestHeader('x-upsert', 'true')",
            'const retryDelays = [0, 1500, 4000]', '第 ${attempt + 1}/3 次',
            "window.crypto.subtle.digest('SHA-256'", '下载文件完整性校验失败',
        ))
        self.assert_true(
            resource_upload_resilience,
            f"[{lang_name}] 资料云同步-上传进度、自动重试与 SHA-256 完整性校验",
            "大文件上传缺少进度/重试，或下载后没有完整性校验",
        )

        resource_tombstone_contract = all(token in content for token in (
            'applyResourceTombstone(tombstone)', 'saveResourceDeletion(tombstone)',
            'deletedAt: Date.now()', 'await this.upsertResourceMetadataRows',
            'await this.deleteResourceStorageObject', '下次同步时也会从账号云端删除',
        ))
        self.assert_true(
            resource_tombstone_contract,
            f"[{lang_name}] 资料云同步-删除墓碑先于对象删除并防止跨设备复活",
            "资料删除没有持久墓碑，或未按先元数据后 Storage 对象的顺序传播",
        )

        resource_manual_order_contract = all(token in content for token in (
            '.resource-file-drag-handle {', 'touch-action: none;',
            "dragHandle.addEventListener('pointerdown'", "dragHandle.addEventListener('keydown'",
            'async persistResourceFileOrder(orderedIds, focusResourceId = \'\')',
            'startResourceFileSort(event, resourceId)', 'moveResourceFileSort(event)',
            'finishResourceFileSort(event, cancelled = false)', 'cancelResourceFileSort(restoreView = false)',
            'await this.putResourceRecords(reordered);', 'sortOrder: index,', 'orderUpdatedAt,', 'orderDirty: true',
            'sort_order', 'order_updated_at', 'isResourceOrderSchemaError(data, status = 0)',
            'async upsertResourceOrderRows(accessToken, userId, records)', 'missing=default',
            'this._resourceOrderCloudSupported = false;', 'return fetchPages(false);', 'await writeRows(false);',
            'orderSynced === false ? Boolean(pendingRecord.orderDirty) : false',
        ))
        self.assert_true(
            resource_manual_order_contract,
            f"[{lang_name}] 资料库排序-鼠标触屏拖动、键盘兜底、IndexedDB 与云端元数据持久化",
            "资料卡片缺少拖动手柄、Pointer/键盘交互、原子顺序保存、独立云端排序版本或旧表降级保护",
        )

        # ---------------------------------------------------------------------
        # 测试点 2: 卡片宽度与响应式布局测试 (Card Width & Layout)
        # ---------------------------------------------------------------------
        box_sizing_global = '* {\n  box-sizing: border-box;' in content or 'box-sizing: border-box;' in content
        self.assert_true(box_sizing_global, f"[{lang_name}] 全局与卡片 box-sizing 边框盒设置", "缺少 box-sizing: border-box")

        app_container_width = '#app {' in content and 'max-width: 600px;' in content
        self.assert_true(app_container_width, f"[{lang_name}] 主容器 #app 宽度限制防护", "#app 容器缺少 max-width 限制，可能在超宽屏溢出")

        word_card_width = '.word-card {' in content and 'width: 100%;' in content and 'max-width: 100%;' in content
        self.assert_true(word_card_width, f"[{lang_name}] 单词卡片 .word-card 宽度自适应", ".word-card 缺少 width:100% 或 max-width:100%，引发卡片宽窄不一或溢出")

        # ---------------------------------------------------------------------
        # 测试点 3: 底部 Tab 导航点击交互与兜底测试 (Bottom Nav Buttons)
        # ---------------------------------------------------------------------
        nav_tab_list = bool(re.search(r'onclick="[^"]*switchTab\(\'tab-list\'\)', content))
        self.assert_true(nav_tab_list, f"[{lang_name}] 底部导航-单词列表 Tab 兜底点击", "底部导航 list 按钮缺少行内 switchTab('tab-list') 兜底")

        nav_tab_review = bool(re.search(r'onclick="[^"]*switchTab\(\'tab-review\'\)', content))
        self.assert_true(nav_tab_review, f"[{lang_name}] 底部导航-卡片复习 Tab 兜底点击", "底部导航 review 按钮缺少行内 switchTab('tab-review') 兜底")

        nav_tab_settings = bool(re.search(r'onclick="[^"]*switchTab\(\'tab-settings\'\)', content))
        self.assert_true(nav_tab_settings, f"[{lang_name}] 底部导航-设置 Tab 兜底点击", "底部导航 settings 按钮缺少行内 switchTab('tab-settings') 兜底")

        # ---------------------------------------------------------------------
        # 测试点 4: 复习卡片纵向空间完全填满与撑满测试 (Flashcard Vertical Stretch)
        # ---------------------------------------------------------------------
        tab_review_active_flex = '#tab-review.active {' in content and 'display: flex;' in content
        self.assert_true(tab_review_active_flex, f"[{lang_name}] 复习界面-Tab视图激活态 Flex 链条撑满", "#tab-review.active 缺少 display: flex 导致纵向高度断裂无法填满空隙")

        card_face_bottom_stretch = '.card-face {' in content and 'bottom: 0;' in content and 'top: 0;' in content
        self.assert_true(card_face_bottom_stretch, f"[{lang_name}] 复习界面-卡片边框四周绝对拉满", ".card-face 缺少 top:0; bottom:0; 导致卡片无法填满至底部按钮上方")

        scene_full_stretch = '.scene {' in content and 'perspective: 1000px;' in content and 'flex: 1;' in content and 'height: 100%;' in content
        self.assert_true(scene_full_stretch, f"[{lang_name}] 复习界面-中间卡片容器纵向 Flex: 1 撑满紧贴操作按钮上方", ".scene 缺少 flex: 1 或 height: 100% 纵向拉长设置，导致卡片与下方操作按钮间空隙过大")

        review_actions_clearance = '.flashcard-container {' in content and 'padding-bottom: 8px;' in content and 'margin-top: auto;' in content
        self.assert_true(review_actions_clearance, f"[{lang_name}] 复习界面-易忘/记住了按钮与底部 Tab 仅保留 8px 紧凑安全间距", ".flashcard-container 未使用 8px 紧凑底距，可能产生大块空白或遮挡底部 Tab")

        # ---------------------------------------------------------------------
        # 测试点 5: 相近表达 Panel 100% 宽度与等宽对齐测试 (Similar Words Panel Width)
        # ---------------------------------------------------------------------
        similar_panel_width = ('id="cardBackSimilarBlock"' in content and 'width:100%' in content) or 'align-items: stretch;' in content
        self.assert_true(similar_panel_width, f"[{lang_name}] 复习界面-相近表达 Panel 100% 宽度与例句框等宽对齐", "#cardBackSimilarBlock 缺少 100% 宽度拉宽对齐设置")

        # ---------------------------------------------------------------------
        # 测试点 6: 分页组件与跳页选择器测试 (Pagination & Auto-Scroll)
        # ---------------------------------------------------------------------
        page_jump_select = 'id="pageJumpSelect"' in content
        self.assert_true(page_jump_select, f"[{lang_name}] 分页-页码快速跳转 Selector", "缺少 pageJumpSelect 下拉跳转组件")

        page_size_select = 'id="pageSizeSelect"' in content
        self.assert_true(page_size_select, f"[{lang_name}] 分页-每页条数 Selector", "缺少 pageSizeSelect 下拉选择框")

        default_page_size_fifty = all(token in content for token in (
            '<option value="10">10 条</option>',
            '<option value="20">20 条</option>',
            '<option value="50" selected>50 条</option>',
            'this.pageSize = 50;',
            'this.pageSize = parseInt(e.target.value) || 50;',
            'this.pageSize = parseInt(val) || 50;',
        )) and '<option value="20" selected>20 条</option>' not in content
        self.assert_true(
            default_page_size_fifty,
            f"[{lang_name}] 分页-每页条数默认 50 且静态/运行时/回退值一致",
            "每页选择器未默认选中 50，或运行时 pageSize 仍默认/回退为 20",
        )

        scroll_to_first_match = re.search(
            r'scrollToFirstCard\(\)\s*\{(?P<body>.*?)\n\s*\}\n\s*\n\s*scrollToListTop\(\)',
            content,
            re.S,
        )
        scroll_to_first_body = scroll_to_first_match.group('body') if scroll_to_first_match else ''
        scroll_to_first = all(token in scroll_to_first_body for token in (
            "document.getElementById('wordList')",
            'listContainer.scrollTop = 0',
            'requestAnimationFrame',
        )) and 'window.scrollTo' not in scroll_to_first_body
        self.assert_true(scroll_to_first, f"[{lang_name}] 分页-翻页后 #wordList 滑动条自动归零", "scrollToFirstCard 未直接重置 #wordList.scrollTop，或仍在错误滚动整个 window")

        # ---------------------------------------------------------------------
        # 测试点 7: 主筛选与子筛选统计同步测试 (Filter Stats & Labels)
        # ---------------------------------------------------------------------
        label_sub_all = 'labelSubAll' in content or '全部学习中' in content or '全部已掌握' in content
        self.assert_true(label_sub_all, f"[{lang_name}] 筛选-子筛选与主筛选动态标签同步", "updateStats 中缺少根据 currentFilter 调整子筛选文案的逻辑")

        # ---------------------------------------------------------------------
        # 测试点 8: DOM 空安全与鲁棒性保底防护 (DOM Null Safety)
        # ---------------------------------------------------------------------
        raw_add_listener = re.findall(r'document\.getElementById\([\'"][^\'"]+[\'"]\)\.addEventListener', content)
        self.assert_true(len(raw_add_listener) == 0, f"[{lang_name}] DOM空安全-全量可选链保护", f"存在 {len(raw_add_listener)} 处未加可选链 ?. 的 DOM 监听提取，可能引发空指针卡死")

        load_fallback = 'loadSampleData' in content
        self.assert_true(load_fallback, f"[{lang_name}] 数据加载-空数据自动回退保底", "loadData 缺少空数组自动唤起 loadSampleData 保底")

        flashcard_null_safe = 'if (flashcard)' in content or 'flashcard?.' in content
        self.assert_true(flashcard_null_safe, f"[{lang_name}] 卡片复习-flashcard 节点空安全防护", "assessReview 中 flashcard 节点解引用缺少空保护")

        has_card_flip_fn = 'toggleCardFlip()' in content and 'classList.toggle' in content and 'is-flipped' in content
        self.assert_true(has_card_flip_fn, f"[{lang_name}] 卡片复习-toggleCardFlip 反转函数与 CSS is-flipped 切换", "缺少 toggleCardFlip 或 classList.toggle('is-flipped') 翻转逻辑")

        no_duplicate_flip_listener = 'flashcardScene' in content and not ("getElementById('flashcardScene')?.addEventListener" in content or 'getElementById("flashcardScene")?.addEventListener' in content)
        self.assert_true(no_duplicate_flip_listener, f"[{lang_name}] 卡片复习-防重复触发卡片反转取消 (避免点击失效)", "bindEvents 中存在重复 addEventListener('click') 到 #flashcardScene，会导致点击卡片连刷二次反转抵消失效")

        no_assess_toast = 'assessReview(' in content and '📌 已自动打上' not in content and '🔀 已自动打上' not in content
        self.assert_true(no_assess_toast, f"[{lang_name}] 卡片复习-打标签评级取消 Toast 顶部提示弹窗", "assessReview 函数中仍然保留了 Toast 弹窗提示，打标签时会干扰界面")

        # ---------------------------------------------------------------------
        # 测试点 9: 搜索框实时过滤与全字段深层匹配测试 (Search & Filter Execution)
        # ---------------------------------------------------------------------
        window_app_mounted = 'window.app = this' in content
        self.assert_true(window_app_mounted, f"[{lang_name}] 搜索-window.app 全局挂载保障", "constructor 中缺少 window.app = this，导致行内 oninput 触发失效")

        on_search_input_defined = 'onSearchInput(' in content and 'this.searchQuery = ' in content
        self.assert_true(on_search_input_defined, f"[{lang_name}] 搜索-onSearchInput 响应函数与状态更新", "缺少 onSearchInput 方法或未更新 searchQuery")

        search_defaults_to_all_and_restores = all(token in content for token in (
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
            "this.searchPageBeforeSearch = 1;",
            "this.onSearchInput('');",
        ))
        self.assert_true(
            search_defaults_to_all_and_restores,
            f"[{lang_name}] 搜索-首次输入切换全部且清空恢复来源状态与原页码",
            "搜索没有保存来源状态/页码、首次切换全部、清空恢复，或手动 Label 优先逻辑不完整",
        )

        expected_main_search_fields = ['word', 'reading', 'meaning'] + ([secondary_field] if secondary_field else [])
        main_search_scope_and_case = all(
            f"this.normalizeMainSearchText(word.{field}).includes(q)" in content for field in expected_main_search_fields
        ) and all(token in content for token in (
            "this.getParsedExamples(word).findIndex",
            "this.normalizeMainSearchText(pair?.example).includes(q)",
            "this.normalizeMainSearchText(pair?.trans).includes(q)",
        )) and all(f"word.{field}" not in content[content.index('getMainSearchMatch(word'):content.index('sortWordsBySearchPriority(items)')] for field in (
            'tags', 'userNote', 'pronunciationNote', 'partOfSpeech'
        ))
        self.assert_true(
            main_search_scope_and_case,
            f"[{lang_name}] 搜索-profile 字段与全部例句忽略大小写且隔离辅助字段",
            "主搜索遗漏 profile 第二释义/例句，或错误纳入 Tag、说明、发音备注、词性",
        )

        ranked_highlighted_main_search = all(token in content for token in (
            "return { rank: 0, field: 'word', exampleIndex: -1 };",
            "return { rank: 1, field: 'reading', exampleIndex: -1 };",
            "return { rank: 2, field: 'meaning', exampleIndex: -1 };",
            "return exampleIndex >= 0 ? { rank: 3, field: 'example', exampleIndex } : null;",
            "|| left.index - right.index",
            "filtered = this.sortWordsBySearchPriority(filtered);",
            "searchMatch?.rank === 3",
            "parsedExamples[searchMatch.exampleIndex]",
            '<mark class="search-match-highlight">',
            "this.escapeHtml(text.slice(matchIndex, matchIndex + query.length))",
        ))
        self.assert_true(
            ranked_highlighted_main_search,
            f"[{lang_name}] 搜索-词条读音释义例句优先级、命中例句预览与安全高亮",
            "主搜索缺少稳定优先级、后续命中例句预览或转义后的 mark 高亮",
        )

        composition_end_binding = 'compositionend' in content
        self.assert_true(composition_end_binding, f"[{lang_name}] 搜索-中文/日文输入法组字结束事件绑定", "searchInput 缺少 compositionend 事件绑定，可能导致拼音输入法过程中过滤滞后")

        # ---------------------------------------------------------------------
        # 测试点 10: 每页条数与页码跳转下拉框行内 onchange 双保险测试
        # ---------------------------------------------------------------------
        page_size_inline_change = bool(re.search(r'id="pageSizeSelect"[^>]*onchange="[^"]*window\.app\.onPageSizeChange', content))
        self.assert_true(page_size_inline_change, f"[{lang_name}] 分页-每页条数 Selector 行内 window.app 严谨挂载", "pageSizeSelect 的 onchange 缺少 window.app.onPageSizeChange 前缀，可能在部分设备抛出 ReferenceError")

        on_page_size_change_method = 'onPageSizeChange(' in content and 'this.pageSize = ' in content and 'this.renderWordList()' in content
        self.assert_true(on_page_size_change_method, f"[{lang_name}] 分页-onPageSizeChange 实时改变下方数据与 DOM 同步", "onPageSizeChange 方法中缺少 this.renderWordList() 实时渲染触发或未重置 currentPage")

        page_jump_inline_change = bool(re.search(r'id="pageJumpSelect"[^>]*onchange="[^"]*window\.app\.onPageJumpChange', content))
        self.assert_true(page_jump_inline_change, f"[{lang_name}] 分页-跳页 Select 行内 window.app 严谨挂载", "pageJumpSelect 缺少 window.app.onPageJumpChange 前缀")

        on_page_jump_change_method = 'onPageJumpChange(' in content and 'this.currentPage = ' in content and 'this.renderWordList()' in content
        self.assert_true(on_page_jump_change_method, f"[{lang_name}] 分页-onPageJumpChange 显式方法与跳页滚动", "类中缺少 onPageJumpChange 方法或未触发 renderWordList")

        # ---------------------------------------------------------------------
        # 测试点 10.5: 主列表排序=五星→无星/无星→五星 + 创建时间近→远/远→近，默认近→远
        #              (回归: 星级升降排序曾被误删, 用户要求维持原星级排序;
        #               用户随后要求删除"默认排序"项, 只保留升降/创建时间四项)
        # ---------------------------------------------------------------------
        default_sort_option_absent = 'value="default">默认排序<' not in content
        self.assert_true(default_sort_option_absent, f"[{lang_name}] 排序-默认排序选项已删除(用户需求)", "主列表下拉框仍残留 默认排序 选项, 用户明确要求删除")

        star_sort_options_present = ('value="desc">五星 → 无星<' in content
            and 'value="asc">无星 → 五星<' in content)
        self.assert_true(star_sort_options_present, f"[{lang_name}] 排序-星级升降两选项完整保留", "主列表下拉框星级排序两选项缺失或五星→无星仍被误标为默认项")

        created_sort_default_selected = 'value="createdDesc" selected>近 → 远<' in content
        self.assert_true(created_sort_default_selected, f"[{lang_name}] 排序-默认选中近→远(创建时间降序)", "selected 未默认设置在 value=\"createdDesc\" 近→远选项上")

        created_sort_options = 'value="createdDesc" selected>近 → 远<' in content and 'value="createdAsc">远 → 近<' in content
        self.assert_true(created_sort_options, f"[{lang_name}] 排序-创建时间近→远/远→近两选项保留且近→远为默认", "ratingSortSelect 创建时间选项缺失或近→远未被设为默认")

        created_sort_prefix_removed = '创建时间:' not in content
        self.assert_true(created_sort_prefix_removed, f"[{lang_name}] 排序-下拉框移除前缀防文案截断", "主列表排序下拉框仍残留“创建时间:”前缀，112px 限宽下文案会被截断")

        rating_sort_init_created_desc = "this.ratingSort = 'createdDesc'" in content
        self.assert_true(rating_sort_init_created_desc, f"[{lang_name}] 排序-ratingSort 默认初始化为 createdDesc(近→远)", "构造函数中 ratingSort 未默认设置为 createdDesc")

        star_sort_method = 'sortWordsByRating(items, direction)' in content
        self.assert_true(star_sort_method, f"[{lang_name}] 排序-sortWordsByRating 星级排序方法存在", "类中缺少 sortWordsByRating 星级排序方法")

        created_sort_method = 'sortWordsByCreatedAt(items, direction)' in content
        self.assert_true(created_sort_method, f"[{lang_name}] 排序-sortWordsByCreatedAt 方法存在", "类中缺少 sortWordsByCreatedAt 排序方法")

        rating_sort_guard = ("allowedSorts = ['asc', 'desc', 'createdAsc', 'createdDesc']" in content
            and "allowedSorts.includes(value) ? value : 'createdDesc'" in content)
        self.assert_true(rating_sort_guard, f"[{lang_name}] 排序-onRatingSortChange 四值合法护栏(默认回落 createdDesc)", "onRatingSortChange 缺少四值 allowedSorts 护栏或默认回落 createdDesc 逻辑")

        created_sort_branch = "this.ratingSort === 'createdAsc' || this.ratingSort === 'createdDesc'" in content
        self.assert_true(created_sort_branch, f"[{lang_name}] 排序-renderWordList 创建时间分支联动", "renderWordList 缺少 createdAsc/createdDesc 排序分支")

        star_sort_branch = 'sortWordsByRating(filtered, this.ratingSort)' in content
        self.assert_true(star_sort_branch, f"[{lang_name}] 排序-renderWordList 星级排序分支联动", "renderWordList 缺少 sortWordsByRating 星级排序分发")

        status_rating_commit_chain = all(token in content for token in (
            'word.updatedAt = Math.max(Date.now(), Number(word.updatedAt || 0) + 1);',
            'if (this.markPendingCloudChanges) this.markPendingCloudChanges([String(word.id)], word.updatedAt);',
            'const word = this.words.find(w => String(w.id) === String(id));',
            'if (options.rerender !== false) this.renderWordList();',
            'this.syncRatingWidgets(wordId);',
            'this.syncMasteredWidgets(id);',
            'this.updateStats();',
        )) and content.count('word.updatedAt = Math.max(Date.now(), Number(word.updatedAt || 0) + 1);') >= 2 and content.count('this.markPendingCloudChanges([String(word.id)], word.updatedAt)') >= 2
        self.assert_true(status_rating_commit_chain, f"[{lang_name}] 状态与星级-显式更新时间、持久化后重绘并刷新统计", "学习状态或星级仍依赖隐式指纹更新，可能出现提示成功但数据/统计/卡片未更新")

        rating_tag_preservation = all(token in content for token in (
            'const preservedTags = Array.isArray(options.preservedTags)',
            'const preservedTags = Array.isArray(word.tags) ? [...word.tags] : [];',
            'word.tags = [...preservedTags];',
            'this.setWordRating(wordId, previewRating, { preservedTags });',
            'refreshRatingTagViews(wordId)',
            'renderDetailTags(word)',
            "cardBackTags.innerHTML = this.renderWordTagsHtml(word)",
        ))
        self.assert_true(rating_tag_preservation, f"[{lang_name}] 星级调整-锁定原 Tag 快照并刷新详情/复习标签视图", "星级拖动期间未保护 tags，或保存后未主动恢复详情与复习 Tag DOM")

        # ---------------------------------------------------------------------
        # 测试点 11: bindEvents 事件绑定初始化与语法声明校验 (Event Binding Initialization)
        # ---------------------------------------------------------------------
        bind_events_called = 'this.bindEvents()' in content
        self.assert_true(bind_events_called, f"[{lang_name}] 事件绑定-init 中显式调用 this.bindEvents()", "init() 中未调用 this.bindEvents()，导致按钮点击无响应")

        load_theme_called = 'this.loadTheme()' in content
        self.assert_true(load_theme_called, f"[{lang_name}] 主题加载-init 中显式调用 this.loadTheme()", "init() 中未调用 this.loadTheme()，导致主题配置未生效")

        bind_events_match = re.search(r'bindEvents\(\)\s*\{([^}]+(?:\{[^}]*\}[^}]*)*)\}', content)
        bind_events_body = bind_events_match.group(1) if bind_events_match else ''
        dup_const_search_input = bind_events_body.count("const searchInput") > 1
        self.assert_true(not dup_const_search_input, f"[{lang_name}] 事件绑定-bindEvents 无重复 const 变量声明", "bindEvents 中存在重复声明 const searchInput，导致 JS 运行期抛出 SyntaxError")

        # ---------------------------------------------------------------------
        # 测试点 12: 底部 Tab 导航栏 600px 宽度限制与居中对齐测试 (Bottom Nav Width Limit)
        # ---------------------------------------------------------------------
        bottom_nav_match = re.search(r'\.bottom-nav\s*\{([^}]+)\}', content)
        bottom_nav_css = bottom_nav_match.group(1) if bottom_nav_match else ''
        nav_max_width = 'max-width: 600px;' in bottom_nav_css
        self.assert_true(nav_max_width, f"[{lang_name}] 布局-底部 Tab 导航栏 max-width: 600px 限制", ".bottom-nav 缺少 max-width: 600px 限制，导致超宽屏下跨全屏扩散")

        nav_margin_auto = 'margin: 0 auto;' in bottom_nav_css
        self.assert_true(nav_margin_auto, f"[{lang_name}] 布局-底部 Tab 导航栏 margin: 0 auto 居中对齐", ".bottom-nav 缺少 margin: 0 auto 居中对齐设置")

        # ---------------------------------------------------------------------
        # 测试点 13: 主题切换按钮 🌙/☀️ 单次点击响应与防双重触发屏障 (Theme Toggle Integrity)
        # ---------------------------------------------------------------------
        theme_toggle_btn_exists = 'id="themeToggleBtn"' in content
        self.assert_true(theme_toggle_btn_exists, f"[{lang_name}] 主题-切换按钮节点 #themeToggleBtn 存在", "DOM 中缺少 id='themeToggleBtn' 主题按钮")

        theme_toggle_guard = '_lastThemeToggle' in content
        self.assert_true(theme_toggle_guard, f"[{lang_name}] 主题-toggleTheme 防连击/防叠加双重触发锁", "toggleTheme 中缺少 _lastThemeToggle 防重流控锁，引发点击抵消失效")

        light_theme_css = 'body.light-theme' in content
        self.assert_true(light_theme_css, f"[{lang_name}] 主题-CSS body.light-theme 主题变量配置", "缺少 body.light-theme 样式规则，导致主题切换效果不生效")

        # ---------------------------------------------------------------------
        # 测试点 14: 标签筛选下拉菜单与多选交互测试 (Tag Filter Dropdown Suite)
        # ---------------------------------------------------------------------
        tag_dropdown_container = 'id="tagDropdownContainer"' in content
        self.assert_true(tag_dropdown_container, f"[{lang_name}] 标签筛选-下拉菜单容器 #tagDropdownContainer 存在", "DOM 中缺少 id='tagDropdownContainer' 容器")

        tag_dropdown_btn = 'id="tagDropdownBtn"' in content and 'toggleTagDropdown' in content
        self.assert_true(tag_dropdown_btn, f"[{lang_name}] 标签筛选-触发按钮 #tagDropdownBtn 绑定 toggleTagDropdown", "DOM 中缺少 id='tagDropdownBtn' 或未绑定 toggleTagDropdown")

        compact_icon_tag_filter = (
            '🏷️ 标签 <span id="tagDropdownBadge"' not in content
            and '🏷️ <span id="tagDropdownBadge"' in content
            and 'aria-label="按标签过滤"' in content
            and bool(re.search(r'\.tag-dropdown-btn\s*\{[^}]*padding-left:\s*8px;[^}]*padding-right:\s*8px;[^}]*gap:\s*2px;', content, re.DOTALL))
        )
        self.assert_true(compact_icon_tag_filter, f"[{lang_name}] 标签筛选-按钮仅保留图案与箭头并缩小宽度", "标签筛选按钮仍显示“标签”文字，或没有使用紧凑内边距")

        tag_dropdown_menu = 'id="tagDropdownMenu"' in content and 'id="tagDropdownList"' in content
        self.assert_true(tag_dropdown_menu, f"[{lang_name}] 标签筛选-下拉菜单面板 #tagDropdownMenu 存在", "DOM 中缺少 id='tagDropdownMenu' 面板")

        tag_reset_control = all(token in content for token in (
            'id="tagDropdownResetBtn" class="tag-dropdown-reset-btn"',
            'onclick="if(window.app) window.app.clearAllTagFilters()"',
            '↺ 重置（显示全部）',
            '.tag-dropdown-reset-btn {',
            'border-top: 1px solid var(--border-color',
            'Math.max(48, maxHeight - 52)',
        )) and content.index('id="tagDropdownList"') < content.index('id="tagDropdownResetBtn"')
        self.assert_true(
            tag_reset_control,
            f"[{lang_name}] 标签筛选-下拉底部固定提供一键重置并显示全部",
            "Tag 重置按钮缺失、未放在滚动列表底部，或未绑定清空方法",
        )

        tag_quick_reset_control = all(token in content for token in (
            'id="tagQuickResetBtn" class="tag-quick-reset-btn"',
            'onclick="event.stopPropagation(); if(window.app) window.app.clearAllTagFilters()"',
            'aria-label="重置 Tag 筛选并显示全部"',
            '.tag-quick-reset-btn {',
            'width: 28px;',
            'height: 28px;',
            "const tagQuickResetButton = document.getElementById('tagQuickResetBtn');",
            "tagQuickResetButton.style.display = count > 0 ? 'inline-flex' : 'none';",
        )) and content.index('id="tagDropdownBtn"') < content.index('id="tagQuickResetBtn"') < content.index('id="tagDropdownMenu"')
        self.assert_true(
            tag_quick_reset_control,
            f"[{lang_name}] 标签筛选-收起且有已选项时在图标右侧显示快捷重置",
            "Tag 快捷重置按钮缺失、位置错误，或未按已选数量显隐",
        )

        legacy_tag_summary_hidden = all(token in content for token in (
            'id="activeTagsBar" class="active-tags-bar" style="display:none;" aria-hidden="true"',
            "bar.innerHTML = '';",
            "bar.style.display = 'none';",
            "bar.setAttribute('aria-hidden', 'true');",
        )) and '<span class="active-tag-chip">' not in content and '<button class="clear-all-tags-chip-btn"' not in content
        self.assert_true(
            legacy_tag_summary_hidden,
            f"[{lang_name}] 标签筛选-不再在搜索框下方单独显示已选 Tag 摘要",
            "旧 activeTagsBar 仍可能渲染已选 Tag 或清空按钮",
        )

        mobile_tag_dropdown_unclipped = all(token in content for token in (
            "positionTagDropdownMenu(menu)", "document.body.appendChild(menu)",
            "button.getBoundingClientRect()", "menu.style.position = 'fixed'",
            "menu.style.zIndex = '10000'", "viewportWidth - menuWidth - 8",
            "list.style.maxHeight",
        ))
        self.assert_true(mobile_tag_dropdown_unclipped, f"[{lang_name}] 标签筛选-手机端下拉菜单脱离滚动层且完整显示", "标签下拉框仍嵌在词库滚动层中，可能被卡片遮挡或超出屏幕")

        tag_methods_exist = 'toggleTagDropdown(' in content and 'toggleTagFilter(' in content and 'clearAllTagFilters(' in content and 'updateTagBadge(' in content and 'renderTagDropdownItems(' in content
        self.assert_true(tag_methods_exist, f"[{lang_name}] 标签筛选-多选切换与清空方法集健全", "类中缺少 toggleTagFilter/clearAllTagFilters/updateTagBadge/renderTagDropdownItems 方法")

        all_used_tags_filter = all(token in content for token in (
            'getAllAvailableTags() {',
            'const datasetTags = new Set();',
            "const clean = String(t).replace(/^#/, '').trim();",
            'if (clean) datasetTags.add(clean);',
            'return Array.from(datasetTags).sort(',
        )) and 'const posTags = new Set(' not in content
        self.assert_true(all_used_tags_filter, f"[{lang_name}] 标签筛选-下拉菜单仅汇总当前词库的自定义 Tag", "getAllAvailableTags 没有对独立 tags 字段做完整清洗、去重与排序")

        part_of_speech_filter_dom = all(token in content for token in (
            'id="partOfSpeechDropdownContainer"',
            'id="partOfSpeechDropdownBtn"',
            'id="partOfSpeechQuickResetBtn"',
            'id="partOfSpeechDropdownMenu"',
            'id="partOfSpeechDropdownList"',
            'id="partOfSpeechDropdownResetBtn"',
        )) and content.index('id="partOfSpeechDropdownContainer"') < content.index('id="tagDropdownContainer"')
        self.assert_true(part_of_speech_filter_dom, f"[{lang_name}] 词性筛选-独立按钮位于标签筛选左侧", "词性筛选 DOM 不完整，或没有放在标签筛选按钮左侧")

        part_of_speech_reset_control = all(token in content for token in (
            'id="partOfSpeechDropdownResetBtn" class="part-of-speech-dropdown-reset-btn"',
            'onclick="if(window.app) window.app.clearAllPartOfSpeechFilters()"',
            '↺ 重置（显示全部）',
            '.part-of-speech-dropdown-reset-btn,',
            'border-top: 1px solid var(--border-color',
            'flex-shrink: 0;',
            'Math.max(48, maxHeight - 52)',
        )) and content.index('id="partOfSpeechDropdownList"') < content.index('id="partOfSpeechDropdownResetBtn"')
        self.assert_true(
            part_of_speech_reset_control,
            f"[{lang_name}] 词性筛选-下拉底部固定提供一键重置并显示全部",
            "词性筛选重置按钮缺失、未放在滚动列表底部，或未绑定清空方法",
        )

        part_of_speech_quick_reset_control = all(token in content for token in (
            'id="partOfSpeechQuickResetBtn" class="part-of-speech-quick-reset-btn"',
            'onclick="event.stopPropagation(); if(window.app) window.app.clearAllPartOfSpeechFilters()"',
            'aria-label="重置词性筛选并显示全部"',
            '.part-of-speech-quick-reset-btn,',
            'width: 28px;',
            'height: 28px;',
            "const quickResetButton = document.getElementById('partOfSpeechQuickResetBtn');",
            "quickResetButton.style.display = count > 0 ? 'inline-flex' : 'none';",
        )) and content.index('id="partOfSpeechDropdownBtn"') < content.index('id="partOfSpeechQuickResetBtn"') < content.index('id="partOfSpeechDropdownMenu"')
        self.assert_true(
            part_of_speech_quick_reset_control,
            f"[{lang_name}] 词性筛选-收起且有已选项时在箭头右侧显示快捷重置",
            "词性筛选快捷重置按钮缺失、位置错误，或未按已选数量显隐",
        )

        part_of_speech_filter_methods = all(token in content for token in (
            'this.selectedPartOfSpeech = new Set();',
            'getAllAvailablePartOfSpeech() {',
            "renderPartOfSpeechOptions(query = '') {",
            "const optionsList = document.getElementById('partOfSpeechOptions');",
            'openPartOfSpeechOptions(showAll = true) {',
            'filterPartOfSpeechOptions(query) {',
            'closePartOfSpeechOptions() {',
            'togglePartOfSpeechOptions(event) {',
            'selectPartOfSpeechOption(value) {',
            'optionsList.replaceChildren(fragment);',
            'this.renderPartOfSpeechOptions();',
            'reconcilePartOfSpeechFilters() {',
            'getPartOfSpeechCount(partOfSpeech) {',
            'togglePartOfSpeechDropdown(event) {',
            'togglePartOfSpeechFilter(partOfSpeech) {',
            'clearAllPartOfSpeechFilters() {',
            'renderPartOfSpeechDropdownItems() {',
            'updatePartOfSpeechBadge() {',
        ))
        self.assert_true(part_of_speech_filter_methods, f"[{lang_name}] 词性筛选-多选、计数、清空及状态方法完整", "独立词性筛选方法集不完整")

        part_of_speech_stale_state_guard = all(token in content for token in (
            'const availableByKey = new Map(this.getAllAvailablePartOfSpeech().map(value => [',
            'if (key && availableByKey.has(key)) validValues.add(availableByKey.get(key));',
            'this.selectedPartOfSpeech = validValues;',
            'const count = this.reconcilePartOfSpeechFilters().size;',
            'getSearchFilteredWords() {\n    this.reconcilePartOfSpeechFilters();',
        ))
        self.assert_true(part_of_speech_stale_state_guard, f"[{lang_name}] 词性筛选-失效选择自动清理且 Badge 与勾选状态一致", "缺少失效词性筛选状态自清理，可能出现 Badge 有数字但下拉无勾选")

        part_of_speech_filter_logic = all(token in content for token in (
            'if (this.selectedPartOfSpeech && this.selectedPartOfSpeech.size > 0)',
            'this.wordHasPartOfSpeech(w, value)',
            'if (!matchesPartOfSpeech) return false;',
            "document.body.appendChild(menu)",
            "positionPartOfSpeechDropdownMenu(menu)",
        ))
        self.assert_true(part_of_speech_filter_logic, f"[{lang_name}] 词性筛选-仅匹配独立 partOfSpeech 且手机端浮层不裁切", "词性筛选未使用独立 partOfSpeech 字段，或下拉浮层没有脱离滚动层定位")

        similar_ex_trans_clarity = ('.similar-word-chip .similar-ex-trans {' in content and 'color: var(--text-secondary)' in content) or ('similar-ex-trans' in content and 'color:var(--text-secondary)' in content)
        self.assert_true(similar_ex_trans_clarity, f"[{lang_name}] 相近表达-例句原文高亮与例句中文翻译层次色配置", ".similar-ex-trans 缺少 color: var(--text-secondary) 层次色配置，导致与例句原文难以区分")

        # ---------------------------------------------------------------------
        # 测试点 15: 云端智能合并与本地删除记忆保护 (Smart Sync & Delete Memory)
        # ---------------------------------------------------------------------
        smart_sync_methods = 'getDeletedSet()' in content and 'recordDeletedWord(' in content and 'mergeCloudData(' in content
        self.assert_true(smart_sync_methods, f"[{lang_name}] 云端同步-智能合并与本地删除记忆保护机制", "类中缺少 getDeletedSet / recordDeletedWord / mergeCloudData 方法，会导致用户删词后同步被误还原")



        # ---------------------------------------------------------------------
        # 测试点 18: 列表中单词卡片 100% 直接展示第一组例句与翻译测试 (Word Card List Direct Example Preview Parity)
        # ---------------------------------------------------------------------
        card_ex_preview_css = all(token in content for token in (
            '.word-example-preview {',
            '.ex-preview-text {',
            'border-left: 3px solid var(--accent-primary);',
            'padding-left: 10px;',
            'border-radius: 8px 0 0 8px;',
        ))
        self.assert_true(card_ex_preview_css, f"[{lang_name}] 列表卡片-例句预览含粉红左边强调装饰与内距", "例句预览缺少 3px 强调左边、10px 内距或圆角端点")

        card_ex_preview_render = 'word-example-preview' in content and 'ex-preview-text' in content
        self.assert_true(card_ex_preview_render, f"[{lang_name}] 列表卡片-直接渲染第一组例句与翻译模板防护", "renderWordList 或 DOM 模板中缺少 word-example-preview 渲染节点")

        # ---------------------------------------------------------------------
        # 测试点 17: 全量卡片数据 100% 包含实用例句与例句翻译覆盖率测试 (Every Card Examples Coverage Parity)
        # ---------------------------------------------------------------------
        card_example_modal_render = 'renderDetailModal' in content or 'showDetailModal' in content or 'detailExampleBlock' in content
        self.assert_true(card_example_modal_render, f"[{lang_name}] 详情弹窗-点击卡片全量例句与翻译渲染防护", "renderDetailModal 中缺少例句渲染逻辑")

        cards_examples_non_empty = True
        m = re.search(r'const samples = (\[.*?\]);', content, re.DOTALL)
        if m:
            try:
                import json
                samples_data = json.loads(m.group(1), strict=False)
                for idx, item in enumerate(samples_data):
                    ex = item.get('example', '') or item.get('examples', '')
                    ex_trans = item.get('exampleTrans', '')
                    if not ex and not (
                        self.spreadsheet_import_allows_empty(item, 'examples', lang_code)
                        and self.spreadsheet_import_allows_empty(item, 'example', lang_code)
                        and self.spreadsheet_import_allows_empty(item, 'exampleTrans', lang_code)
                    ):
                        cards_examples_non_empty = False
                        print(f"  ⚠️ [{lang_name}] 发现无例句卡片: ID={item.get('id')} Word={item.get('word')}")
            except Exception as err:
                print(f"  ⚠️ 解析 samples JSON 失败: {err}")

        self.assert_true(cards_examples_non_empty, f"[{lang_name}] 数据集-常规卡片具备例句且仅 WORK 用户表格来源允许稀疏例外", "存在未包含例句且未获来源契约豁免的硬编码卡片数据")

        expected_ocr_languages = profile["ocr"]
        example_image_ocr = all(token in content for token in (
            'id="exampleImageOcrBtn"',
            'id="exampleImageFileBtn"',
            'id="exampleImageOcrInput"',
            'id="exampleImageOcrStatus"',
            'id="exampleImagePasteZone"',
            'id="exampleTextPasteBtn"',
            'id="exampleTextPasteInput"',
            'contenteditable="true"',
            'accept="image/png,image/jpeg,image/webp,.png,.jpg,.jpeg,.webp" multiple',
            'class="example-image-ocr-btn"',
            '>📋</button>',
            '>📝 <span>粘贴文本</span></button>',
            '.example-image-ocr-btn,\n.example-image-file-btn {',
            'selectExampleOcrImages() {',
            'async pasteExampleOcrImages() {',
            'async pasteExampleTextPairs() {',
            'await navigator.clipboard.readText()',
            'parseExampleTextPairs(rawText) {',
            'decodeExampleTextPasteWhitespace(value) {',
            'stripExampleTextPasteDecorations(value) {',
            r'const listPrefixPattern = /^(?:[-+*•◦▪▫‣⁃])\s+(.+)$/u;',
            "const strongWrapper = '**';",
            'if (candidate && !listPrefixPattern.test(candidate)) line = candidate;',
            'if (inner && !inner.includes(strongWrapper)) line = inner;',
            'normalizeExampleTextPasteLine(value) {',
            'return this.stripExampleTextPasteDecorations(normalized);',
            'splitExampleTextPasteTableCells(rawLine) {',
            'isExampleTextPasteTableSeparator(rawLine) {',
            'isExampleTextPasteStructuralNoise(value) {',
            'splitExampleTextPasteInlinePair(value) {',
            'splitExampleTextPasteTerminalParenthesizedPair(value) {',
            "{ open: '（', close: '）' }",
            "{ open: '(', close: ')' }",
            "const hasNestedParenthesis = ['（', '）', '(', ')'].some(mark => translation.includes(mark));",
            'if (!source || !translation || hasNestedParenthesis) continue;',
            'pair?.example === source && pair?.trans === translation',
            'validateExampleTextPastePair(first, second) {',
            'handleExampleTextPaste(rawText) {',
            'showExampleTextPasteInput(show = true) {',
            "event?.target?.id === 'exampleTextPasteInput'",
            "line.split('→')",
            'const terminalParenthesized = this.splitExampleTextPasteTerminalParenthesizedPair(line);',
            'appendValidatedPair(terminalParenthesized.values[0], terminalParenthesized.values[1])',
            "this.isExampleTextPasteTableSeparator(rawLines[index + 1] || '')",
            'contentCells.length !== 2',
            'pendingPlainLines.length % 2 !== 0',
            'const candidatePairs = [',
            'const validPairs = candidatePairs.filter(pair => this.isSafeExampleOcrPairForDraft(pair));',
            'return validPairs.length === 1 ? validPairs[0] : null;',
            'pairs.push(pair);',
            '无法唯一识别为“当前语言原句 + 中文翻译”',
            'inserted !== pairs.length',
            'handleExampleOcrPaste(event) {',
            'await navigator.clipboard.read()',
            "modal.addEventListener('paste', event => this.handleExampleOcrPaste(event));",
            'async handleExampleOcrFiles(fileInput) {',
            'splitExampleOcrMergedLine(value) {',
            'async prepareExampleOcrImage(file) {',
            'async createExampleOcrImageVariant(imageFile, mode) {',
            'async createExampleOcrLineCropImages(imageFile, lines, result) {',
            "const contrastImage = await this.createExampleOcrImageVariant(image, 'contrast');",
            "const binaryImage = await this.createExampleOcrImageVariant(image, 'binary');",
            'getExampleOcrLayoutLines(result) {',
            'selectExampleOcrAlternatingLayoutLines(lines, expectedPairCount) {',
            'async detectExampleOcrPixelTextLines(imageFile, expectedLineCount) {',
            'async getExampleOcrRefinementLayout(image, result, pairs) {',
            'const refinementLayout = await this.getExampleOcrRefinementLayout(image, result, pairs);',
            'width: refinementLayout.width,',
            'async refineExampleOcrPairsByLanguage(worker, tesseract, image, result, mixedPairs) {',
            'parseExampleOcrText(rawText) {',
            'fillExampleOcrPairs(pairs) {',
            'this.EXAMPLE_OCR_MAX_FILES = 12;',
            'this.EXAMPLE_OCR_MAX_FILE_SIZE = 12 * 1024 * 1024;',
            f'this.EXAMPLE_OCR_LANGUAGES = {expected_ocr_languages};',
            'https://cdn.jsdelivr.net/npm/tesseract.js@7.0.0/dist/tesseract.min.js',
            'worker = await tesseract.createWorker(this.EXAMPLE_OCR_LANGUAGES, 1, {',
            "tesseract.PSM?.SINGLE_BLOCK || '6'",
            "tesseract.PSM?.SINGLE_LINE || '7'",
            "tesseract.PSM?.RAW_LINE || '13'",
            "user_defined_dpi: '300'",
            "preserve_interword_spaces: '1'",
            'if (!pairs.length && preparedImage !== originalImage) {',
            'result = await worker.recognize(recognizedImage, {}, { text: true, blocks: true });',
            "worker.reinitialize('chi_sim', 1);",
            '{ text: true, blocks: true }',
            'worker.recognize(targetLineImages[layoutIndex])',
            "word.endsWith('하다')",
            'wordCharacters.slice(0, -2)',
            'voteExampleOcrTranslation(originalValue, lineValue, rawValue) {',
            'voteExampleOcrSource(originalValue, lineValue, rawValue) {',
            'voteExampleOcrSourceImageFamily(originalValue, lineValue, rawValue) {',
            'voteExampleOcrSourceImageFamilies(originalValue, originalLineValue, originalRawValue, contrastLineValue, contrastRawValue, binaryLineValue, binaryRawValue) {',
            'getExampleOcrSourceQualityScore(value) {',
            'selectExampleOcrSourceConsensus(families) {',
            "isExampleOcrNearEquivalentCandidate(leftValue, rightValue, kind = 'source') {",
            'exactFamilies: new Set(exactSupporters.map(other => other.familyIndex)),',
            'voteExampleOcrTranslationImageFamily(originalValue, lineValue, rawValue) {',
            'voteExampleOcrTranslationImageFamilies(originalValue, originalLineValue, originalRawValue, contrastLineValue, contrastRawValue, binaryLineValue, binaryRawValue) {',
            'getExampleOcrTranslationQualityScore(value) {',
            'selectExampleOcrTranslationConsensus(families) {',
            'const left = hasPageWidth ? 0',
            'strongConsensus: consensus.strongConsensus',
            'consensusFamilySupport: consensus.consensusFamilySupport',
            'this.isSafeExampleOcrSourceRefinement(lines[layoutIndex], sourceVote.text, sourceConfidence, sourceVote)',
            "source.classList.add('ocr-review-required');",
            "translation.classList.add('ocr-review-required');",
            '请重点核对黄色输入框',
            'worker.reinitialize(this.EXAMPLE_OCR_LANGUAGES[0], 1);',
            'anchorExampleOcrSourceToCurrentWord(sourceValue) {',
            'getExampleOcrEditDistance(leftValue, rightValue) {',
            'getExampleOcrSharedEdgeCount(leftValue, rightValue) {',
            '[anchorCharacters.length - 1, anchorCharacters.length, anchorCharacters.length + 1]',
            'rankedCandidates[1]?.score === rankedCandidates[0].score',
            'this.anchorExampleOcrSourceToCurrentWord(pair?.example)',
            'isSafeExampleOcrPairForDraft(pair) {',
            'this._lastExampleOcrRejectedPairCount = normalizedPairs.length - completePairs.length;',
            'refined[index].sourceReviewRequired = Boolean(refined[index].sourceReviewRequired || sourceVote.reviewRequired || !sourceAccepted);',
            'refined[index].translationReviewRequired = Boolean(refined[index].translationReviewRequired || translationVote.reviewRequired || !translationAccepted);',
            'for (let index = 0; index < validation.files.length; index += 1) {',
            'const row = emptyRows.shift() || this.addExamplePairRow(null, false);',
            'if (!source || !translation || source.value.trim() || translation.value.trim()) return;',
            'try { await worker.terminate(); }',
            "this.showToast('截图仍在识别，请等待完成后再保存');",
        ))
        ocr_handler_match = re.search(r'async handleExampleOcrFiles\(fileInput\)\s*\{(.*?)\n\s*addExamplePairRow\(', content, re.DOTALL)
        ocr_handler_source = ocr_handler_match.group(1) if ocr_handler_match else ''
        ocr_draft_only = bool(ocr_handler_match) and not any(token in ocr_handler_source for token in (
            'saveData(', 'SafeStorage.setItem(', 'indexedDB.open(', 'scheduleCloudSync('
        ))
        self.assert_true(
            example_image_ocr and ocr_draft_only,
            f"[{lang_name}] 例句截图 OCR-多图顺序、本地 Worker、草稿不覆盖与保存隔离完整",
            "缺少 OCR 上传入口/双语模型/多图顺序/Worker 释放/非覆盖填充，或识别阶段直接写入了持久化与云同步",
        )

        taxonomy_structure = all(token in content for token in (
            'id="addWordPartOfSpeechGroup"',
            'for="inputPartOfSpeech">单词词性',
            'id="inputPartOfSpeech"',
            'id="partOfSpeechInputWrapper"',
            'id="partOfSpeechOptionsToggle"',
            'id="partOfSpeechOptions" class="part-of-speech-options-menu"',
            'normalizeWordTaxonomy(word)',
            'renderPartOfSpeechLabel(word)',
            'class="part-of-speech-label"',
            'const partOfSpeech = this.formatPartOfSpeechValues(draft.partOfSpeech);',
            '!partOfSpeechKeys.has(tag.toLowerCase())',
            'samples.forEach(item => this.normalizeWordTaxonomy(item));',
            'normalizeFallbackTaxonomy(fallbackWords);',
        )) and content.index('id="addWordPartOfSpeechGroup"') < content.index('id="addWordTagsGroup"')
        self.assert_true(taxonomy_structure, f"[{lang_name}] 词性结构-独立可编辑字段位于卡片标签上方并与 Tag 隔离", "缺少单词词性输入、迁移/归一化逻辑，或字段未放在卡片标签上方")

        select_part_of_speech_start = content.find('selectPartOfSpeechOption(value) {')
        select_part_of_speech_end = content.find('reconcilePartOfSpeechFilters() {', select_part_of_speech_start)
        select_part_of_speech_source = content[select_part_of_speech_start:select_part_of_speech_end]
        taxonomy_multi_select = all(token in content for token in (
            'role="listbox" aria-multiselectable="true"',
            'getPartOfSpeechValues(value) {',
            "formatPartOfSpeechValues(value) {",
            "return this.getPartOfSpeechValues(value).join('、');",
            "option.setAttribute('aria-selected', isSelected ? 'true' : 'false');",
            'part-of-speech-option-check',
            "const existingIndex = selectedValues.findIndex(",
            'this.closePartOfSpeechOptions();',
            "words.flatMap(word => this.getPartOfSpeechValues(word?.partOfSpeech))",
            "!this.wordHasPartOfSpeech(word, selectedPartOfSpeech)",
            "value: word => this.formatPartOfSpeechValues(word?.partOfSpeech)",
        )) and select_part_of_speech_start >= 0 and "this.renderPartOfSpeechOptions('');" not in select_part_of_speech_source
        self.assert_true(taxonomy_multi_select, f"[{lang_name}] 词性多选-勾选切换后折叠、规范保存及筛选/Excel 全链路完整", "词性候选选择后未折叠，或多值没有贯通展示、筛选和 Excel 往返")

        new_word_part_of_speech_scroll_reset = all(token in content for token in (
            'resetPartOfSpeechOptionsScroll(optionsList) {',
            'optionsList.scrollTop = 0;',
            'optionsList.scrollLeft = 0;',
            "if (typeof requestAnimationFrame === 'function') requestAnimationFrame(resetScroll);",
            "const wordIdInput = document.getElementById('wordId');",
            "if (showAll && !String(wordIdInput?.value || '').trim()) {",
            'this.resetPartOfSpeechOptionsScroll(optionsList);',
        ))
        self.assert_true(
            new_word_part_of_speech_scroll_reset,
            f"[{lang_name}] 新增弹窗-完整词性候选列表每次展开均从顶部开始",
            "新建模式缺少词性列表同步与下一帧滚动归零，手机端可能复用上次停在底部的位置",
        )

        taxonomy_views = all(token in content for token in (
            '<div class="word-meaning">${this.renderPartOfSpeechLabel(w)}${this.highlightSearchMatch(w.meaning)}</div>',
            "detailMeaning.innerHTML = this.renderPartOfSpeechLabel(word) + this.escapeHtml(word.meaning)",
            "cardBackMeaning.innerHTML = this.renderPartOfSpeechLabel(word) + this.escapeHtml(word.meaning)",
            '${this.renderPartOfSpeechLabel(w)}${this.escapeHtml(w.meaning)}',
        ))
        self.assert_true(taxonomy_views, f"[{lang_name}] 词性 Label-列表、详情、复习与相近表达均显示在中文释义左侧", "至少一个卡片视图没有在中文释义左侧渲染独立词性 Label")

        taxonomy_data_valid = True
        taxonomy_dataset_count = 0
        for taxonomy_match in re.finditer(r'(?:const samples|var fallbackWords|window\.(?:JP|EN|WORK)_NOTE_ADDITIONS) = (\[.*?\]);', content, re.DOTALL):
            try:
                taxonomy_cards = json.loads(taxonomy_match.group(1), strict=False)
                taxonomy_dataset_count += 1
                if any(
                    (
                        not str(card.get('partOfSpeech') or '').strip()
                        and not self.spreadsheet_import_allows_empty(card, 'partOfSpeech', lang_code)
                    )
                    or any(
                        part.strip().lower() in [str(tag).lstrip('#').strip().lower() for tag in (card.get('tags') or [])]
                        for part in re.split(r'[、,，;；\n]+', str(card.get('partOfSpeech') or ''))
                        if part.strip()
                    )
                    for card in taxonomy_cards
                ):
                    taxonomy_data_valid = False
            except Exception:
                taxonomy_data_valid = False
        expected_taxonomy_datasets = profile["expected_taxonomy_datasets"]
        taxonomy_data_valid = taxonomy_data_valid and taxonomy_dataset_count == expected_taxonomy_datasets
        self.assert_true(taxonomy_data_valid, f"[{lang_name}] 数据迁移-独立词性与表格保真来源例外均符合契约", "samples、fallbackWords 或追加数据存在未获豁免的空词性，或词性仍混入 Tag")

        taxonomy_cloud_tracking = "'meaning', 'partOfSpeech', 'example'" in content and 'partOfSpeech,' in content
        self.assert_true(taxonomy_cloud_tracking, f"[{lang_name}] 词性持久化-新增编辑与云端逐字段同步均追踪 partOfSpeech", "独立词性字段未进入保存对象或云同步字段更新时间追踪")

        # ---------------------------------------------------------------------
        # 测试点 16: 统计数字与卡片数据一致性与自我修复测试 (Stats Data Self-Healing Parity)
        # ---------------------------------------------------------------------
        stats_self_healing = 'if (!this.words || !Array.isArray(this.words) || this.words.length === 0)' in content and 'samples' in content
        self.assert_true(stats_self_healing, f"[{lang_name}] 统计数字-updateStats 数据源自我修复保底防护", "updateStats 中缺少对 this.words 为空时的 samples 自自我修复保底，可能导致卡片有词但数字显 0")

        static_counts_bound = 'id="count-all"' in content and ('id="count-learning"' in content)
        self.assert_true(static_counts_bound, f"[{lang_name}] 统计数字-DOM 节点绑定健全性", "缺少 count-all 或 count-learning DOM 节点绑定")

        # ---------------------------------------------------------------------
        # 测试点 17: 单词列表右侧置顶/置底按钮 Panel 内部防护测试 (Scroll Track Buttons Panel Bounds)
        # ---------------------------------------------------------------------
        has_scroll_btns_dom = 'id="scrollToTopBtn"' in content and 'id="scrollToBottomBtn"' in content
        self.assert_true(has_scroll_btns_dom, f"[{lang_name}] 交互-滑动条极顶端 #scrollToTopBtn 与极底端 #scrollToBottomBtn 按钮节点健全", "DOM 中缺少 #scrollToTopBtn 或 #scrollToBottomBtn 按钮")

        has_scroll_btns_css = '.scroll-track-btn' in content and 'position: fixed' in content and 'top: calc(50%' in content
        self.assert_true(has_scroll_btns_css, f"[{lang_name}] 布局-滑动条置顶/置底按钮固定于右侧滑动条轨道高度且优雅不遮挡底栏", "CSS 中 .scroll-track-btn 缺少滑动条高度 top: calc(50% 固定定位")

        scroll_btns_tab_list_only = 'scrollToTopBtn' in content and 'tab-list' in content and 'isListTab' in content
        self.assert_true(scroll_btns_tab_list_only, f"[{lang_name}] 交互-置顶/置底按钮仅在【词库列表】Tab显隐控制防护", "switchTab 中缺少对 #scrollToTopBtn 和 #scrollToBottomBtn 仅在 tab-list 页面显隐的切换逻辑")

        # ---------------------------------------------------------------------
        # 测试点 18: 一键置顶/置底仅滚动 #wordList，不带动固定分页栏或整个页面
        # ---------------------------------------------------------------------
        has_scroll_api = 'scrollToListTop' in content and 'scrollToListBottom' in content
        self.assert_true(has_scroll_api, f"[{lang_name}] 逻辑-scrollToListTop 与 scrollToListBottom 一键直达 API 健全", "JS 中缺少 scrollToListTop 或 scrollToListBottom 函数")

        list_only_scroll = (
            'wl.scrollTop = wl.scrollHeight' in content
            and "pag.scrollIntoView({ behavior: 'smooth', block: 'center' })" not in content
            and "firstCard.scrollIntoView({ behavior: 'smooth', block: 'start' })" not in content
        )
        self.assert_true(list_only_scroll, f"[{lang_name}] 逻辑-置顶/置底按钮仅滚动 #wordList，分页栏与页面保持固定", "置顶/置底逻辑仍会 scrollIntoView 带动固定分页栏或整个页面")

        # ---------------------------------------------------------------------
        # 测试点 19: 底部导航栏紧凑高度 44px 与粉色拖动滑动条高亮测试
        # ---------------------------------------------------------------------
        compact_bottom_nav_css = 'height: 44px !important;' in content or 'height: 44px;' in content
        self.assert_true(compact_bottom_nav_css, f"[{lang_name}] 样式-底部导航栏高度紧凑化至 44px", "CSS 中 .bottom-nav 缺少 height: 44px !important 紧凑化配置")

        pink_scrollbar_css = '#wordList::-webkit-scrollbar-thumb' in content and 'var(--accent-primary, #ec4899)' in content
        self.assert_true(pink_scrollbar_css, f"[{lang_name}] 样式-粉色高亮拖动滑动条 ::-webkit-scrollbar-thumb 渲染配置", "CSS 中缺少 #wordList::-webkit-scrollbar-thumb 粉色高亮拖动滑动条配置")

        scrollbar_endpoint_arrows = all(token in content for token in (
            '#wordList::-webkit-scrollbar-button:single-button:vertical:decrement',
            '#wordList::-webkit-scrollbar-button:single-button:vertical:increment',
            "d='M4 1 7 6H1z'",
            "d='m1 2 3 5 3-5z'",
        ))
        self.assert_true(scrollbar_endpoint_arrows, f"[{lang_name}] 样式-列表滚动条顶部向上箭头与底部向下箭头成对显示", "#wordList 滚动条缺少顶部 decrement 或底部 increment 箭头")

        # ---------------------------------------------------------------------
        # 测试点 20: 卡片底部 Tag 行内打字加标签交互组件防护 (Inline Tag Input Component Test)
        # ---------------------------------------------------------------------
        inline_tag_css = all(token in content for token in (
            '.inline-tag-editor {', '.inline-tag-input {', '.inline-existing-tags-dropdown {',
            '.inline-existing-tag-option {', '.inline-existing-tags-empty {',
        ))
        self.assert_true(inline_tag_css, f"[{lang_name}] 交互-卡片底部 Tag 行内输入与已有 Tag 下拉框 CSS 健全", "CSS 中缺少行内输入框或已有 Tag 下拉列表规则")

        inline_editor_css_m = re.search(r'\.inline-tag-editor\s*\{([^}]*)\}', content, re.DOTALL)
        existing_dropdown_css_m = re.search(r'\.inline-existing-tags-dropdown\s*\{([^}]*)\}', content, re.DOTALL)
        floating_existing_tags = (
            inline_editor_css_m is not None
            and 'position: relative;' in inline_editor_css_m.group(1)
            and 'z-index: 1200;' in inline_editor_css_m.group(1)
            and existing_dropdown_css_m is not None
            and 'position: absolute;' in existing_dropdown_css_m.group(1)
            and 'top: calc(100% + 5px);' in existing_dropdown_css_m.group(1)
            and 'z-index: 1300;' in existing_dropdown_css_m.group(1)
            and '.word-card.tag-dropdown-open {' in content
            and 'z-index: 2000;' in content
            and "option.addEventListener('pointerdown'" in content
            and "hostCard.classList.add('tag-dropdown-open')" in content
            and '.inline-existing-tags-header' not in content
            and '选择词库已有 Tag' not in content
        )
        self.assert_true(floating_existing_tags, f"[{lang_name}] 交互-已有 Tag 下拉采用高层浮窗且不撑高卡片、不显示多余标题", "已有 Tag 列表仍参与卡片布局、层级不足或保留了占空间的标题文字")

        inline_tag_methods = all(token in content for token in (
            'showInlineTagInput(', 'handleInlineTagKeydown(', 'saveInlineTag(', 'addQuickTag(',
            'getExistingTagOptions(', 'mountExistingTagDropdown(', 'filterExistingTagDropdown(',
            "dropdown.setAttribute('role', 'listbox')",
        ))
        self.assert_true(inline_tag_methods, f"[{lang_name}] 交互-行内输入、已有 Tag 复用选择与搜索过滤方法集健全", "类中缺少行内加 Tag、动态已有 Tag 列表或输入过滤方法")

        shared_modal_tag_editor = all(token in content for token in (
            'id="addWordTagsGroup"',
            'id="modalTagsContainer"',
            '>卡片标签</label>',
            'this.editingModalTags = word && Array.isArray(word.tags) ? [...word.tags] : [];',
            "addWordTagsGroup.style.display = 'block';",
            'renderModalTags(',
            'showModalInlineTagInput(',
            'editModalTag(',
            'handleModalInlineTagKeydown(',
            'saveModalInlineTag(',
            'addModalQuickTag(',
            'removeModalTag(',
            'const existingWord = id ? this.words.find(w => w.id === id) : null;',
            'const tags = [...new Set((this.editingModalTags || []).map(tag => this.normalizeTaxonomyText(tag)).filter(tag => tag && !partOfSpeechKeys.has(tag.toLowerCase())))];',
        )) and "const tags = existingWord && Array.isArray(existingWord.tags) ? [...existingWord.tags] : ['名词'];" not in content
        self.assert_true(shared_modal_tag_editor, f"[{lang_name}] 新建/编辑弹窗-共用可增改删 Tag 字段并回填旧值", "新建与编辑弹窗的 Tag 字段没有统一显示、回填或保存")

        shared_modal_rating_editor = all(token in content for token in (
            'id="addWordRatingGroup"',
            'id="modalDraftRating"',
            'this.editingModalRating = word ? this.normalizeRating(word.rating) : 0;',
            "addWordRatingGroup.style.display = 'block';",
            'renderModalDraftRating()',
            'setModalDraftRatingFromPointer(event)',
            'handleModalDraftRatingKeydown(event)',
            'rating: draftRating,',
        ))
        self.assert_true(shared_modal_rating_editor, f"[{lang_name}] 新建/编辑弹窗-共用星级字段并允许修改保存", "新建与编辑弹窗的星级字段没有统一显示、回填或保存")

        shared_modal_mastered_editor = all(token in content for token in (
            'id="addWordMasteredGroup"',
            'id="modalDraftMasteredBtn"',
            '>学习状态</label>',
            'this.editingModalMastered = word ? Boolean(word.mastered) : false;',
            "addWordMasteredGroup.style.display = 'block';",
            'renderModalDraftMastered()',
            'toggleModalDraftMastered()',
            'const draftMastered = Boolean(this.editingModalMastered);',
            'mastered: draftMastered,',
        )) and 'mastered: false,' not in content[content.find('const newWord = {'):content.find('const newWord = {') + 1000]
        self.assert_true(shared_modal_mastered_editor, f"[{lang_name}] 新建/编辑弹窗-共用学习状态字段并允许切换保存", "新建与编辑弹窗的学习状态没有统一显示、回填或保存")

        shared_modal_similar_picker = all(token in content for token in (
            'id="addWordSimilarGroup"',
            'id="modalSimilarSearchInput"',
            'id="modalSimilarSearchResults"',
            'id="modalSelectedSimilarWords"',
            'this.editingModalSimilarWordIds = word ? this.getSimilarWords(word).map(similarWord => String(similarWord.id)) : [];',
            "addWordSimilarGroup.style.display = 'block';",
            'renderModalSelectedSimilarWords()',
            'searchModalSimilarWordOptions(input)',
            'addModalSimilarWord(similarWordId)',
            'removeModalSimilarWord(similarWordId)',
            'syncModalManualSimilarRelations(',
            'manualSimilarWordIds: [...draftSimilarWordIds],',
            'newWord.autoSimilarWordIds = [];',
            'similarWord.manualSimilarWordIds.push(String(newWord.id))',
        ))
        self.assert_true(shared_modal_similar_picker, f"[{lang_name}] 新建/编辑弹窗-共用相近词字段并双向保存增删关系", "新建与编辑弹窗的相近词字段没有统一显示、回填或双向保存")

        protected_word_modal_draft = all(token in content for token in (
            '<div id="wordModal" class="modal-overlay">',
            'id="closeModalBtn" type="button"',
            'id="saveWordBtn" type="button"',
            "document.getElementById('wordForm')?.addEventListener('submit', (e) => {",
            "document.getElementById('wordForm')?.addEventListener('keydown', (e) => {",
            "if (e.key !== 'Enter' || e.target?.tagName === 'TEXTAREA') return;",
            "document.getElementById('saveWordBtn')?.addEventListener('click', (e) => {",
            'return await this.saveWordFromForm(settledDraft || liveDraftBeforeBlur);',
            'const persisted = this.saveData();',
            'if (!persisted) return;',
            'this.showToast(saveSuccessMessage);',
        )) and all(token not in content for token in (
            "event.target.id === 'wordModal' && window.app) window.app.closeWordModal()",
            "if (e.target.id === 'wordModal') this.closeWordModal();",
            '<button type="submit" class="btn-primary"',
        ))
        self.assert_true(protected_word_modal_draft, f"[{lang_name}] 新增/编辑弹窗-仅右上角×或显式点击保存成功后关闭", "弹窗仍可能被遮罩点击、Enter 表单提交或其他非显式操作关闭并丢失草稿")

        first_interaction_direct_save = all(token in content for token in (
            "document.getElementById('saveWordBtn')?.addEventListener('pointerdown', (e) => {",
            "this._wordModalPointerSaveHandled = true;",
            "this._wordModalPointerSaveHandled = false;",
            "if (this._wordModalPointerSaveHandled) return;",
            "this.commitWordModalDraftAndSave(true);",
            "async commitWordModalDraftAndSave(settleFocusedInput = false) {",
            "const activeElement = document.activeElement;",
            "const liveDraftBeforeBlur = this.captureWordFormDraft();",
            "form.contains(activeElement)",
            "activeElement.blur();",
            "if (focusedControlNeedsCommit) await this.waitForWordModalInputCommit();",
            "const settledDraft = focusedControlNeedsCommit ? this.captureWordFormDraft() : liveDraftBeforeBlur;",
            "return await this.saveWordFromForm(settledDraft || liveDraftBeforeBlur);",
            "captureWordFormDraft() {",
            "examplePairs: this.collectExamplePairsFromEditor()",
            "async saveWordFromForm(draftOverride = null)",
        ))
        self.assert_true(
            first_interaction_direct_save,
            f"[{lang_name}] 新增/编辑弹窗-输入字段保持焦点时第一次按下保存即提交且同次 click 去重",
            "保存仍只依赖 focusout 后的 click，或缺少 pointerdown 提交、主动失焦、键盘 click 兜底及同次激活去重",
        )

        mobile_word_editor_durability = all(token in content for token in (
            "if (this._wordModalSaveInFlight) return false;",
            "saveButton.disabled = true;",
            "saveButton.setAttribute('aria-busy', 'true');",
            "saveButton.removeAttribute('aria-busy');",
            "saveData(options = {})",
            "const reportFailure = options.reportFailure !== false;",
            "this._lastSaveDataDurablePromise = this.queueDurableSnapshot();",
            "async confirmLastSaveDataDurableFallback()",
            "async saveWordFromForm(draftOverride = null)",
            "const wordsBeforeSave = JSON.stringify(this.words || []);",
            "const pendingBeforeSave = JSON.parse(JSON.stringify(this.getPendingCloudChanges",
            "this.saveData({ reportFailure: false });",
            "await this.confirmLastSaveDataDurableFallback();",
            "this.words = JSON.parse(wordsBeforeSave);",
            "this.savePendingCloudChanges(pendingBeforeSave);",
            "localStorage 与 IndexedDB 均未能持久保存",
        ))
        self.assert_true(
            mobile_word_editor_durability,
            f"[{lang_name}] 新增/编辑弹窗-手机 localStorage 失败时等待 IndexedDB 且双层失败回滚",
            "普通词条编辑仍会在 IndexedDB 完成前误报失败，或缺少保存锁、两层耐久确认及失败回滚",
        )

        deferred_save_failure_feedback = all(token in content for token in (
            "const saveAttemptId = (Number(this._saveDataAttemptId) || 0) + 1;",
            "this._lastSaveDataFailureFeedbackPromise = null;",
            "this.reportSaveDataFailureAfterDurableFallback(",
            "reportSaveDataFailureAfterDurableFallback(pendingSnapshot, saveAttemptId, failureMessage)",
            "indexedDbPersisted === true ? true : reportCurrentFailure()",
            "this._lastSaveDataFailureFeedbackPromise = feedbackPromise;",
        ))
        self.assert_true(
            deferred_save_failure_feedback,
            f"[{lang_name}] 通用保存失败提示-等待 IndexedDB 兜底结论后再反馈",
            "saveData 默认失败提示仍在 IndexedDB 快照完成前弹出，可能出现实际保存成功却误报失败",
        )

        detail_editor_returns_to_detail = all(token in content for token in (
            'id="detailEditBtn" type="button"',
            'this.openDetailWordEditor();',
            'openDetailWordEditor() {',
            'this.wordModalReturnContext = {',
            "detailModal.classList.remove('active');",
            'this.editWord(wordId, true);',
            'this.restoreDetailAfterWordModal();',
            'restoreDetailAfterWordModal() {',
            'this.showDetailModal(returnContext.wordId, true);',
            'detailScrollContent.scrollTop = savedScrollTop;',
            'editWord(id, preserveDetailReturn = false)',
        )) and 'window.app.closeDetailModal(); window.app.editWord(id);' not in content
        self.assert_true(detail_editor_returns_to_detail, f"[{lang_name}] 详情→编辑-保存或×关闭编辑层后恢复原详情、历史与滚动位置", "详情编辑仍直接销毁详情弹窗，或编辑层关闭后未恢复原卡片上下文")

        detail_actions_contract = self.quality_contract["uiContracts"]["detailModalActions"]
        detail_delete_id = detail_actions_contract["deleteButtonId"]
        detail_speak_id = detail_actions_contract["speakButtonId"]
        detail_edit_id = detail_actions_contract["editButtonId"]
        detail_delete_pos = content.find(f'id="{detail_delete_id}"')
        detail_speak_pos = content.find(f'id="{detail_speak_id}"')
        detail_edit_pos = content.find(f'id="{detail_edit_id}"')
        detail_delete_css_match = re.search(r'\.detail-delete-btn\s*\{([^}]*)\}', content, re.DOTALL)
        detail_delete_css = detail_delete_css_match.group(1) if detail_delete_css_match else ''
        detail_delete_size = int(detail_actions_contract["deleteControlSizePx"])
        detail_delete_structure = (
            detail_delete_pos >= 0
            and detail_delete_pos < detail_speak_pos < detail_edit_pos
            and f'id="{detail_delete_id}" type="button"' in content
            and f'aria-label="{detail_actions_contract["deleteAccessibleName"]}"' in content
            and f'title="{detail_actions_contract["deleteAccessibleName"]}"' in content
            and f'flex: 0 0 {detail_delete_size}px;' in detail_delete_css
            and f'width: {detail_delete_size}px;' in detail_delete_css
            and f'min-width: {detail_delete_size}px;' in detail_delete_css
            and f'height: {detail_delete_size}px;' in detail_delete_css
            and 'color: var(--accent-danger);' in detail_delete_css
        )
        self.assert_true(
            detail_delete_structure,
            f"[{lang_name}] 详情底栏-小型删除按钮位于发音左侧且具备无障碍危险样式",
            "详情删除按钮缺失、顺序错误、未固定为 40×40px，或缺少 title/aria-label/危险色",
        )

        delete_word_match = re.search(
            r'\n\s*deleteWord\(id\)\s*\{(.*?)\n\s*getSearchFilteredWords\(',
            content,
            re.DOTALL,
        )
        delete_word_body = delete_word_match.group(1) if delete_word_match else ''
        confirmation_index = delete_word_body.find('confirm(')
        snapshot_index = delete_word_body.find('const mutationSnapshot = this.captureDirectWordMutationState()')
        tombstone_index = delete_word_body.find('this.recordDeletedWord(target)')
        filter_index = delete_word_body.find('this.words = this.words.filter')
        persistence_index = delete_word_body.find('this.persistDirectWordMutationWithFallback(')
        go_back_match = re.search(
            r'\n\s*goBackDetailModal\(\)\s*\{(.*?)\n\s*closeDetailModal\(',
            content,
            re.DOTALL,
        )
        go_back_body = go_back_match.group(1) if go_back_match else ''
        detail_delete_match = re.search(
            r'\n\s*deleteCurrentDetailWord\(\)\s*\{(.*?)\n\s*deleteWord\(id\)',
            content,
            re.DOTALL,
        )
        detail_delete_body = detail_delete_match.group(1) if detail_delete_match else ''
        delete_failure_index = detail_delete_body.find('if (!deleted) return false;')
        context_guard_index = detail_delete_body.find("if (String(this.currentDetailWordId || '') !== String(wordId)) return true;")
        return_parent_index = detail_delete_body.find('if (!this.goBackDetailModal()) this.closeDetailModal();')
        detail_delete_interaction = all(token in content for token in (
            "document.getElementById('detailDeleteBtn')?.addEventListener('click', (e) => {",
            'this.deleteCurrentDetailWord();',
            'deleteCurrentDetailWord() {',
            'const wordId = this.currentDetailWordId;',
            'const deletion = this.deleteWord(wordId);',
            'if (!deletion || typeof deletion.then !== \'function\') return finish(deletion);',
            'const uiCompletion = Promise.resolve(deletion).then(finish);',
            'this._lastWordDeletionUiPromise = uiCompletion;',
        )) and all(token in go_back_body for token in (
            'if (!Array.isArray(this.detailModalHistory))',
            'while (this.detailModalHistory.length > 0)',
            'this.detailModalHistory.pop()',
            'String(word.id) === String(prevWordId)',
            'if (!previousWord) continue;',
            'this.showDetailModal(previousWord.id, true);',
            'return true;',
            'return false;',
        )) and all(token in delete_word_body for token in (
            'if (!confirm(',
            'if (!target) return false;',
            'this.showToast(\'⏳ 正在删除…\');',
            'if (!persisted) return false;',
            "this.showToast('🗑️ 已删除');",
            'const guardedPersistence = Promise.resolve(persistence).then(finish).finally(release);',
        )) and confirmation_index >= 0 and confirmation_index < snapshot_index < tombstone_index < filter_index < persistence_index \
            and delete_failure_index >= 0 and delete_failure_index < context_guard_index < return_parent_index
        self.assert_true(
            detail_delete_interaction,
            f"[{lang_name}] 详情删除-耐久成功后返回最近有效上级、根详情才关闭且不覆盖新上下文",
            "详情删除未复用共享管线、未跳过陈旧历史、失败时提前弹栈，或成功后仍无条件关闭详情",
        )

        delete_durability_contract = self.quality_contract["uiContracts"]["cardActions"]
        delete_durability_static = all(token in content for token in (
            '&& !SafeStorage.hasVolatileValue(this.DELETED_KEY);',
            'const deletedRecords = this.getDeletedRecords ? this.getDeletedRecords() : {};',
            'deletedJson: JSON.stringify(deletedRecords || {})',
            "this.saveDeletedRecords(JSON.parse(snapshot.deletedJson || '{}'))",
            'if (this._wordDeletionMutationInFlight || !id) return false;',
            'setWordDeletionPending(wordId, pending) {',
            'deleteButton.disabled = Boolean(pending);',
            "deleteButton.setAttribute('aria-busy', 'true');",
            "deleteButton.removeAttribute('aria-busy');",
            'this._lastWordDeletionMutationPromise = guardedPersistence;',
        ))
        self.assert_true(
            delete_durability_static
            and delete_durability_contract.get('deleteMutationDurability') == 'verified-localStorage-or-confirmed-IndexedDB-before-result'
            and delete_durability_contract.get('deleteMutationSnapshot') == ['words', 'deleted-records', 'pending-cloud-changes']
            and delete_durability_contract.get('deleteMutationInFlightGuard') is True,
            f"[{lang_name}] 词条删除-localStorage/IndexedDB 双层耐久、三份快照与等待防重复完整",
            "词条删除未把墓碑纳入主存储判定/删除前快照，或缺少备用事务等待、按钮忙碌态和防重复锁",
        )

        word_list_isolated_scroll = 'flex-shrink: 0;' in content and '#wordList::-webkit-scrollbar' in content
        self.assert_true(word_list_isolated_scroll, f"[{lang_name}] 布局-#wordList 独立滚动与搜索/Tag控件置顶固定不动", "缺少 #wordList 独立滚动或 flex-shrink: 0 防压缩设置")

        # ---------------------------------------------------------------------
        # 测试点 21: #paginationBar 为 #wordList 外部持久兄弟节点，列表重绘不能删除它
        # ---------------------------------------------------------------------
        persistent_pagination = (
            content.count('id="paginationBar"') == 1
            and 'word-list-inline-pagination' in content
            and "}).join('') + '<div id=\"paginationBar\"'" not in content
            and 'renderPaginationControls' in content
        )
        self.assert_true(persistent_pagination, f"[{lang_name}] 结构-分页栏为 wordList 外部唯一持久节点，列表重绘不丢失", "#paginationBar 仍在 renderWordList 中动态拼接、重复出现或缺失")

        # ---------------------------------------------------------------------
        # 测试点 22: 翻页工具栏固定悬浮与强常驻 (Never Hide Pagination Bar) 防护测试
        # ---------------------------------------------------------------------
        pagination_always_flex = 'paginationBar.style.display = \'flex\'' in content and 'safeTotalPages = Math.max(1, totalPages)' in content and 'if (totalItems <= 0)' in content
        self.assert_true(pagination_always_flex, f"[{lang_name}] 逻辑-翻页工具栏有结果时常驻、0 条时隐藏", "renderPaginationControls 未区分 0 条空结果与至少 1 条有效结果")

        pagination_inline_css = 'position: relative' in content and 'z-index: 10' in content
        self.assert_true(pagination_inline_css, f"[{lang_name}] 样式-翻页工具栏采用 relative 相对定位内联流式布局 (防止 fixed 浮层遮挡与撕裂卡片按钮点击)", "CSS 中缺少 .pagination-bar 的 position: relative !important 相对定位")

        switch_tab_pagination = 'const paginationBar = document.getElementById(\'paginationBar\');' in content and 'showListNavigation = isListTab && hasListItems' in content
        self.assert_true(switch_tab_pagination, f"[{lang_name}] 逻辑-switchTab 按列表 Tab 与实际卡片数量联动导航显隐", "switchTab 未同时判断当前是否在列表页以及是否存在卡片")

        empty_navigation_hidden = all(token in content for token in (
            'updateListNavigationVisibility(false)',
            'updateListNavigationVisibility(true)',
            'const shouldShow = Boolean(hasItems && isListTab)',
            "if (topBtn) topBtn.style.setProperty('display', shouldShow ? 'flex' : 'none', 'important')",
            "if (bottomBtn) bottomBtn.style.setProperty('display', shouldShow ? 'flex' : 'none', 'important')",
        )) and 'this.renderPaginationControls(0, 0)' not in content
        self.assert_true(empty_navigation_hidden, f"[{lang_name}] 空结果-隐藏分页栏与置顶/置底按钮并支持恢复", "空结果分支仍渲染分页，或没有统一隐藏三个列表导航控件")

        # ---------------------------------------------------------------------
        # 测试点 23: 卡片底部仅保留 Tag 栏与朗读/编辑/删除，掌握状态统一由右上角 Label 切换
        # ---------------------------------------------------------------------
        render_list_match = re.search(
            r'renderWordList\(\)\s*\{(.*?)\n\s*updateListNavigationVisibility\(hasItems\)',
            content,
            re.DOTALL,
        )
        render_list_source = render_list_match.group(1) if render_list_match else ''
        has_card_footer_actions = all(token in render_list_source for token in (
            'class="word-footer"', 'this.renderWordTagsHtml(w)', 'class="card-actions"',
            'speakWord', 'editWord', 'deleteWord',
        ))
        bottom_status_removed = not bool(re.search(
            r'class="action-btn[^\"]*"[^>]*toggleMastered',
            render_list_source,
        ))
        self.assert_true(
            has_card_footer_actions and bottom_status_removed,
            f"[{lang_name}] 结构-列表底部仅保留 Tag、朗读、编辑、删除且无重复状态按钮",
            "单词卡片底栏缺少必要操作，或仍保留喇叭旁的学习中/已掌握按钮",
        )

        # ---------------------------------------------------------------------
        # 测试点 24: 自定义 Tag 均可删除并阻止冒泡，词性不再混入 Tag
        # ---------------------------------------------------------------------
        remove_tag_protection = all(token in content for token in (
            'class="tag-badge custom-tag"',
            'title="删除标签">×</i>',
            'removeCustomTag(wordId, tagName)',
            "const cleanTag = String(tagName || '').replace(/^#/, '').trim();",
            "word.tags = word.tags.filter(tag => String(tag || '').replace(/^#/, '').trim() !== cleanTag);",
            'word.updatedAt = Date.now();',
        ))
        self.assert_true(remove_tag_protection, f"[{lang_name}] 交互-底部仅保留可删除持久化的自定义 Tag", "自定义 Tag 缺少删除入口、持久化或冒泡防护")

        custom_tag_css_m = re.search(r'\.tag-badge\.custom-tag\s*\{([^}]*)\}', content, re.DOTALL)
        active_tag_css_m = re.search(r'\.active-tag-chip\s*\{([^}]*)\}', content, re.DOTALL)
        reusable_tag_css_m = re.search(r'\.inline-existing-tag-option\s*\{([^}]*)\}', content, re.DOTALL)
        selected_tag_css_m = re.search(r'\.tag-dropdown-item\.selected\s*\{([^}]*)\}', content, re.DOTALL)
        neutral_tag_blocks = [
            custom_tag_css_m.group(1) if custom_tag_css_m else '',
            active_tag_css_m.group(1) if active_tag_css_m else '',
            reusable_tag_css_m.group(1) if reusable_tag_css_m else '',
        ]
        all_tags_neutral_gray = (
            all('rgba(255, 255, 255, 0.06)' in block and 'var(--text-secondary)' in block for block in neutral_tag_blocks)
            and selected_tag_css_m is not None
            and 'rgba(255, 255, 255, 0.12)' in selected_tag_css_m.group(1)
            and '#a5b4fc' not in (custom_tag_css_m.group(1) if custom_tag_css_m else '')
            and 'var(--accent-gradient)' not in (active_tag_css_m.group(1) if active_tag_css_m else '')
            and 'var(--accent-primary' not in (reusable_tag_css_m.group(1) if reusable_tag_css_m else '')
        )
        self.assert_true(all_tags_neutral_gray, f"[{lang_name}] 样式-自定义、已选与已有 Tag 选项全部统一为中性灰色", "自定义 Tag 仍保留蓝紫、粉色或渐变等特殊配色")

        # ---------------------------------------------------------------------
        # 测试点 25: 卡片点击 showDetailModal 触发事件与 card-actions stopPropagation 事件隔离
        # ---------------------------------------------------------------------
        card_event_isolation = 'showDetailModal' in content and 'onclick="event.stopPropagation()"' in content
        self.assert_true(card_event_isolation, f"[{lang_name}] 结构-卡片主体 showDetailModal 弹窗与底部操作栏 stopPropagation 事件防护隔离", "卡片底部操作栏缺少 event.stopPropagation() 事件阻断隔离")

        # ---------------------------------------------------------------------
        # 测试点 26: 翻页工具栏 btnPrevPage 与 btnNextPage 动态事件监听与 disabled 态切换
        # ---------------------------------------------------------------------
        pagination_event_listener = 'btnPrevPage' in content and 'btnNextPage' in content and 'addEventListener(\'click\'' in content
        self.assert_true(pagination_event_listener, f"[{lang_name}] 逻辑-翻页工具栏按钮 btnPrevPage/btnNextPage 事件监听与 disabled 禁用态响应防护", "renderPaginationControls 中缺少 btnPrevPage 或 btnNextPage 的点击事件监听注册")

        # ---------------------------------------------------------------------
        # 测试点 27: 复习卡片背面 Tag 标签栏容器 (#cardBackTags) 与 renderWordTagsHtml 实时渲染防护
        # ---------------------------------------------------------------------
        card_back_tags_protection = 'id="cardBackTags"' in content and 'renderWordTagsHtml' in content
        self.assert_true(card_back_tags_protection, f"[{lang_name}] 结构-复习卡片背面 Tag 标签栏容器 (#cardBackTags) 与 renderWordTagsHtml 实时渲染防护", "复习卡片背面缺少 id=\"cardBackTags\" 节点或 renderWordTagsHtml 渲染函数")

        # ---------------------------------------------------------------------
        # 测试点 28: 卡片复习背面加/删标签保持卡片翻拽状态防护 (Preserve Flashcard Flip State on Tag Update)
        # ---------------------------------------------------------------------
        preserve_flip_tag_update = 'cardBackTags.innerHTML = this.renderWordTagsHtml' in content
        self.assert_true(preserve_flip_tag_update, f"[{lang_name}] 交互-复习卡片背面编辑 Tag 原地刷新不复位卡片翻面", "saveInlineTag/addQuickTag/removeCustomTag 中缺少 cardBackTags 原地更新逻辑，会导致打标签时卡片被误翻转回到正面")

        # ---------------------------------------------------------------------
        # 测试点 29: 复习卡片背面 .card-face-back 与全局粉色拖动滑动条高亮配置
        # ---------------------------------------------------------------------
        card_back_scrollbar_css = '.card-face-back::-webkit-scrollbar' in content and 'var(--accent-primary, #ec4899)' in content
        self.assert_true(card_back_scrollbar_css, f"[{lang_name}] 样式-复习卡片背面 .card-face-back 粉色高亮拖动滑动条 CSS 规则", "CSS 中缺少 .card-face-back::-webkit-scrollbar 专属滑动条配置")

        # ---------------------------------------------------------------------
        # 测试点 30: 存储沙盒与全局防崩溃护盾防护 (SafeStorageWrapper)
        # ---------------------------------------------------------------------
        safe_storage_wrapper = all(token in content for token in (
            'class SafeStorageWrapper', 'SafeStorage',
            'localStorage.getItem(key) !== serialized',
            'flushMemoryStore()', 'hasVolatileValue(key)',
            'const durable = !SafeStorage.hasVolatileValue(this.STORAGE_KEY)',
            "if (!durable)", "return false;",
        ))
        self.assert_true(safe_storage_wrapper, f"[{lang_name}] 安全-SafeStorageWrapper 写入回读验证、临时数据重试与保存失败显式返回", "浏览器持久存储失败仍可能被静默降级为内存数据并误报保存成功")

        mobile_cloud_durable_fallback = all(token in content for token in (
            "const DurableStorage = {",
            "window.indexedDB.open(this.databaseName, 1)",
            "database.transaction(this.storeName, 'readwrite')",
            "getPersistentItem(key)",
            "LOCAL_SNAPSHOT_META_KEY",
            "getDurableSnapshotSummary(snapshot)",
            "shouldRestoreDurableSnapshot(snapshot",
            "this._startupLocalSnapshotSummary",
            "async persistDurableSnapshot()",
            "async restoreDurableSnapshot()",
            "async saveCloudBaselineRevision(revision)",
            "const persistedBaselineRaw = SafeStorage.getPersistentItem(this.CLOUD_BASE_REVISION_KEY);",
            "const indexedDbSnapshotMatches = this.queueDurableSnapshot",
            "? await this.queueDurableSnapshot()",
            "if (durableOnly > 0 && localOnly === 0) return true;",
            "if (localOnly > 0 && durableOnly === 0) return false;",
            "const indexedDbDurable = await this.persistDurableSnapshot();",
            "if (!localDurable && !indexedDbDurable) return false;",
            "pendingIds: Object.keys(pending)",
            "if (durablePendingOnly > 0 && localPendingOnly === 0) return true;",
            "if (this.restoreDurableSnapshot) this.restoreDurableSnapshot();",
            "await this.replaceLocalWithCloudRows(dataRows);",
            "await this.mergeCloudRows(dataRows);",
            "localStorage 与 IndexedDB 均未能持久保存",
            "云端词库与版本基线未能一致持久保存",
        ))
        mobile_cloud_durable_fallback = mobile_cloud_durable_fallback and content.count(
            "if (!await this.saveCloudBaselineRevision("
        ) == 5
        self.assert_true(mobile_cloud_durable_fallback, f"[{lang_name}] 云同步-手机 localStorage 受限时使用 IndexedDB 持久化并在重载后恢复", "云端数据下载后仍只依赖 localStorage，手机端可能因存储限制误报持久化失败")

        persistence_gated_feedback = (
            content.count('const persisted = this.saveData();') >= 3
            and (
                content.count('if (!persisted) return;')
                + content.count('if (!persisted) return false;')
            ) >= 4
            and 'let persisted = this.saveData({ reportFailure: false });' in content
            and 'persisted = await this.confirmLastSaveDataDurableFallback();' in content
            and 'this.words = JSON.parse(wordsBeforeSave);' in content
            and 'persistDirectWordMutationWithFallback(snapshot, failureMessage)' in content
            and 'const locallyPersisted = this.saveData({ reportFailure: false });' in content
            and 'if (!persisted) return false;' in content
            and 'this._lastMasteredMutationPromise = guardedPersistence;' in content
            and 'this._lastWordDeletionMutationPromise = guardedPersistence;' in content
            and 'this._lastWordDeletionUiPromise = uiCompletion;' in content
        )
        self.assert_true(persistence_gated_feedback, f"[{lang_name}] 持久化-编辑、相近表达、状态、删除、导入和清空仅在落盘成功后提示完成", "部分编辑入口仍可能在持久化失败后显示成功或继续完成后续动作")

        # ---------------------------------------------------------------------
        # 测试点 31: 相近表达纯手动关系与面板交互防护 (getSimilarWords & renderSimilarBlockHtml)
        # ---------------------------------------------------------------------
        similar_words_manual_view = 'getSimilarWords(' in content and 'renderSimilarBlockHtml(' in content and 'similar-word-chip' in content
        self.assert_true(similar_words_manual_view, f"[{lang_name}] 相近表达-getSimilarWords 手动关系读取与面板交互防护", "缺少 getSimilarWords 或 renderSimilarBlockHtml 方法")

        similar_word_title_css = re.search(r'\.similar-word-title\s*\{([^}]*)\}', content, re.DOTALL)
        similar_word_text_css = re.search(r'\.similar-word-text\s*\{([^}]*)\}', content, re.DOTALL)
        similar_word_reading_css = re.search(r'\.similar-word-reading\s*\{([^}]*)\}', content, re.DOTALL)
        similar_word_note_css = re.search(r'\.similar-word-pronunciation-note\s*\{([^}]*)\}', content, re.DOTALL)
        similar_word_pronunciation_note = all(token in content for token in (
            "const cleanPronunciationNote = typeof w.pronunciationNote === 'string' ? w.pronunciationNote.trim() : '';",
            '${cleanReading ? `<span class="similar-word-reading"',
            '${cleanPronunciationNote ? `<span class="similar-word-pronunciation-note"',
            'title="${this.escapeHtml(cleanPronunciationNote)}"',
            '>${this.escapeHtml(cleanPronunciationNote)}</span>',
            '.similar-word-pronunciation-note {',
            'color: #f6a96b;',
            'text-overflow: ellipsis;',
        )) and content.index('${cleanReading ? `<span class="similar-word-reading"') < content.index('${cleanPronunciationNote ? `<span class="similar-word-pronunciation-note"') \
            and bool(similar_word_title_css and 'align-items: baseline;' in similar_word_title_css.group(1)) \
            and all(css_match and 'line-height: 1.25;' in css_match.group(1) for css_match in (
                similar_word_text_css, similar_word_reading_css, similar_word_note_css
            ))
        self.assert_true(
            similar_word_pronunciation_note,
            f"[{lang_name}] 相近表达-发音备注只读显示在读音标注右侧并按文字基线对齐",
            "相近表达卡片未清洗/转义 pronunciationNote，或备注节点、位置、基线、杏黄色省略样式不正确",
        )

        similar_word_title_shrink_priority = (
            bool(similar_word_title_css and all(token in similar_word_title_css.group(1) for token in (
                'min-width: 0;', 'overflow: hidden;', 'white-space: nowrap;',
            )))
            and bool(similar_word_text_css and all(token in similar_word_text_css.group(1) for token in (
                'flex: 0 0 auto;', 'white-space: nowrap;',
            )))
            and bool(similar_word_reading_css and all(token in similar_word_reading_css.group(1) for token in (
                'flex: 0 0 auto;', 'white-space: nowrap;',
            )))
            and bool(similar_word_note_css and all(token in similar_word_note_css.group(1) for token in (
                'flex: 1 1 auto;', 'min-width: 0;', 'overflow: hidden;',
                'text-overflow: ellipsis;', 'white-space: nowrap;',
            )))
        )
        self.assert_true(
            similar_word_title_shrink_priority,
            f"[{lang_name}] 相近表达-词条与读音完整单行且末尾发音备注优先缩短",
            "相近表达标题未固定词条/读音宽度，或发音备注未承担剩余空间收缩与省略号",
        )

        similar_word_manual_controls = all(token in content for token in (
            'class="similar-panel-add-btn"',
            'class="similar-word-remove-btn"',
            'toggleSimilarWordPicker(',
            'searchSimilarWordOptions(',
            'addSimilarWord(',
            'removeSimilarWord(',
            'refreshSimilarWordPanels(',
        ))
        self.assert_true(similar_word_manual_controls, f"[{lang_name}] 相近表达-标题＋库内搜索添加与卡片右上角×删除控件完整", "相近表达 Panel 缺少＋搜索添加、×删除或双视图刷新 API")

        similar_word_persistence = all(token in content for token in (
            'manualSimilarWordIds',
            'hiddenSimilarWordIds',
            'this.saveData()',
            'const seenIds = new Set();',
            'return manualIds',
        ))
        self.assert_true(similar_word_persistence, f"[{lang_name}] 相近表达-仅按人工关系不限量读取、去重并持久化", "相近表达未严格读取 manualSimilarWordIds，或缺少人工关系持久化")

        similar_word_durable_fallback = all(token in content for token in (
            'captureDirectWordMutationState()',
            'restoreDirectWordMutationState(snapshot)',
            'persistDirectWordMutationWithFallback(snapshot, failureMessage)',
            'const locallyPersisted = this.saveData({ reportFailure: false });',
            'this.confirmLastSaveDataDurableFallback().then(indexedDbPersisted =>',
            'const mutationSnapshot = this.captureDirectWordMutationState();',
            'if (this._similarWordMutationInFlight) return false;',
            'this._lastSimilarWordMutationPromise = guardedPersistence;',
            "this.savePendingCloudChanges(JSON.parse(snapshot.pendingJson || '{}'))",
        ))
        self.assert_true(
            similar_word_durable_fallback,
            f"[{lang_name}] 相近表达-新增删除排序等待 localStorage 或 IndexedDB 后再反馈并可回滚",
            "相近表达直接变更缺少双层耐久确认、防重复守卫或失败回滚",
        )

        similar_word_direct_card_sort = all(token in content for token in (
            '.similar-word-list {',
            'data-similar-word-id=',
            'onpointerdown="(window.app||window.vocabApp).startSimilarWordSort',
            'ontouchstart="(window.app||window.vocabApp).startSimilarWordTouchSort',
            'handleSimilarWordSortKey(event, targetWordId)',
            'persistSimilarWordOrder(targetWordId, container)',
            "targetWord.manualSimilarWordIds = nextIds;",
            "this.showToast('✅ 相近表达顺序已保存')",
        )) and 'similar-word-drag-handle' not in content
        self.assert_true(similar_word_direct_card_sort, f"[{lang_name}] 相近表达排序-整张卡片支持鼠标与触屏拖动且不增加按钮", "相近表达未绑定整卡 Pointer/Touch 排序、未持久化 manualSimilarWordIds，或错误增加了拖拽按钮")

        modal_similar_word_direct_card_sort = all(token in content for token in (
            'class="modal-draft-selected-word"',
            'onpointerdown="(window.app||window.vocabApp).startModalSimilarWordSort(event)"',
            'ontouchstart="(window.app||window.vocabApp).startModalSimilarWordTouchSort(event)"',
            'onkeydown="(window.app||window.vocabApp).handleModalSimilarWordSortKey(event)"',
            'getModalSimilarWordSortState(event, inputType)',
            "mode: 'modal-draft'",
            'persistModalSimilarWordOrder(container)',
            'this.editingModalSimilarWordIds = displayedIds;',
            "if (state.mode === 'modal-draft') return this.persistModalSimilarWordOrder(state.container);",
            '.modal-draft-selected-word.similar-sort-dragging',
        )) and 'modal-similar-word-drag-handle' not in content
        self.assert_true(modal_similar_word_direct_card_sort, f"[{lang_name}] 相近表达排序-新增编辑弹窗整卡拖动仅更新草稿且不增加按钮", "新增/编辑弹窗相近词未绑定整卡 Pointer/Touch/键盘排序、未隔离草稿保存时机，或错误增加了拖拽按钮")

        similar_word_sort_guards = all(token in content for token in (
            'isSimilarWordSortInteractiveTarget(target)',
            "target.closest('button, input, textarea, select, a, .star-rating, .rating-star",
            "state.activationTimer = setTimeout(() => {",
            "if (distance > 10) this.finishSimilarWordSort(null, true);",
            "this._suppressSimilarWordClickUntil = Date.now() + 500;",
            "this.autoScrollSimilarWordSort(state, Number(point.clientY || 0));",
        ))
        self.assert_true(similar_word_sort_guards, f"[{lang_name}] 相近表达排序-触屏长按、滚动取消、内部控件隔离与拖后防误点", "整卡拖拽可能抢占手机滚动、误触状态/星级/删除按钮或拖完误开详情")

        automatic_similarity_disabled = all(token in content for token in (
            'newWord.autoSimilarWordIds = [];',
            'w.autoSimilarWordIds = [];',
            '暂无相近表达，可点击右上角＋添加',
        )) and all(token not in content for token in (
            'calculateAutomaticSimilarWords(',
            'automaticWords.concat(',
            'targetWord.autoSimilarWordIds = this.',
        ))
        self.assert_true(automatic_similarity_disabled, f"[{lang_name}] 相近表达-彻底禁用自动计算与旧快照，仅允许人工添加编辑", "仍存在自动相近词算法、自动快照展示路径，或旧缓存快照未在装载时清空")

        bidirectional_manual_similarity = all(token in content for token in (
            'similarWord.manualSimilarWordIds = Array.isArray(similarWord.manualSimilarWordIds)',
            'similarWord.manualSimilarWordIds.push(String(targetWord.id))',
            'similarWord.hiddenSimilarWordIds = similarWord.hiddenSimilarWordIds.filter',
            'this.refreshSimilarWordPanels(similarWord.id)',
        ))
        self.assert_true(bidirectional_manual_similarity, f"[{lang_name}] 相近表达-人工添加自动建立并刷新双向持久关联", "A 手动添加 B 时未同步把 A 写入 B 的相近表达关系或未刷新反向视图")

        bidirectional_manual_delete = all(token in content for token in (
            'similarWord.manualSimilarWordIds = (Array.isArray(similarWord.manualSimilarWordIds)',
            '.filter(id => id !== String(targetWord.id));',
            'if (!similarWord.hiddenSimilarWordIds.includes(String(targetWord.id))) similarWord.hiddenSimilarWordIds.push(String(targetWord.id));',
            '已双向删除相近关系',
        ))
        self.assert_true(bidirectional_manual_delete, f"[{lang_name}] 相近表达-点击×同步删除双方关系并写入双向删除记忆", "A 删除 B 后仍可能在 B 的相近表达中残留 A，或被旧迁移重新补回")

        bidirectional_legacy_migration = all(token in content for token in (
            'SIMILAR_RELATION_MIGRATION_KEY',
            'migrateBidirectionalManualSimilarities()',
            'this.migrateBidirectionalManualSimilarities();',
            'if (reverseHiddenIds.includes(String(sourceWord.id))) return;',
            "SafeStorage.setItem(this.SIMILAR_RELATION_MIGRATION_KEY, 'done')",
        ))
        self.assert_true(bidirectional_legacy_migration, f"[{lang_name}] 相近表达-已有单向人工关系一次性补齐反向关系且尊重单侧隐藏", "旧数据不会自动迁移为双向关系，或迁移会错误恢复用户已删除的反向卡片")

        similar_search_contract = self.quality_contract["dataContracts"]["similarWordSearch"]
        expected_similar_fields = similar_search_contract[f"{lang_code}Fields"]
        expected_similar_secondary = "enMeaning" if lang_code == "work" else None
        expected_similar_profile_token = (
            "this.SIMILAR_SEARCH_SECONDARY_FIELD = 'enMeaning';"
            if expected_similar_secondary
            else "this.SIMILAR_SEARCH_SECONDARY_FIELD = null;"
        )
        similar_values_match = re.search(
            r"getSimilarWordSearchValues\(word\)\s*\{(.*?)\n\s*\}\n\s*\n\s*matchesSimilarWordSearch\(",
            content,
            re.S,
        )
        similar_matcher_match = re.search(
            r"matchesSimilarWordSearch\(word, query\)\s*\{(.*?)\n\s*\}\n\s*\n\s*searchModalSimilarWordOptions\(",
            content,
            re.S,
        )
        modal_similar_match = re.search(
            r"searchModalSimilarWordOptions\(input\)\s*\{(.*?)\n\s*\}\n\s*\n\s*addModalSimilarWord\(",
            content,
            re.S,
        )
        panel_similar_match = re.search(
            r"searchSimilarWordOptions\(input, targetWordId\)\s*\{(.*?)\n\s*\}\n\s*\n\s*restoreSimilarWordResultsScroll\(",
            content,
            re.S,
        )
        similar_values_body = similar_values_match.group(1) if similar_values_match else ""
        similar_matcher_body = similar_matcher_match.group(1) if similar_matcher_match else ""
        similar_entry_bodies = [match.group(1) if match else "" for match in (modal_similar_match, panel_similar_match)]
        excluded_similar_fields = similar_search_contract["excludedAuxiliaryFields"]
        similar_word_search_scope = (
            expected_similar_fields == ["word", "reading", "meaning"]
            + ([expected_similar_secondary] if expected_similar_secondary else [])
            and expected_similar_profile_token in content
            and all(token in similar_values_body for token in (
                "word?.word", "word?.reading", "word?.meaning",
                "this.SIMILAR_SEARCH_SECONDARY_FIELD", "word?.[secondaryField]",
            ))
            and all(field not in similar_values_body for field in excluded_similar_fields)
            and all(token in similar_matcher_body for token in (
                "String(query || '').trim().toLowerCase()",
                "this.getSimilarWordSearchValues(word).some",
                "String(value || '').trim().toLowerCase().includes(normalizedQuery)",
            ))
            and all("this.matchesSimilarWordSearch(word, query)" in body for body in similar_entry_bodies)
            and all(f".slice(0, {similar_search_contract['resultLimit']})" in body for body in similar_entry_bodies)
            and all(
                f"word.{field}" not in body and f"word?.{field}" not in body
                for body in similar_entry_bodies
                for field in excluded_similar_fields
            )
        )
        self.assert_true(
            similar_word_search_scope,
            f"[{lang_name}] 相近表达-profile 字段 helper 同时服务编辑器、详情与复习搜索",
            "相近表达搜索没有复用统一 helper、profile 第二释义不正确，或错误纳入例句/标签/备注/词性字段",
        )

        similar_word_already_added_disabled = all(token in content for token in (
            '.similar-word-search-result:disabled',
            'class="similar-word-added-badge">已添加',
            'const addedIds = new Set(this.getSimilarWords(targetWord, 3)',
            "disabled aria-disabled=\"true\"",
            "isAdded ? ' is-added' : ''",
        ))
        self.assert_true(similar_word_already_added_disabled, f"[{lang_name}] 相近表达-搜索结果中的已添加词灰化禁用并显示状态", "已存在于当前 Panel 的词仍可在搜索结果中重复点击，或缺少‘已添加’状态提示")

        similar_word_continuous_multi_select = all(token in content for token in (
            "addSimilarWord('${targetWord.id}', '${word.id}', this)",
            'restoreSimilarWordResultsScroll(results, scrollTop = 0)',
            'restoreSimilarWordPickerState(hostId, targetWordId, searchValue, resultsScrollTop = 0)',
            "triggerElement.closest('#detailSimilarBlock, #cardBackSimilarBlock')",
            'resultsScrollTop: sourceResults ? sourceResults.scrollTop : 0',
            'this.restoreSimilarWordResultsScroll(results, resultsScrollTop);',
            "picker.classList.add('active')",
            'this.searchSimilarWordOptions(input, targetWordId);',
            'if (pickerState) this.restoreSimilarWordPickerState(',
        ))
        self.assert_true(similar_word_continuous_multi_select, f"[{lang_name}] 相近表达-详情与复习弹窗搜索下拉支持连续多选且保留查询和焦点", "选择首个相近词后未恢复原搜索下拉、查询内容及连续选择上下文")

        similar_search_backspace_guard = all(token in content for token in (
            'protectSimilarSearchBackspace(event, targetWordId = null, modalDraft = false)',
            "if (!event || event.key !== 'Backspace') return;",
            'event.stopPropagation();',
            "const allTextSelected = value.length > 0",
            'event.preventDefault();',
            "input.value = '';",
            'onkeydown="(window.app||window.vocabApp).protectSimilarSearchBackspace(event,',
            'onkeyup="(window.app||window.vocabApp).protectSimilarSearchBackspace(event,',
        ))
        self.assert_true(similar_search_backspace_guard, f"[{lang_name}] 相近表达-搜索框全选后 Backspace 仅清空文字并阻断弹窗关闭事件", "相近表达搜索框未拦截 Backspace 冒泡/默认导航，或全选删除后不能保持弹窗")

        # ---------------------------------------------------------------------
        # 测试点 31A: 相近表达卡片状态按钮位于星级左侧并可同步切换
        # ---------------------------------------------------------------------
        similar_word_status_control = all(token in content for token in (
            'class="similar-word-header-actions"',
            'class="similar-word-status-btn ${w.mastered',
            'data-mastered-word-id=',
            "${w.mastered ? '✅ 已掌握' : '🔄 学习中'}",
            "this.renderStarRating(w, 'similar-word-rating')",
            'syncMasteredWidgets(wordId)',
            'this.syncMasteredWidgets(id);',
        ))
        status_before_rating = content.find('class="similar-word-status-btn ${w.mastered') < content.find("this.renderStarRating(w, 'similar-word-rating')")
        self.assert_true(similar_word_status_control and status_before_rating, f"[{lang_name}] 相近表达-卡片星级左侧显示可切换的学习中/已掌握状态", "相近词卡片缺少状态按钮、未复用星级控件、状态未同步，或状态按钮没有位于星级左侧")

        mastered_status_durable_fallback = all(token in content for token in (
            'setMasteredMutationPending(wordId, pending)',
            'if (this._masteredMutationInFlight) return false;',
            'const mutationSnapshot = this.captureDirectWordMutationState();',
            "this.persistDirectWordMutationWithFallback(mutationSnapshot, '⚠️ 学习状态保存失败",
            'this.setMasteredMutationPending(id, true);',
            'this._lastMasteredMutationPromise = guardedPersistence;',
            'if (!persisted) return false;',
        ))
        self.assert_true(
            mastered_status_durable_fallback,
            f"[{lang_name}] 学习状态-列表详情复习相近表达共用双层耐久切换与失败回滚",
            "toggleMastered 缺少 localStorage/IndexedDB 双层确认、重复切换守卫或回滚后的视图同步",
        )

        detail_header_status_control = all(token in content for token in (
            'id="detailMasteredBtn" type="button"',
            'class="similar-word-status-btn detail-mastered-status-btn status-learning"',
            'id="detailRating" class="detail-star-slot"',
            "document.getElementById('detailMasteredBtn')?.addEventListener('click', (e) => {",
            'if (wordId) this.toggleMastered(wordId);',
            "const detailMasteredBtn = document.getElementById('detailMasteredBtn');",
            'detailMasteredBtn.dataset.masteredWordId = String(word.id);',
            'this.syncMasteredWidgets(word.id);',
        ))
        detail_status_before_rating = content.find('id="detailMasteredBtn"') < content.find('id="detailRating"')
        self.assert_true(detail_header_status_control and detail_status_before_rating, f"[{lang_name}] 详情弹窗-顶部星级左侧显示可直接切换的学习中/已掌握 Label", "详情标题栏缺少状态 Label、未绑定切换同步，或状态按钮没有位于星级左侧")

        # ---------------------------------------------------------------------
        # 测试点 31B: 内容说明与标题行发音备注使用完全独立的字段和交互
        # ---------------------------------------------------------------------
        user_note_views = all(token in content for token in (
            'id="detailUserNote"',
            'id="cardBackUserNote"',
            "this.renderUserNoteHtml(w, 'list')",
            "this.renderUserNoteHtml(w, 'similar')",
            "this.renderUserNoteHtml(word, 'detail')",
            "this.renderUserNoteHtml(word, 'review')",
            "const note = typeof word.userNote === 'string' ? word.userNote.trim() : '';",
            "if (!note) return '';",
            'class="user-note-display"',
            'class="user-note-text"',
            'onpointerdown="event.stopPropagation()" ontouchstart="event.stopPropagation()" onclick="event.stopPropagation()"',
        ))
        self.assert_true(user_note_views, f"[{lang_name}] 自定义说明-仅有内容时在列表、详情、复习背面与相近词卡片展示", "自定义说明缺少某个视图渲染调用、非空判断或只读展示结构")

        user_note_modal_editor = all(token in content for token in (
            '<label class="form-label" for="inputUserNote">说明</label>',
            'id="inputUserNote"',
            'maxlength="500"',
            "const userNoteInput = document.getElementById('inputUserNote');",
            "userNoteInput.value = typeof word.userNote === 'string' ? word.userNote : '';",
            "const userNote = String(draft.userNote || '').trim();",
            'userNote,',
        ))
        self.assert_true(user_note_modal_editor, f"[{lang_name}] 自定义说明-编辑弹窗说明字段支持回填、保存与清空", "编辑弹窗缺少说明字段，或 userNote 未接入新增/编辑保存流程")

        pronunciation_note_modal_editor = all(token in content for token in (
            '<label class="form-label" for="inputPronunciationNote">发音备注</label>',
            '<input type="text" id="inputPronunciationNote" class="form-input pronunciation-note-form-input" maxlength="500">',
            "const pronunciationNoteInput = document.getElementById('inputPronunciationNote');",
            "pronunciationNoteInput.value = typeof word.pronunciationNote === 'string' ? word.pronunciationNote : '';",
            "const pronunciationNote = String(draft.pronunciationNote || '').trim();",
            'pronunciationNote,',
        ))
        pronunciation_note_modal_order = (
            content.find('id="inputReading"')
            < content.find('id="inputPronunciationNote"')
            < content.find('id="inputMeaning"')
        )
        pronunciation_note_modal_safe_save = "pronunciationNote: ''," not in content
        pronunciation_note_modal_single_line = '<textarea id="inputPronunciationNote"' not in content
        self.assert_true(
            pronunciation_note_modal_editor and pronunciation_note_modal_order and pronunciation_note_modal_safe_save and pronunciation_note_modal_single_line,
            f"[{lang_name}] 发音备注-完整新增编辑弹窗使用与读音等高的单行输入并独立回填保存",
            "完整词条弹窗的发音备注不是单行输入、字段顺序不正确，或保存时仍会强制清空 pronunciationNote",
        )

        expected_required_field_ids = self.get_required_word_field_ids(filepath)
        word_form_match = re.search(r'<form id="wordForm"([^>]*)>(.*?)</form>', content, re.DOTALL)
        word_form_attributes = word_form_match.group(1) if word_form_match else ''
        word_form_markup = word_form_match.group(2) if word_form_match else ''
        editor_control_ids = [
            'inputWord', 'inputReading', 'inputPronunciationNote', 'inputMeaning',
            'inputUserNote', 'inputPartOfSpeech',
        ]
        if secondary_input_id:
            editor_control_ids.append(secondary_input_id)

        def control_has_required_attribute(control_id):
            match = re.search(
                # The POS input contains an inline arrow function (`=>`) inside
                # an attribute, so `[^>]*` would stop before its trailing
                # `required` attribute even though the HTML tag is intact.
                rf'<(?:input|textarea|select)\b[^\r\n]*\bid="{re.escape(control_id)}"[^\r\n]*>',
                word_form_markup,
                re.DOTALL,
            )
            return bool(match and re.search(r'\srequired(?:\s|=|/?>)', match.group(0)))

        required_field_groups = content.count('class="form-group required-field"') == len(expected_required_field_ids)
        required_badges = content.count('class="required-badge">必填</span>') == len(expected_required_field_ids)
        required_attributes_match_profile = all(
            control_has_required_attribute(control_id) == (control_id in expected_required_field_ids)
            for control_id in editor_control_ids
        )
        expected_required_markup = all(
            re.search(
                rf'<div[^>]*class="[^"]*\brequired-field\b[^"]*"[^>]*>\s*'
                rf'<label[^>]*for="{re.escape(control_id)}"[^>]*>[^<]*\*[^<]*'
                rf'<span class="required-badge">必填</span>',
                word_form_markup,
                re.DOTALL,
            )
            for control_id in expected_required_field_ids
        )
        optional_fields_unmarked = all(
            not re.search(
                rf'<div[^>]*class="[^"]*\brequired-field\b[^"]*"[^>]*>\s*'
                rf'<label[^>]*for="{re.escape(control_id)}"',
                word_form_markup,
                re.DOTALL,
            )
            for control_id in editor_control_ids
            if control_id not in expected_required_field_ids
        )
        required_field_styles = all(token in content for token in (
            '.required-field .form-label {',
            '.required-badge {',
            '.required-field > .form-input,',
            '.required-field .part-of-speech-input-wrapper > .form-input {',
            'border: 1px dashed rgba(251, 113, 133, 0.82);',
            '.required-field > .form-input:focus,',
            'border-style: solid;',
        ))
        if lang_code == 'work':
            add_example_start = content.find('addExamplePairRow(pair = null, focusNewRow = true) {')
            add_example_end = content.find('\n  autoResizeExamplePairInput(', add_example_start)
            add_example_source = content[add_example_start:add_example_end]
            work_all_fields_optional = (
                expected_required_field_ids == []
                and word_form_match is not None
                and required_field_groups
                and required_badges
                and required_attributes_match_profile
                and expected_required_markup
                and optional_fields_unmarked
                and 'novalidate' in word_form_attributes.split()
                and not re.search(r'\srequired(?:\s|=|/?>)', word_form_markup)
                and ' autocomplete="off" required' not in add_example_source
                and 'if (!wordText || !meaning || !partOfSpeech)' not in content
                and '请填写韩语术语、词性与释义' not in content
            )
            self.assert_true(
                work_all_fields_optional and required_field_styles,
                "[工作术语] 新增编辑弹窗-profile 声明的全部手工字段均可为空",
                "WORK 仍残留 required 属性、必填分组/胶囊、三字段保存拦截或动态例句 required；共享必填样式也不得从镜像 CSS 删除",
            )
        else:
            save_guard_preserved = (
                'if (!wordText || !meaning || !partOfSpeech)' in content
                and re.search(r"this\.showToast\('请填写(?:韩语单词|日语单词|英语单词)、词性与释义'\)", content)
            )
            self.assert_true(
                expected_required_field_ids == ['inputWord', 'inputMeaning', 'inputPartOfSpeech']
                and required_field_groups
                and required_badges
                and required_attributes_match_profile
                and expected_required_markup
                and optional_fields_unmarked
                and 'novalidate' not in word_form_attributes.split()
                and required_field_styles
                and bool(save_guard_preserved),
                f"[{lang_name}] 新增编辑弹窗-仅单词、中文释义与词性显示必填胶囊和玫红虚线框",
                "必填字段数量、分组、可见胶囊、HTML required、保存拦截或虚线/聚焦样式不完整，或可选字段被误标为必填；"
                f"required={expected_required_field_ids}, groups={required_field_groups}, badges={required_badges}, "
                f"attributes={required_attributes_match_profile}:"
                f"{[(control_id, control_has_required_attribute(control_id)) for control_id in editor_control_ids]}, "
                f"markup={expected_required_markup}, optional={optional_fields_unmarked}, "
                f"novalidate={'novalidate' in word_form_attributes.split()}, styles={required_field_styles}, guard={bool(save_guard_preserved)}",
            )

        pronunciation_note_inline_card_controls = all(token in content for token in (
            'class="word-card-pronunciation-note-add-btn"',
            'class="word-card-pronunciation-note-editor-slot"',
            'class="pronunciation-note-text pronunciation-note-edit-btn"',
            'class="pronunciation-note-delete-btn"',
            'startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId)',
            "startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId, 'replace')",
            'onpointerdown="event.stopPropagation()" onclick="(window.app||window.vocabApp).startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId)"',
            "onpointerdown=\"event.stopPropagation()\" onclick=\"(window.app||window.vocabApp).startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId, 'replace')\"",
            'onpointerdown="event.stopPropagation()" onclick="(window.app||window.vocabApp).deleteWordCardPronunciationNote(event, this.dataset.pronunciationNoteWordId)"',
            'saveWordCardPronunciationNote(input, wordId)',
            'deleteWordCardPronunciationNote(event, wordId)',
            "const note = typeof word.pronunciationNote === 'string' ? word.pronunciationNote.trim() : '';",
            'renderPronunciationNoteHtml(word)',
            "const input = document.createElement('textarea');",
            "input.maxLength = 500;",
            "input.value = editMode === 'replace' ? String(word.pronunciationNote || '').trim() : '';",
            "input.dataset.noteEditMode = editMode;",
            "if (inputEvent.key === 'Enter')",
            "inputEvent.key === 'Escape'",
            "input.addEventListener('blur'",
            "const nextNote = (editMode === 'replace'",
            '? enteredNote',
            ": `${previousNote}${previousNote ? '\\n' : ''}${enteredNote}`).slice(0, 500).trim();",
            "this.showToast('✅ 发音备注已保存')",
            "this.showToast('✅ 发音备注已删除')",
            '.word-pronunciation-row.pronunciation-note-editor-open {',
            'flex-wrap: nowrap;',
            'align-items: flex-end;',
            'width: 15px;',
            'height: 15px;',
            'color: #f6a96b;',
            'color: rgba(246, 169, 107, 0.72);',
            "if (typeof event.stopImmediatePropagation === 'function') event.stopImmediatePropagation();",
        )) and all(token not in content for token in (
            'onpointerdown="(window.app||window.vocabApp).startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId)"',
            "onpointerdown=\"(window.app||window.vocabApp).startWordCardPronunciationNoteEdit(event, this.dataset.pronunciationNoteWordId, 'replace')\"",
            'onpointerdown="(window.app||window.vocabApp).deleteWordCardPronunciationNote',
            'prompt(',
            'input.placeholder =',
            'class="user-note-delete-btn"',
        ))
        self.assert_true(pronunciation_note_inline_card_controls, f"[{lang_name}] 发音备注-小加号空白追加、点击文字回填编辑及末尾小叉删除", "列表卡片缺少独立 pronunciationNote、15px 美化＋、同排空白追加、已有文字回填替换、Esc 取消或发音备注末尾×删除")

        list_controls_pos = content.find("this.renderPronunciationNoteControlsHtml(w, 'list')")
        list_pronunciation_row_start = content.rfind('<div class="word-pronunciation-row">', 0, list_controls_pos)
        list_pronunciation_row_end = content.find('</div>', list_controls_pos)
        list_header_start = content.rfind('<div class="word-header">', 0, list_pronunciation_row_start)
        list_header_end = content.rfind('</div>', 0, list_pronunciation_row_start)
        list_title_start = content.find('<div class="word-title-group">', list_header_start, list_pronunciation_row_start)
        list_actions_start = content.find('<div class="word-header-actions">', list_header_start, list_pronunciation_row_start)
        list_reading_pos = content.find('${w.reading ? `<span class="word-reading">', list_pronunciation_row_start, list_pronunciation_row_end)
        list_meaning_pos = content.find('<div class="word-meaning">', list_pronunciation_row_end)
        secondary_badge_stays_in_title = True
        if secondary_field:
            title_badge_class = profile["secondary_badges"][0]
            secondary_badge_pos = content.find(
                f'${{w.{secondary_field} ? `<span class="{title_badge_class}">',
                list_title_start,
                list_pronunciation_row_start,
            )
            secondary_badge_stays_in_title = list_title_start < secondary_badge_pos < list_actions_start
        list_pronunciation_dedicated_row = (
            list_header_start >= 0
            and list_header_start < list_title_start < list_actions_start < list_header_end < list_pronunciation_row_start
            and list_pronunciation_row_start < list_reading_pos < list_controls_pos < list_pronunciation_row_end < list_meaning_pos
            and secondary_badge_stays_in_title
            and bool(re.search(r'\.word-pronunciation-row\s*\{[^}]*gap:\s*8px;[^}]*width:\s*100%;[^}]*margin-bottom:\s*6px;', content, re.S))
            and bool(re.search(r'\.word-card-pronunciation-note-add-btn\s*\{[^}]*margin-left:\s*0;', content, re.S))
        )
        self.assert_true(
            list_pronunciation_dedicated_row,
            f"[{lang_name}] 发音备注-列表读音与黄色备注位于标题下方独立整宽第二排",
            "列表卡片仍把读音或发音备注挤在单词标题/状态星级同一排，或第二排未横跨正文全宽",
        )

        pronunciation_display_css_start = content.find('.pronunciation-note-display {')
        pronunciation_display_css_end = content.find('.pronunciation-note-edit-btn {', pronunciation_display_css_start)
        pronunciation_display_css = content[pronunciation_display_css_start:pronunciation_display_css_end] if pronunciation_display_css_start >= 0 and pronunciation_display_css_end > pronunciation_display_css_start else ''
        pronunciation_note_flexible_width = all(token in pronunciation_display_css for token in (
            'flex: 1 1 0;',
            'max-width: 100%;',
            'overflow: hidden;',
            'flex: 0 1 auto;',
            'max-width: none;',
            'text-overflow: ellipsis;',
        )) and 'max-width: 132px;' not in pronunciation_display_css and 'max-width: 112px;' not in pronunciation_display_css
        self.assert_true(pronunciation_note_flexible_width, f"[{lang_name}] 发音备注-黄色文字使用状态操作区左侧全部剩余宽度", "发音备注仍有 112/132px 固定宽度上限，或缺少弹性收缩与真实空间不足时的省略保护")

        pronunciation_editor_css_start = content.find('.word-card-pronunciation-note-editor-slot {')
        pronunciation_editor_css_end = content.find('.pronunciation-note-display {', pronunciation_editor_css_start)
        pronunciation_editor_css = content[pronunciation_editor_css_start:pronunciation_editor_css_end] if pronunciation_editor_css_start >= 0 and pronunciation_editor_css_end > pronunciation_editor_css_start else ''
        pronunciation_editor_adaptive_layout = all(token in pronunciation_editor_css for token in (
            'flex: 1 1 0;',
            'max-width: none;',
            'min-height: 22px;',
            'overflow: hidden;',
            'white-space: pre-wrap;',
            'overflow-wrap: anywhere;',
            'scrollbar-width: none;',
            '.word-card-pronunciation-note-inline-input::-webkit-scrollbar { display: none; }',
        )) and all(token in content for token in (
            'resizeWordCardPronunciationNoteInput(input)',
            "sourceControl?.closest('.word-pronunciation-row, .detail-pronunciation-note-controls')",
            "input.wrap = 'soft';",
            "input.style.height = '22px';",
            "const borderHeight = computedStyle",
            "input.style.height = `${Math.max(22, Math.ceil((input.scrollHeight || 0) + borderHeight))}px`;",
            "input.addEventListener('input', () => this.resizeWordCardPronunciationNoteInput(input));",
        )) and 'max-width: 145px;' not in pronunciation_editor_css and 'overflow-x: auto;' not in pronunciation_editor_css and "input.wrap = 'off';" not in content
        self.assert_true(
            pronunciation_editor_adaptive_layout,
            f"[{lang_name}] 发音备注编辑框-在独立发音排内弹性延伸、自动换行增高且无滚动条",
            "发音备注原位编辑框仍有固定宽度上限、可见滚动条，或缺少按内容自动增高逻辑",
        )

        pronunciation_note_inline_persistence = all(token in content for token in (
            "word.pronunciationNote = nextNote;",
            "word.userEditedAt = editTime;",
            "word.updatedAt = editTime;",
            "async startWordCardPronunciationNoteEdit(event, wordId, mode = 'append')",
            "async saveWordCardPronunciationNote(input, wordId)",
            "async deleteWordCardPronunciationNote(event, wordId)",
            "let persisted = this.saveData({ reportFailure: false });",
            "persisted = await this.confirmLastSaveDataDurableFallback();",
            "if (!persisted) {",
            "delete input.dataset.committed;",
            "浏览器的 localStorage 与 IndexedDB 均未能持久保存",
            "this.refreshWordCardPronunciationNote(word.id);",
            "'userNote', 'pronunciationNote'",
        ))
        save_start = content.find('saveWordCardPronunciationNote(input, wordId)')
        save_end = content.find('deleteWordCardPronunciationNote(event, wordId)', save_start)
        pronunciation_save_body = content[save_start:save_end] if save_start >= 0 and save_end > save_start else ''
        pronunciation_note_field_isolation = 'word.userNote' not in pronunciation_save_body and 'refreshUserNoteReadOnlyViews' not in pronunciation_save_body
        self.assert_true(pronunciation_note_inline_persistence and pronunciation_note_field_isolation, f"[{lang_name}] 发音备注-独立字段双层耐久持久化与逐字段云同步", "发音备注未等待 localStorage/IndexedDB 任一层确认、未完整回滚草稿与待办、未登记云同步字段，或错误读写了 userNote")

        pronunciation_note_automatic_tag = all(token in content for token in (
            "const pronunciationTag = '发音';",
            "pronunciationNoteInput.oninput = () => this.syncModalPronunciationNoteTag();",
            'syncModalPronunciationNoteTag() {',
            "const added = Boolean(String(pronunciationNoteInput.value || '').trim()) && !tags.includes(pronunciationTag);",
            "this.editingModalTags.push('发音');",
            'ensurePronunciationNoteTag(word) {',
            'backfillPronunciationNoteTags(words = this.words, options = {}) {',
            "word.tags.includes('发音')",
            "word.fieldUpdatedAt.tags = migrationTime;",
            "fieldsById[id] = ['tags'];",
            "this.ensurePronunciationNoteTag(word);",
            "this.refreshPronunciationNoteTagViews(word.id);",
            "this.backfillPronunciationNoteTags(this.words, { trackCloud: true })",
            "this.backfillPronunciationNoteTags(this.words, { trackCloud: false, touchMetadata: false })",
        ))
        delete_pronunciation_start = content.find('deleteWordCardPronunciationNote(event, wordId)')
        delete_pronunciation_end = content.find('refreshWordCardPronunciationNote(wordId)', delete_pronunciation_start)
        delete_pronunciation_body = content[delete_pronunciation_start:delete_pronunciation_end] if delete_pronunciation_start >= 0 and delete_pronunciation_end > delete_pronunciation_start else ''
        pronunciation_tag_survives_note_delete = 'word.tags =' not in delete_pronunciation_body and '.filter(tag =>' not in delete_pronunciation_body
        self.assert_true(pronunciation_note_automatic_tag and pronunciation_tag_survives_note_delete, f"[{lang_name}] 发音备注-编辑弹窗即时预览并持久化补齐发音 Tag，删除备注后保留", "编辑弹窗输入未即时刷新发音 Tag 草稿、新旧发音备注未自动去重补齐、未登记 tags 云同步字段，或删除备注时错误移除了自动 Tag")

        detail_pronunciation_note_controls = all(token in content for token in (
            'id="detailPronunciationNoteControls" class="detail-pronunciation-note-controls"',
            "this.renderPronunciationNoteControlsHtml(w, 'list')",
            "detailPronunciationNoteControls.innerHTML = this.renderPronunciationNoteControlsHtml(word, 'detail');",
            "sourceControl?.closest('.word-pronunciation-row, .detail-pronunciation-note-controls')",
            "const detailControls = document.getElementById('detailPronunciationNoteControls');",
            "detailControls.innerHTML = this.renderPronunciationNoteControlsHtml(word, 'detail');",
            '.detail-pronunciation-note-controls.pronunciation-note-editor-open .pronunciation-note-display',
        ))
        detail_reading_pos = content.find('id="detailReading"')
        detail_note_pos = content.find('id="detailPronunciationNoteControls"')
        detail_note_immediately_after_reading = detail_reading_pos >= 0 and detail_note_pos > detail_reading_pos
        self.assert_true(detail_pronunciation_note_controls and detail_note_immediately_after_reading, f"[{lang_name}] 发音备注-详情标题读音后支持新建编辑删除并与列表即时同步", "详情标题缺少发音备注组件、没有紧邻读音、未复用同一交互，或保存后未同步刷新列表与详情")

        detail_pronunciation_add_button_clearance = (
            bool(re.search(
                r'\.detail-pronunciation-row\s*\{[^}]*gap:\s*8px;',
                content,
                re.S,
            ))
            and bool(re.search(
                r'\.detail-pronunciation-note-controls\s*>\s*\.word-card-pronunciation-note-add-btn\s*\{[^}]*margin-left:\s*0;',
                content,
                re.S,
            ))
        )
        self.assert_true(
            detail_pronunciation_add_button_clearance,
            f"[{lang_name}] 发音备注-详情加号取消负偏移并与读音保留8px间隔",
            "详情发音备注加号仍继承列表负左边距，可能与左侧读音产生遮挡或粘连",
        )

        detail_title_start = content.find('<div class="detail-title-group">')
        detail_title_end = content.find('</div>', detail_title_start)
        detail_title_html = content[detail_title_start:detail_title_end] if detail_title_start >= 0 and detail_title_end > detail_title_start else ''
        detail_row_start = content.find('<div class="detail-pronunciation-row">')
        detail_row_end = content.find('</div>', detail_row_start)
        detail_row_html = content[detail_row_start:detail_row_end] if detail_row_start >= 0 and detail_row_end > detail_row_start else ''
        detail_meaning_pos = content.find('id="detailMeaning"')
        detail_pronunciation_second_row = (
            'id="detailWord"' in detail_title_html
            and 'id="detailReading"' not in detail_title_html
            and 'id="detailReading"' in detail_row_html
            and 'id="detailPronunciationNoteControls"' in detail_row_html
            and detail_row_html.find('id="detailReading"') < detail_row_html.find('id="detailPronunciationNoteControls"')
            and detail_row_start < detail_meaning_pos
        )
        detail_header_grid = bool(re.search(
            r'\.detail-sheet\s+\.modal-header\s*\{[^}]*display:\s*grid;[^}]*grid-template-columns:\s*minmax\(0,\s*1fr\)\s+auto;',
            content,
            re.S,
        ))
        detail_row_full_width = bool(re.search(
            r'\.detail-pronunciation-row\s*\{[^}]*grid-column:\s*1\s*/\s*-1;[^}]*display:\s*flex;[^}]*width:\s*100%;[^}]*min-width:\s*0;',
            content,
            re.S,
        ))
        self.assert_true(
            detail_pronunciation_second_row and detail_header_grid and detail_row_full_width,
            f"[{lang_name}] 发音备注-详情读音与黄色备注位于词性上方的独立整宽第二行",
            "详情读音或发音备注仍挤在标题第一行、没有位于词性释义之前，或独立行没有横跨弹窗可用宽度",
        )

        detail_summary_pos = content.find('<div class="detail-summary">')
        detail_scroll_pos = content.find('<div class="detail-scroll-content">')
        detail_examples_pos = content.find('id="detailExamplesList"')
        detail_similar_pos = content.find('id="detailSimilarBlock"')
        detail_fixed_summary_scroll_contract = (
            detail_summary_pos >= 0
            and detail_summary_pos < detail_meaning_pos < content.find('id="detailUserNote"') < content.find('id="detailTags"')
            and detail_scroll_pos > content.find('id="detailTags"')
            and detail_scroll_pos < detail_examples_pos < detail_similar_pos
            and bool(re.search(
                r'\.detail-body\s*\{(?=[^}]*overflow:\s*hidden;)(?=[^}]*flex:\s*1\s+1\s+0;)(?=[^}]*min-height:\s*0;)[^}]*\}',
                content,
                re.S,
            ))
            and bool(re.search(
                r'\.detail-scroll-content\s*\{(?=[^}]*overflow-y:\s*auto;)(?=[^}]*flex:\s*1\s+1\s+0;)(?=[^}]*min-height:\s*0;)[^}]*\}',
                content,
                re.S,
            ))
            and bool(re.search(r'\.modal-sheet\.detail-sheet\s*\{[^}]*overflow:\s*hidden;', content, re.S))
            and "this.resetModalScrollToTop(modalEl, '.detail-scroll-content')" in content
            and "closest('.detail-scroll-content, .card-face-back, .modal-sheet')" in content
        )
        self.assert_true(
            detail_fixed_summary_scroll_contract,
            f"[{lang_name}] 详情弹窗滚动区-词性、内容备注与Tag固定，滑动条从例句开始",
            "详情顶部摘要未与例句/相近表达滚动区分离，外层仍可滚动，或置顶与拖拽仍操作旧容器",
        )

        detail_modal_compact_top_clearance = (
            bool(re.search(
                r'\.detail-sheet\s*\{(?=[^}]*max-height:\s*92vh;)(?=[^}]*max-height:\s*92dvh;)[^}]*\}',
                content,
                re.S,
            ))
            and bool(re.search(
                r'\.modal-sheet\.detail-sheet\s*\{(?=[^}]*height:\s*92vh;)(?=[^}]*height:\s*92dvh;)(?=[^}]*max-height:\s*92vh;)(?=[^}]*max-height:\s*92dvh;)[^}]*\}',
                content,
                re.S,
            ))
        )
        self.assert_true(
            detail_modal_compact_top_clearance,
            f"[{lang_name}] 详情弹窗高度-92dvh扩大可视区并减少顶部空白",
            "详情弹窗没有同时提供92vh兼容回退与92dvh动态视口高度，顶部仍可能浪费过多空间",
        )

        detail_visible_content_left_aligned = bool(re.search(
            r'\.detail-meaning\s*\{(?=[^}]*background:\s*transparent;)(?=[^}]*padding:\s*6px\s+0;)(?=[^}]*border-radius:\s*0;)(?=[^}]*border-left:\s*0;)[^}]*\}',
            content,
            re.S,
        ))
        self.assert_true(
            detail_visible_content_left_aligned,
            f"[{lang_name}] 详情弹窗排版-标题、读音、词性标签与内容说明统一左对齐",
            "详情词性释义行仍有背景卡片、左侧强调边或额外左内边距，导致正文可见内容缩进不一致",
        )

        detail_history_pronunciation_alignment = all(token in content for token in (
            '.detail-modal-header.detail-history-visible .detail-pronunciation-row {',
            'padding-left: 48px;',
            'const hasDetailHistory = this.detailModalHistory.length > 0;',
            "detailModalHeader.classList.toggle('detail-history-visible', hasDetailHistory)",
            "detailModalHeader.classList.remove('detail-history-visible')",
        ))
        self.assert_true(
            detail_history_pronunciation_alignment,
            f"[{lang_name}] 详情弹窗排版-显示返回箭头时发音行同步对齐词条左边线",
            "详情弹窗缺少返回历史状态类、48px 返回按钮槽位缩进，或关闭时未恢复常规对齐",
        )

        user_note_style = all(token in content for token in (
            '.user-note-row,\n.user-note-display,\n.user-note-text {',
            '.user-note-display {',
            '.user-note-text {',
            '.user-note-text::before { content: "【"; }',
            '.user-note-text::after { content: "】"; }',
            '.detail-user-note-slot:empty,',
            '.review-user-note-slot:empty {',
            'display: none;',
            'background: transparent;',
            'padding: 0;',
            'border: 0;',
            'font-size: 12px;',
            'user-select: text;',
            '-webkit-user-select: text;',
            '-webkit-touch-callout: default;',
            'cursor: text;',
        ))
        self.assert_true(user_note_style, f"[{lang_name}] 自定义说明-无背景中括号小字展示且空内容完全隐藏不占位", "自定义说明缺少紧凑纯文本样式，或详情/复习空插槽没有自适应隐藏")

        user_note_renderer_match = re.search(
            r"renderUserNoteHtml\(word, context = 'card'\)\s*\{(.*?)\n\s*renderPronunciationNoteHtml\(",
            content,
            re.S,
        )
        user_note_selection_contract = all(token in content for token in (
            "renderUserNoteHtml(word, context = 'card')",
            'onpointerdown="event.stopPropagation()"',
            'ontouchstart="event.stopPropagation()"',
            'onclick="event.stopPropagation()"',
        )) and bool(user_note_renderer_match) and 'preventDefault' not in user_note_renderer_match.group(1)
        self.assert_true(
            user_note_selection_contract,
            f"[{lang_name}] 自定义说明-四视图允许选择且隔离父卡片指针触屏点击",
            "说明共享模板缺少 pointer/touch/click 冒泡隔离，或错误取消了浏览器默认文本选择",
        )

        user_note_spacing_hierarchy = all(token in content for token in (
            'margin: 0 0 3px;',
            '.word-card > .word-meaning + .user-note-row {',
            'margin-top: 8px;',
            '.word-card > .user-note-row + .word-example-preview {',
            'margin-top: 10px;',
            'padding-top: 8px;',
            '.similar-word-chip .user-note-row + .similar-word-example {',
            'margin-top: 0 !important;',
            '.detail-sheet .modal-header {',
            '.detail-summary {',
            '.detail-scroll-content {',
            'padding: 0 0 8px;',
            'gap: 6px;',
        ))
        self.assert_true(user_note_spacing_hierarchy, f"[{lang_name}] 自定义说明-列表内容间距舒展且详情与相近词保持紧凑", "列表释义、说明、例句缺少清晰层级，或详情与相近词间距发生回归")

        user_note_readable_color = bool(re.search(
            r'\.user-note-text\s*\{[^}]*color:\s*var\(--text-secondary\);',
            content,
            re.S,
        ))
        self.assert_true(user_note_readable_color, f"[{lang_name}] 自定义说明-文字颜色与中文释义使用同一灰色", "自定义说明仍使用过暗的 text-muted，阅读对比度不足")

        # ---------------------------------------------------------------------
        # 测试点 31C: 编辑弹窗例句数量无限制且每一行均可自由删除
        # ---------------------------------------------------------------------
        example_pair_editor = all(token in content for token in (
            'id="examplePairsEditor"',
            'class="example-pair-columns"',
            'example-source-input',
            'example-translation-input',
            'fillExamplePairsEditor(word = null)',
            'collectExamplePairsFromEditor()',
            'id="addExamplePairBtn"',
            'addExamplePairRow(pair = null, focusNewRow = true)',
            'removeExamplePairRow(button)',
            'renumberExamplePairRows()',
            'const rowCount = parsedExamples.length',
            'removeExamplePairRow(button)',
        )) and all(token not in content for token in (
            'Math.max(3, parsedExamples.length)',
            'rows.length <= 3',
            'rows.indexOf(row) < 3',
            'const requiredRow = index < 3',
            '.example-pair-remove-btn.is-required-row',
        )) and '.slice(0, 3)' not in content
        self.assert_true(example_pair_editor, f"[{lang_name}] 编辑弹窗-例句数量不限且任意一行均可自由删除至零条", "编辑弹窗仍存在最低三条限制、受保护删除行或缺少动态增删与全量回填")

        legacy_example_inputs_removed = all(token not in content for token in (
            'id="inputExample"',
            'id="inputExampleTrans"',
            "document.getElementById('inputExample')",
            "document.getElementById('inputExampleTrans')",
        ))
        self.assert_true(legacy_example_inputs_removed, f"[{lang_name}] 编辑弹窗-旧原句大文本框与独立翻译框已完全移除", "旧 inputExample/inputExampleTrans 控件或读写逻辑仍残留，可能与三行编辑器冲突")

        shared_example_pair_persistence = all(token in content for token in (
            'const collectedExamplePairs = Array.isArray(draft.examplePairs)',
            'const examples = examplePairs.map(pair => ({ example: pair.example, trans: pair.trans }))',
            "const example = examples.map(pair => pair.example).join('\\n')",
            "const exampleTrans = examples.map(pair => pair.trans).join('\\n')",
        )) and 'examplePairs.length < 3' not in content
        if lang_code == 'work':
            example_pair_persistence = shared_example_pair_persistence and all(token in content for token in (
                'const examplePairs = collectedExamplePairs.filter(pair => pair.example || pair.trans)',
                "return example || trans ? `${example}\\n${trans}` : '';",
                'return { targetId, excelRow: item.excelRow, values, hasStableId: Boolean(stableId) };',
            )) and all(token not in content for token in (
                'collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))',
                'const examplePairs = collectedExamplePairs.filter(pair => pair.example && pair.trans)',
                '每条例句都需要同时填写韩语原句与中文翻译',
            ))
            self.assert_true(
                example_pair_persistence,
                "[工作术语] 编辑弹窗-零条、源侧单边与译侧单边例句均按位置完整持久化",
                "WORK 仍拒绝或丢弃单侧手工例句，或 Excel 两位置行未保留空侧",
            )
        else:
            example_pair_persistence = shared_example_pair_persistence and all(token in content for token in (
                'collectedExamplePairs.some(pair => Boolean(pair.example) !== Boolean(pair.trans))',
                'const examplePairs = collectedExamplePairs.filter(pair => pair.example && pair.trans)',
            ))
            self.assert_true(
                example_pair_persistence,
                f"[{lang_name}] 编辑弹窗-零条例句可保存且非空例句仍成对校验并完整持久化",
                "保存逻辑仍强制最低三组，或未正确过滤全空行、校验半填写行及同步例句字段",
            )

        example_pair_layout = all(token in content for token in (
            '.example-pairs-editor {',
            '.example-pair-row {',
            'grid-template-columns: 28px minmax(0, 1fr) minmax(0, 1fr) 28px;',
            '.example-pair-input {',
            '.example-pair-remove-btn {',
            '.add-example-pair-btn {',
        ))
        self.assert_true(example_pair_layout, f"[{lang_name}] 编辑弹窗-动态例句双等分布局及添加删除控件完整", "例句双栏缺少稳定等分网格、动态按钮样式或手机端适配")

        example_pair_full_wrap = all(token in content for token in (
            '<textarea class="form-input example-pair-input example-source-input" rows="1"',
            '<textarea class="form-input example-pair-input example-translation-input" rows="1"',
            'overflow-y: hidden;',
            'white-space: pre-wrap;',
            'overflow-wrap: anywhere;',
            'autoResizeExamplePairInput(input)',
            'resizeAllExamplePairInputs()',
            "input.addEventListener('input', () => {",
            "this.autoResizeExamplePairInput(input);",
            "requestAnimationFrame(() => this.resizeAllExamplePairInputs())",
        ))
        self.assert_true(example_pair_full_wrap, f"[{lang_name}] 编辑弹窗-长例句与译文自动换行增高并完整显示", "例句编辑控件仍为单行输入框，或缺少按内容自动增高与完整换行防护")

        # ---------------------------------------------------------------------
        # 测试点 31D: 详情、复习与编辑区例句支持鼠标/触屏拖动排序并持久化
        # ---------------------------------------------------------------------
        example_drag_sort = all(token in content for token in (
            '.example-drag-handle {',
            'touch-action: none;',
            "startExampleSort(event, mode)",
            'moveExampleSort(event)',
            'finishExampleSort(event = null)',
            'handleExampleSortKey(event, mode)',
            'persistDisplayedExampleOrder(mode)',
            "window.addEventListener('pointermove', moveHandler, { passive: false })",
            "window.addEventListener('pointerup', endHandler)",
            "startExampleSort(event, 'editor')",
            "startExampleSort(event, 'detail')",
            "startExampleSort(event, 'review')",
            'word.examples = ordered.map(pair => ({ example: pair.example, trans: pair.trans }))',
            "word.example = ordered.map(pair => pair.example).join('\\n')",
            "word.exampleTrans = ordered.map(pair => pair.trans).join('\\n')",
        ))
        self.assert_true(example_drag_sort, f"[{lang_name}] 例句排序-详情/复习展示与编辑区均支持鼠标触屏拖动及持久化", "例句三视图缺少拖动手柄、Pointer Events、键盘兜底或完整顺序持久化")

        # ---------------------------------------------------------------------
        # 测试点 32: 复习出卡顺序严格四项，移除相近表达聚类入口
        # ---------------------------------------------------------------------
        review_order_options = all(token in content for token in (
            '<option value="createdDesc" selected>从近到远</option>',
            '<option value="createdAsc">从远到近</option>',
            '<option value="desc">五星到一星</option>',
            '<option value="asc">一星到五星</option>',
        )) and content.count('<select id="reviewRatingSortSelect"') == 1
        self.assert_true(review_order_options, f"[{lang_name}] 复习出卡顺序-近远与星级四项完整且静态默认明确", "复习出卡下拉框未严格提供四项顺序，或 createdDesc 未显式标记 selected")

        review_order_similarity_removed = '<option value="default">相近表达</option>' not in content
        self.assert_true(review_order_similarity_removed, f"[{lang_name}] 复习出卡顺序-移除相近表达选项", "复习出卡下拉框仍残留相近表达选项")

        review_order_default = "this.reviewRatingSort = 'createdDesc'" in content
        self.assert_true(review_order_default, f"[{lang_name}] 复习出卡顺序-默认从近到远", "reviewRatingSort 未默认初始化为 createdDesc")

        review_order_guard = ("allowedSorts = ['createdDesc', 'createdAsc', 'desc', 'asc']" in content
            and "allowedSorts.includes(value) ? value : 'createdDesc'" in content)
        self.assert_true(review_order_guard, f"[{lang_name}] 复习出卡顺序-四值合法护栏", "onReviewRatingSortChange 缺少四值白名单或非法值未回落到从近到远")

        review_order_dispatch = all(token in content for token in (
            "this.reviewRatingSort === 'createdAsc' || this.reviewRatingSort === 'createdDesc'",
            'this.sortWordsByCreatedAt(this.reviewList, this.reviewRatingSort)',
            'this.sortWordsByRating(this.reviewList, this.reviewRatingSort)',
        ))
        self.assert_true(review_order_dispatch, f"[{lang_name}] 复习出卡顺序-时间与星级排序正确分发", "startReviewSession 未按近远或星级方向调用对应排序方法")

        review_session_block = content[content.find('  startReviewSession() {'):content.find('  renderCurrentCard() {')]
        review_similarity_disabled = 'clusterBySimilarity' not in review_session_block
        self.assert_true(review_similarity_disabled, f"[{lang_name}] 复习出卡顺序-不再执行相似表达聚类", "startReviewSession 仍在调用相近表达聚类算法")

        # ---------------------------------------------------------------------
        # 测试点 32A: 今日到期队列、主动回忆、自定义范围与错词回炉
        # ---------------------------------------------------------------------
        review_training_dom = all(token in content for token in (
            'id="reviewSessionSetup"', 'id="startTodayReviewBtn"', 'id="startCustomReviewBtn"',
            'id="reviewQuestionModeSelect"', 'id="reviewScopeSelect"', 'id="reviewTagSelect"',
            'id="reviewPartOfSpeechSelect"', 'id="reviewRatingSelect"', 'id="reviewCountSelect"',
            'id="reviewAnswerInput"', 'id="reviewAnswerSubmitBtn"', 'id="btnReviewHard"', 'id="btnReviewEasy"',
        ))
        self.assert_true(review_training_dom, f"[{lang_name}] 复习训练-今日/自由双入口、组合筛选、输入与四级反馈 DOM 完整", "复习训练设置、输入区或四级反馈按钮缺失")

        review_question_modes = all(token in content for token in (
            '<option value="mixed" selected>题型：混合</option>',
            '<option value="recognition">题型：翻卡</option>',
            '<option value="meaning-input">题型：看释义写词</option>',
            '<option value="example-cloze">题型：例句填空</option>',
            "const mixedModes = ['recognition', 'meaning-input', 'example-cloze']",
        )) and all(token not in content for token in (
            '<option value="dictation">',
            "this.reviewCurrentQuestionMode === 'dictation'",
            '听音写词',
        ))
        self.assert_true(review_question_modes, f"[{lang_name}] 主动回忆-翻卡、释义写词、例句填空与混合四种题型且无听音写词", "四种题型选项、混合轮换或听音写词移除不完整")

        review_srs_contract = all(token in content for token in (
            'getNormalizedSrsState(word)', 'getTodayReviewWords(now = Date.now())', 'unscheduled.push(word)',
            '.slice(0, 10)',
            'word.srs = { nextReviewAt, lastReviewedAt: now, intervalDays, ease, repetitions, lapseCount, correctStreak, lastResult: grade }',
            'word.fieldUpdatedAt.srs = now', "grade === 'again' ? now + 10 * 60000",
            'await this.confirmLastSaveDataDurableFallback()',
        ))
        self.assert_true(review_srs_contract, f"[{lang_name}] 今日复习-SRS 到期排序、新词上限、四级调度及双层耐久保存", "SRS 字段、到期队列、新词上限或持久化回退不完整")

        review_grade_status_mapping = all(token in content for token in (
            "if (grade === 'again' || grade === 'hard') word.mastered = false;",
            "if (grade === 'easy') word.mastered = true;",
        )) and "grade === 'easy' && correctStreak" not in content
        self.assert_true(review_grade_status_mapping, f"[{lang_name}] 四级反馈-单次熟练立即已掌握且其余状态映射固定", "熟练仍有连续正确次数门槛，或忘记/模糊未立即回到学习中")

        review_custom_scope = all(token in content for token in (
            '<option value="learning" selected>范围：学习中</option>', '<option value="all">范围：全部</option>',
            '<option value="mastered">范围：已掌握</option>', '<option value="easy-forget">范围：易忘</option>',
            '<option value="last-wrong">范围：上次答错</option>', '<option value="recent">范围：近30天新增</option>',
            "selectedRating !== '' && this.normalizeRating(word.rating) !== Number(selectedRating)",
            "countValue === 'all' ? result.length",
        ))
        self.assert_true(review_custom_scope, f"[{lang_name}] 自由复习-状态、Tag、词性、星级和数量组合筛选", "自由复习范围或组合筛选逻辑缺失")

        review_cloze_safety = all(token in content for token in (
            'getReviewCloze(word)', 'const index = source.indexOf(target);',
            "if (mode === 'example-cloze' && !this.getReviewCloze(word)) mode = 'meaning-input';",
            "prompt: `${source.slice(0, index)}＿＿＿${source.slice(index + target.length)}`",
        ))
        self.assert_true(review_cloze_safety, f"[{lang_name}] 例句填空-只遮盖现存精确词形且缺失时回退释义写词", "例句填空可能猜测活用形、修改例句或缺少安全回退")

        review_retry_loop = all(token in content for token in (
            'scheduleReviewRetry(word)', 'if (retryCount >= 2) return false;',
            'this.currentReviewIndex + 4', "grade === 'again' || grade === 'hard'",
            'this.reviewRetryTotal += 1;',
        ))
        self.assert_true(review_retry_loop, f"[{lang_name}] 错词循环-约三张后回炉且每词每轮最多两次", "错词回炉位置、低等级触发或次数上限不完整")

        # ---------------------------------------------------------------------
        # 测试点 33: 分页工具条位于独立滚动列表之外并保持紧凑固定
        # ---------------------------------------------------------------------
        fixed_pagination_footer = all(token in content for token in (
            '.pagination-bar {',
            'word-list-inline-pagination',
            'id="paginationBar"',
            'flex-shrink: 0 !important;',
            'height: 36px !important;',
        ))
        self.assert_true(fixed_pagination_footer, f"[{lang_name}] 结构-分页栏为滚动列表外的 36px 固定页脚", "分页栏缺少独立固定布局、flex 防压缩或 36px 紧凑高度")

        # ---------------------------------------------------------------------
        # 测试点 34: 详情弹窗相近表达跳转历史栈与返回上一词条 API 防护 (Detail Modal Navigation Stack & goBackDetailModal)
        # ---------------------------------------------------------------------
        modal_history_stack = 'detailModalHistory' in content and 'goBackDetailModal(' in content and ('id="detailNavBackBar"' in content or 'id="detailBackBtn"' in content or 'goBackDetailModal' in content)
        self.assert_true(modal_history_stack, f"[{lang_name}] 交互-详情弹窗相近表达跳转历史栈 detailModalHistory 与 goBackDetailModal 返回上级按钮防护", "缺少 detailModalHistory 历史栈数组或 goBackDetailModal 方法")

        # ---------------------------------------------------------------------
        # 测试点 34A: 相近表达切换到新词条时详情正文必须自动回到顶部
        # ---------------------------------------------------------------------
        detail_navigation_scroll_reset = all(token in content for token in (
            'shouldResetDetailScroll',
            "this.resetModalScrollToTop(modalEl, '.detail-scroll-content')",
            'resetModalScrollToTop(modal, scrollSelector',
            'target.scrollTop = 0',
        ))
        self.assert_true(detail_navigation_scroll_reset, f"[{lang_name}] 交互-详情弹窗点击相近表达或返回上一词条后正文自动置顶", "showDetailModal 切换词条后未把复用的 .detail-scroll-content 滚动位置重置为顶部")

        # ---------------------------------------------------------------------
        # 测试点 34B: 所有可滚动弹窗每次重新打开均从顶部开始
        # ---------------------------------------------------------------------
        reusable_modal_scroll_reset = all(token in content for token in (
            "resetModalScrollToTop(modal, scrollSelector = '.modal-sheet')",
            'const scrollTargets = Array.from(modal.querySelectorAll(scrollSelector));',
            'target.scrollTop = 0;',
            'target.scrollLeft = 0;',
            'requestAnimationFrame(resetScroll);',
            "this.resetModalScrollToTop(modal);",
            "this.resetModalScrollToTop(modal, '[data-modal-scroll]');",
        ))
        self.assert_true(reusable_modal_scroll_reset, f"[{lang_name}] 交互-新增、编辑、详情与云登录弹窗重复打开时强制回到顶部", "可复用弹窗缺少统一双帧置顶方法，关闭后再次打开仍可能停留在上次底部位置")

        # ---------------------------------------------------------------------
        # 测试点 35: 详情弹窗添加/删除标签实时刷新防护 (Detail Modal Inline Tag Refresh)
        # ---------------------------------------------------------------------
        modal_tag_refresh = "const detailModal = document.getElementById('detailModal');" in content and "this.showDetailModal(wordId, true);" in content
        self.assert_true(modal_tag_refresh, f"[{lang_name}] 交互-详情弹窗添加与删除标签 detailModal 原地刷新与 showDetailModal 视图更新防护", "缺少 detailModal 判断或 showDetailModal(wordId, true) 刷新逻辑")

        # ---------------------------------------------------------------------
        # 测试点 36: 详情弹窗极简返回图标按钮 #detailBackBtn 显隐切换防护 (Detail Modal Minimal Back Icon Button)
        # ---------------------------------------------------------------------
        detail_back_btn = 'id="detailBackBtn"' in content and 'detailBackBtn' in content and 'backBtn.style.display' in content
        self.assert_true(detail_back_btn, f"[{lang_name}] 交互-详情弹窗极简返回图标按钮 #detailBackBtn 显隐切换与对称布局防护", "缺少 #detailBackBtn 节点或 backBtn.style.display 控制逻辑")

        # ---------------------------------------------------------------------
        # 测试点 37: 加 Tag 不再硬编码易忘，改为展示当前词库已有 Tag；旧易混概念继续禁用
        # ---------------------------------------------------------------------
        reusable_tags_without_default_easy_forget = all(token in content for token in (
            "const options = this.getExistingTagOptions(excludedTags)",
            "option.className = 'inline-existing-tag-option'",
            "this.mountExistingTagDropdown(editorDiv",
            "dropdown.className = 'inline-existing-tags-dropdown'",
            "tag !== '\\u6613\\u6df7'",
        )) and all(token not in content for token in (
            'class="inline-quick-tag-chip"',
            "addQuickTag(event, '${wordId}', '易忘')",
            '<span class="inline-quick-tag-chip">📌易忘</span>',
            'btnEasyConfuse',
            'easy-confuse',
            "addQuickTag(event, '${wordId}', '易混')",
        ))
        self.assert_true(reusable_tags_without_default_easy_forget, f"[{lang_name}] 交互-加 Tag 不默认显示易忘并动态复用词库已有 Tag", "仍硬编码显示📌易忘，或没有从当前词库动态生成可选 Tag 下拉列表")

        # ---------------------------------------------------------------------
        # 测试点 38: .word-list 使用极小底边距，把空间留给单词卡片
        # ---------------------------------------------------------------------
        wordlist_padding_bottom = '.word-list' in content and 'padding-bottom: 4px !important;' in content
        self.assert_true(wordlist_padding_bottom, f"[{lang_name}] 样式-.word-list 底边距压缩至 4px", "CSS 中缺少 .word-list 的 padding-bottom: 4px !important 紧凑配置")

        # ---------------------------------------------------------------------
        # 测试点 39: 置顶与置底直达按钮高度定位 (Top & Bottom Buttons Elevated Height)
        # ---------------------------------------------------------------------
        elevated_scroll_btns = 'top: calc(50% - 48px)' in content and 'top: calc(50% - 2px)' in content
        self.assert_true(elevated_scroll_btns, f"[{lang_name}] 布局-置顶与置底直达按钮高度抬升至滚动条轨道居中位置 (calc(50%-48px) / calc(50%-2px))", "CSS 中置顶置底按钮未调高至滚动条中间大概高度")

        # ---------------------------------------------------------------------
        # 测试点 40: 数据装载 loadData 与 updateStats 自动自我修复 (Self-Healing Data Shield)
        # ---------------------------------------------------------------------
        self_healing_data = 'loadSampleData(' in content and 'updateStats()' in content and ('this.words.length === 0' in content or 'words.length' in content)
        self.assert_true(self_healing_data, f"[{lang_name}] 安全-loadData 数据为空自动装载样本保底与 updateStats 自我修复", "JS 中缺少 loadSampleData 保底或 updateStats 自我修复机制")

        # ---------------------------------------------------------------------
        # 测试点 41: 列表筛选控制栏与标签按钮高度统一及取消底边距严格齐平
        # ---------------------------------------------------------------------
        filter_pills_no_margin = 'padding-bottom: 0 !important;' in content or 'padding-bottom: 0px' in content or 'padding-bottom: 0;' in content
        pill_btn_height_28 = '.pill-btn {' in content and 'height: 28px;' in content
        dropdown_btn_height_28 = bool(re.search(r'\.tag-dropdown-btn\s*,?[^\{]*\.part-of-speech-dropdown-btn\s*\{[^}]*height:\s*28px;', content, re.DOTALL))
        layout_alignment_ok = filter_pills_no_margin and pill_btn_height_28 and dropdown_btn_height_28
        self.assert_true(layout_alignment_ok, f"[{lang_name}] 布局-状态、词性与标签筛选按钮统一 28px 高度并水平齐平", "filter-pills 含有底边距，或词性/标签筛选按钮高度未统一为 28px")

        # ---------------------------------------------------------------------
        # 测试点 42: HTML 静态 DOM 数字标签 (#count-all & #count-learning) 与 samples 数据源 100% 精确一致
        # ---------------------------------------------------------------------
        count_all_m = re.search(r'id="count-all"[^>]*>(\d+)</span>', content)
        count_learning_m = re.search(r'id="count-learning"[^>]*>(\d+)</span>', content)
        samples_m = re.search(r'const samples = (\[.*?\]);', content, re.DOTALL)
        fallback_m = re.search(r'var fallbackWords = (\[.*?\]);', content, re.DOTALL)
        
        dom_static_counts_ok = False
        counts_error_msg = ""
        if count_all_m and count_learning_m and samples_m:
            dom_all = int(count_all_m.group(1))
            dom_learning = int(count_learning_m.group(1))
            try:
                import json
                samples_data = json.loads(samples_m.group(1), strict=False)
                actual_all = len(samples_data)
                actual_learning = sum(1 for item in samples_data if item.get('status', 'learning') == 'learning')
                if dom_all == actual_all and dom_learning == actual_learning:
                    dom_static_counts_ok = True
                else:
                    counts_error_msg = f"静态 HTML count-all({dom_all})!=actual({actual_all}) 或 count-learning({dom_learning})!=actual({actual_learning})"
            except Exception as err:
                counts_error_msg = f"解析 samples JSON 失败: {err}"
        else:
            counts_error_msg = "未匹配到 count-all/count-learning 节点或 samples 数组"

        self.assert_true(dom_static_counts_ok, f"[{lang_name}] 静态DOM-HTML 默认数字标签 (#count-all={count_all_m.group(1) if count_all_m else 'N/A'}) 与 samples 数据源 100% 精确一致", counts_error_msg)

        if lang_name == '英语':
            en_empty_default_ok = False
            en_retirement_error = ''
            try:
                import json
                samples_data = json.loads(samples_m.group(1), strict=False) if samples_m else None
                fallback_data = json.loads(fallback_m.group(1), strict=False) if fallback_m else None
                contract = json.loads((PROJECT_ROOT / 'config' / 'quality-contract.json').read_text(encoding='utf-8'))
                en_profile = contract['languageProfiles']['standalone_en_vocab.html']
                retired_ids = [f'en_user_{index}' for index in range(1, 21)]
                word_list_start = content.index('<div id="wordList" class="word-list">')
                pagination_start = content.index('<div id="paginationBar"', word_list_start)
                static_word_list = content[word_list_start:pagination_start]
                retirement_tokens_ok = all(token in content for token in (
                    'this.RETIRED_BUILT_IN_WORDS = Object.freeze(',
                    'retireBuiltInWords() {',
                    "this.words.filter(word => !retiredIdSet.has(String(word && word.id || '')))",
                    'deletedRecords[id] = { id, word: String(retiredWords[id] || \'\'), deletedAt: retiredAt };',
                    "this.markPendingCloudChanges(newTombstoneIds, retiredAt, 'user');",
                    'this.retireBuiltInWords();',
                    'if (samples.length > 0) this.renderWordList();',
                ))
                en_empty_default_ok = (
                    samples_data == []
                    and fallback_data == []
                    and int(count_all_m.group(1)) == 0
                    and int(count_learning_m.group(1)) == 0
                    and 'class="word-card"' not in static_word_list
                    and en_profile.get('builtInWordCount') == 0
                    and en_profile.get('retiredBuiltInWordIds') == retired_ids
                    and retirement_tokens_ok
                )
                if not en_empty_default_ok:
                    en_retirement_error = 'samples/fallback/静态卡片/统计/契约或 20 条稳定 ID 退役迁移不完整'
            except Exception as err:
                en_retirement_error = f'解析 EN 空词库契约失败: {err}'
            self.assert_true(
                en_empty_default_ok,
                '[英语] 默认数据-内置 20 条起始词已清空且旧缓存/云端使用稳定 ID 墓碑退役',
                en_retirement_error,
            )

        if lang_code == 'work':
            work_seed_default_ok = False
            work_seed_error = ''
            try:
                samples_data = json.loads(samples_m.group(1), strict=False) if samples_m else None
                fallback_data = json.loads(fallback_m.group(1), strict=False) if fallback_m else None
                work_profile = self.quality_contract['languageProfiles']['standalone_work_vocab.html']
                seed_contract = work_profile.get('seedImport') or {}
                seed_path = PROJECT_ROOT / str(seed_contract.get('dataFile') or '')
                seed_document = json.loads(seed_path.read_text(encoding='utf-8'))
                manifest = seed_document.get('manifest') or {}
                entries = seed_document.get('entries') or []
                word_list_start = content.index('<div id="wordList" class="word-list">')
                pagination_start = content.index('<div id="paginationBar"', word_list_start)
                static_word_list = content[word_list_start:pagination_start]
                static_ids = re.findall(r'<div class="word-card" data-id="([^"]+)"', static_word_list)
                expected_manifest = {
                    'sourceKind': seed_contract.get('sourceKind'),
                    'sourceWorkbook': seed_contract.get('sourceWorkbook'),
                    'sourceWorkbookSha256': seed_contract.get('sourceWorkbookSha256'),
                    'worksheet': seed_contract.get('worksheet'),
                    'firstDataRow': seed_contract.get('firstDataRow'),
                    'lastDataRow': seed_contract.get('lastDataRow'),
                    'columnMapping': seed_contract.get('columnMapping'),
                    'ignoredColumns': seed_contract.get('ignoredColumns'),
                    'lineNormalization': seed_contract.get('lineNormalization'),
                    'multilineDelimiter': seed_contract.get('multilineDelimiter'),
                    'rawRowsWithNonEmptyWord': seed_contract.get('rawRowsWithNonEmptyWord'),
                    'skippedRowsWithEmptyWord': seed_contract.get('skippedRowsWithEmptyWord'),
                    'duplicateWordGroups': seed_contract.get('duplicateWordGroups'),
                    'mergedDuplicateRows': seed_contract.get('mergedDuplicateRows'),
                    'outputWordCount': seed_contract.get('outputWordCount'),
                    'blankMeaningCount': seed_contract.get('blankMeaningCount'),
                    'blankEnMeaningCount': seed_contract.get('blankEnMeaningCount'),
                    'duplicateMerge': seed_contract.get('duplicateMerge'),
                    'defaultMastered': seed_contract.get('defaultMastered'),
                    'preserveNonKoreanWordContent': seed_contract.get('preserveNonKoreanWordContent'),
                    'allowedEmptyFields': seed_contract.get('allowedEmptyFields'),
                }
                expected_migration_contract = {
                    'existingEntryIdentity': 'stable-id-only',
                    'legacyUnmarkedEntryOwnership': 'user-owned',
                    'sameWordDifferentId': 'preserve-both',
                    'existingNonSeedEntryMutation': 'forbidden',
                    'migrationCreatesDeletionTombstones': False,
                    'deletedSeedIdBehavior': 'do-not-reinsert',
                    'exactSeedIdUpgrade': 'only-proven-seed-with-user-protection',
                }
                allowed_entry_keys = {
                    'id', 'word', 'reading', 'meaning', 'enMeaning', 'partOfSpeech', 'tags',
                    'example', 'exampleTrans', 'examples', 'mastered', 'reviewCount', 'rating',
                    'manualSimilarWordIds', 'hiddenSimilarWordIds', 'autoSimilarWordIds',
                    'contentRevision', 'sourceKind', 'sourceRows', 'createdAt',
                }
                entry_ids = [str(item.get('id') or '') for item in entries]
                entry_words = [str(item.get('word') or '') for item in entries]
                entries_by_first_row = {item.get('sourceRows', [None])[0]: item for item in entries if item.get('sourceRows')}
                flattened_source_rows = [row for item in entries for row in (item.get('sourceRows') or [])]
                duplicate_groups = sum(1 for item in entries if len(item.get('sourceRows') or []) > 1)
                merged_rows = sum(max(0, len(item.get('sourceRows') or []) - 1) for item in entries)
                entry_shape_ok = all(
                    set(item).issubset(allowed_entry_keys)
                    and item.get('sourceKind') == seed_contract.get('sourceKind') == 'userSpreadsheetImport'
                    and isinstance(item.get('sourceRows'), list)
                    and item.get('sourceRows')
                    and item.get('sourceRows') == sorted(item.get('sourceRows'))
                    and item.get('id') == f"work_benkyou_{item.get('sourceRows')[0]:04d}"
                    and str(item.get('word') or '').strip()
                    and not any(char in str(item.get(field) or '') for field in ('word', 'meaning', 'enMeaning') for char in ('\r', '\n'))
                    and item.get('mastered') is False
                    and item.get('rating') == 0
                    and item.get('reviewCount') == 0
                    and item.get('contentRevision') == 1
                    and item.get('reading') == ''
                    and item.get('partOfSpeech') == ''
                    and item.get('example') == ''
                    and item.get('exampleTrans') == ''
                    and item.get('examples') == []
                    and item.get('tags') == []
                    and item.get('manualSimilarWordIds') == []
                    and item.get('hiddenSimilarWordIds') == []
                    and item.get('autoSimilarWordIds') == []
                    for item in entries
                )
                work_seed_default_ok = (
                    manifest.get('schemaVersion') == 1
                    and all(manifest.get(key) == value for key, value in expected_manifest.items())
                    and seed_contract.get('sourceWorkbookSha256') == 'ecaac89dd6d62655e8b40e89c20eb25e3d552fa18b9681810215462898f12b59'
                    and seed_contract.get('worksheet') == '★IT常用★'
                    and seed_contract.get('columnMapping') == {'A': 'meaning', 'B': 'enMeaning', 'C': 'word'}
                    and seed_contract.get('ignoredColumns') == ['D-and-later']
                    and seed_contract.get('multilineDelimiter') == '/'
                    and seed_contract.get('firstDataRow') == 1
                    and seed_contract.get('lastDataRow') == 2957
                    and seed_contract.get('rawRowsWithNonEmptyWord') == 2817
                    and seed_contract.get('skippedRowsWithEmptyWord') == 140
                    and seed_contract.get('duplicateWordGroups') == 78
                    and seed_contract.get('mergedDuplicateRows') == 85
                    and seed_contract.get('blankMeaningCount') == 189
                    and seed_contract.get('blankEnMeaningCount') == 487
                    and set(seed_contract.get('allowedEmptyFields') or []) == {
                        'meaning', 'enMeaning', 'reading', 'partOfSpeech', 'examples', 'example', 'exampleTrans'
                    }
                    and seed_contract.get('defaultMastered') is False
                    and seed_contract.get('preserveNonKoreanWordContent') is True
                    and all(seed_contract.get(key) == value for key, value in expected_migration_contract.items())
                    and work_profile.get('builtInWordCount') == seed_contract.get('outputWordCount') == len(entries) == 2732
                    and work_profile.get('intentionalEmpty') is False
                    and samples_data == entries
                    and fallback_data == entries
                    and int(count_all_m.group(1)) == len(entries)
                    and int(count_learning_m.group(1)) == len(entries)
                    and len(entry_ids) == len(set(entry_ids)) == len(entries)
                    and len(entry_words) == len(set(entry_words)) == len(entries)
                    and len(flattened_source_rows) == len(set(flattened_source_rows)) == seed_contract.get('rawRowsWithNonEmptyWord')
                    and all(seed_contract.get('firstDataRow') <= row <= seed_contract.get('lastDataRow') for row in flattened_source_rows)
                    and duplicate_groups == seed_contract.get('duplicateWordGroups')
                    and merged_rows == seed_contract.get('mergedDuplicateRows')
                    and sum(not str(item.get('meaning') or '') for item in entries) == seed_contract.get('blankMeaningCount')
                    and sum(not str(item.get('enMeaning') or '') for item in entries) == seed_contract.get('blankEnMeaningCount')
                    and entry_shape_ok
                    and entries[0].get('word') == '골뱅이'
                    and entries[0].get('meaning') == '艾特'
                    and entries[0].get('enMeaning') == '@'
                    and entries_by_first_row.get(2, {}).get('enMeaning') == 'alias// ˈeɪliəs /'
                    and entries_by_first_row.get(13, {}).get('word') == '어그리게이션/애그리게이션/집계'
                    and entries_by_first_row.get(49, {}).get('meaning') == '堆栈帧/【函数被调用的时候使用的一个堆栈区域，所以堆栈帧就是堆栈中的一块区域】'
                    and entries_by_first_row.get(29, {}).get('sourceRows') == [29, 1557, 1828]
                    and all(entries[index].get('createdAt', 0) > entries[index + 1].get('createdAt', 0) for index in range(len(entries) - 1))
                    and static_ids == entry_ids[:20]
                    and 'window.WORK_NOTE_ADDITIONS = []' in content
                )
                if not work_seed_default_ok:
                    work_seed_error = 'seed manifest/entries、samples/fallback、静态统计/前20卡、稳定ID、来源行、空值或学习状态不一致'
            except Exception as err:
                work_seed_error = f'解析 WORK 表格种子契约失败: {err}'
            self.assert_true(
                work_seed_default_ok,
                '[工作术语] 表格种子-2732 张卡、来源映射、重复合并、空值与全学习中状态精确一致',
                work_seed_error,
            )

        # ---------------------------------------------------------------------
        # 测试点 42A: 非空浏览器缓存也必须合并新版内置词条，并尊重用户删除记录
        # ---------------------------------------------------------------------
        load_data_m = re.search(r'\n  loadData\(\)\s*\{(.*?)\n  saveData\([^)]*\)', content, re.DOTALL)
        load_data_body = load_data_m.group(1) if load_data_m else ''
        cached_data_upgrade = (
            'Always reconcile built-in cards' in load_data_body
            and 'this.loadSampleData(false);' in load_data_body
            and 'deletedIds.has(String(item.id))' in content
            and 'deletedWords.has(item.word)' in content
            and 'contentRevision' in content
            and 'markPendingCloudChanges(changedIds, reconciliationTime' in content
        )
        self.assert_true(cached_data_upgrade, f"[{lang_name}] 数据升级-非空浏览器缓存自动补入新版内置词条且不复活已删除词", "loadData 未无条件合并内置 samples，或 loadSampleData 未尊重删除记录/按变化保存")

        spreadsheet_seed_identity_guard = all(token in content for token in (
            "const stableIdOnlySeedMigration = samples.some(item => item && item.sourceKind === 'userSpreadsheetImport');",
            'this.words = Array.from(uniqueCachedIds.values());',
            'if (!stableIdOnlySeedMigration) {',
            '(!stableIdOnlySeedMigration && deletedWords.has(item.word))',
            'const wordMatchIndex = stableIdOnlySeedMigration ? -1',
            'const idx = idMatchIndex !== -1 ? idMatchIndex : wordMatchIndex;',
            'const isProvenSpreadsheetSeed = !stableIdOnlySeedMigration || old.sourceKind === item.sourceKind;',
        ))
        self.assert_true(
            spreadsheet_seed_identity_guard,
            f"[{lang_name}] 数据迁移-表格种子仅按稳定 ID 追加且同词不同 ID 用户卡受保护",
            "缺少四端镜像的 userSpreadsheetImport 稳定 ID 分支，仍可能按 word 丢弃或覆盖历史用户卡",
        )

        user_edit_upgrade_guard = all(token in content for token in (
            'userEditedAt: userEditTime',
            'const hasProtectedUserEdit = Number(old.userEditedAt || 0) > 0',
            "pendingMeta.source === 'user'",
            '!hasProtectedUserEdit',
        ))
        self.assert_true(user_edit_upgrade_guard, f"[{lang_name}] 数据升级-用户手动编辑标记永久阻止内置样本覆盖", "编辑词条未写入 userEditedAt，或内置数据升级仍可能覆盖用户修改的释义、读音与例句")

        renamed_word_identity_guard = all(token in content for token in (
            'const uniqueCachedIds = new Map();',
            'const preferred = preferCachedWord',
            "const idMatchIndex = this.words.findIndex",
            'const idx = idMatchIndex !== -1 ? idMatchIndex',
            "markPendingCloudChanges(userChangedIds, reconciliationTime, 'user')",
        ))
        self.assert_true(renamed_word_identity_guard, f"[{lang_name}] 数据升级-用户改词名后按稳定 ID 匹配且旧样本不得复活", "loadSampleData 仍只按旧词名查找，用户改名后会重新补入同 ID 的旧卡并覆盖同步结果")

        corrected_example_migration = all(token in content for token in (
            'hasNewerContent' if lang_name == '韩语' else 'Number(item.contentRevision || 0) > Number(old.contentRevision || 0)',
            'examples: Array.isArray(item.examples)',
            'markPendingCloudChanges(changedIds, reconciliationTime',
            'updatedAt: reconciliationTime',
        ))
        self.assert_true(corrected_example_migration, f"[{lang_name}] 数据修复-新版自然例句覆盖旧缓存且仅标记修正词条待同步", "例句修正只能作用于空白设备，或加载时错误地把整库标记为待上传")

        if lang_name == '韩语':
            repaired_cluster_ids = [f'kr_{index}:' for index in range(585, 611)]
            repaired_example_cluster = (
                'window.KR_CONTENT_REPAIRS' in content
                and 'applyKrContentRepairs(samples);' in content
                and 'applyKrContentRepairs(fallbackWords);' in content
                and all(token in content for token in repaired_cluster_ids if token != 'kr_595:')
                and '실생활에서 무르다 문맥으로 자주 쓰인다.' not in content
                and '상황에 맞춰 성질 내다 행동하는 자세가 필요하다.' not in content
                and '"contentRevision": 2' in content
            )
            self.assert_true(repaired_example_cluster, '[韩语] 数据质量-截图词条及同批情绪/说话表达使用人工自然例句', '무르다、성질 내다 或同批词条仍保留模板句，或修订未覆盖主数据与备用数据')

            recovered_today_cards_ok = False
            recovered_today_error = ''
            try:
                primary_cards = json.loads(samples_m.group(1), strict=False) if samples_m else []
                fallback_cards = json.loads(fallback_m.group(1), strict=False) if fallback_m else []
                expected = {
                    '후유증': ('kr_777', '[후유쯩]', '名词'),
                    '삐걱거리다': ('kr_778', '[삐걱꺼리다]', '动词'),
                    '뒤탈': ('kr_779', '[뒤ː탈]', '名词'),
                    '데우다': ('kr_780', '[데우다]', '动词'),
                    '코앞이다': ('kr_781', '[코아피다]', '短语'),
                    '소란을 피우다': ('kr_782', '[소라늘 피우다]', '短语'),
                    '모질다': ('kr_783', '[모질다]', '形容词'),
                }
                recovered_today_cards_ok = True
                for source_name, cards in (('samples', primary_cards), ('fallbackWords', fallback_cards)):
                    for word, (expected_id, expected_reading, expected_part_of_speech) in expected.items():
                        matches = [item for item in cards if item.get('word') == word]
                        if len(matches) != 1:
                            recovered_today_cards_ok = False
                            recovered_today_error = f'{source_name} 中 {word} 数量为 {len(matches)}，应为 1'
                            break
                        card = matches[0]
                        if not (
                            card.get('id') == expected_id
                            and card.get('reading') == expected_reading
                            and card.get('partOfSpeech') == expected_part_of_speech
                            and expected_part_of_speech not in (card.get('tags') or [])
                            and card.get('autoSimilarWordIds') == []
                            and len(card.get('examples') or []) >= 3
                            and len([line for line in str(card.get('example') or '').split('\n') if line]) >= 3
                            and len([line for line in str(card.get('exampleTrans') or '').split('\n') if line]) >= 3
                        ):
                            recovered_today_cards_ok = False
                            recovered_today_error = f'{source_name} 中 {word} 的 ID、读音、词性、例句或空相近词字段不完整'
                            break
                    if not recovered_today_cards_ok:
                        break
            except Exception as err:
                recovered_today_error = f'解析今日恢复词条失败: {err}'
            self.assert_true(
                recovered_today_cards_ok,
                '[韩语] 数据恢复-今日确认丢失的七个词在主数据和失效保护数据中唯一且完整',
                recovered_today_error,
            )

        # ---------------------------------------------------------------------
        # 测试点 43: 释义纯净度 (meaning 字段 100% 隔离方括号 [...] 读音)
        # ---------------------------------------------------------------------
        meaning_pure = True
        polluted_sample_id = ""
        if samples_m:
            try:
                import json
                samples_data = json.loads(samples_m.group(1), strict=False)
                for item in samples_data:
                    m_text = item.get('meaning', '')
                    if '[' in m_text and ']' in m_text and not self.is_work_spreadsheet_import(item, lang_code):
                        meaning_pure = False
                        polluted_sample_id = f"ID={item.get('id')} Word={item.get('word')} Meaning={m_text}"
                        break
            except Exception:
                pass
        self.assert_true(meaning_pure, f"[{lang_name}] 数据集-常规 meaning 保持纯净且用户表格来源逐字保真", f"发现非表格保真来源的 meaning 中残留 [...] 发音: {polluted_sample_id}")

        # ---------------------------------------------------------------------
        # 测试点 44: 发音正位 (reading 字段 100% 存在且包含 [...] 方括号发音)
        # ---------------------------------------------------------------------
        reading_valid = True
        invalid_reading_id = ""
        # 发音字段同时禁止残留日语音调圈号 (①-⑳ / ⓪)，用户明确要求去掉这种“奇怪的数字”
        import re as _re_circled
        circled_pat = _re_circled.compile(r'[①-⑳⓪]')
        reading_sources = [('samples', samples_m), ('fallbackWords', fallback_m)]
        for source_name, source_match in reading_sources:
            if not source_match:
                reading_valid = False
                invalid_reading_id = f"未解析到 {source_name} 数据源"
                break
            try:
                import json
                source_data = json.loads(source_match.group(1), strict=False)
                for item in source_data:
                    r_text = item.get('reading', '')
                    if source_name == 'fallbackWords':
                        r_text = str(r_text or '').strip()
                        while r_text.startswith('['):
                            r_text = r_text[1:].lstrip()
                        while r_text.endswith(']'):
                            r_text = r_text[:-1].rstrip()
                        r_text = f'[{r_text}]' if r_text else ''
                    if not r_text and self.spreadsheet_import_allows_empty(item, 'reading', lang_code):
                        continue
                    if (
                        not r_text
                        or not r_text.startswith('[')
                        or not r_text.endswith(']')
                        or r_text.startswith('[[')
                        or r_text.endswith(']]')
                    ):
                        reading_valid = False
                        invalid_reading_id = f"Source={source_name} ID={item.get('id')} Word={item.get('word')} Reading={r_text}"
                        break
                    if circled_pat.search(r_text):
                        reading_valid = False
                        invalid_reading_id = f"Source={source_name} ID={item.get('id')} Word={item.get('word')} Reading={r_text} (含音调圈号)"
                        break
                if not reading_valid:
                    break
            except Exception as err:
                reading_valid = False
                invalid_reading_id = f"解析 {source_name} 失败: {err}"
                break
        self.assert_true(reading_valid, f"[{lang_name}] 数据集-常规 reading 格式规范且仅表格保真来源允许空值", f"发现未获来源契约豁免的 reading 缺失/缺少 [...] 括号/含圈号: {invalid_reading_id}")

        reading_auto_brackets = all(token in content for token in [
            'normalizeBracketedReading(value)',
            "const pitchAccentNumberMarks = new Set(Array.from('⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫⑬⑭⑮⑯⑰⑱⑲⑳'));",
            "reading = Array.from(reading).filter(character => !pitchAccentNumberMarks.has(character)).join('').trim();",
            "while (reading.startsWith('[')) reading = reading.slice(1).trimStart();",
            "while (reading.endsWith(']')) reading = reading.slice(0, -1).trimEnd();",
            "return reading ? `[${reading}]` : '';",
            'formatReadingInput(input)',
            "document.getElementById('inputReading')?.addEventListener('blur'",
            "const reading = this.normalizeBracketedReading(String(draft.reading || ''));",
            'readingInput.value = reading;',
            'w.reading = this.normalizeBracketedReading(w.reading);',
            'function normalizeFallbackReadings(words)',
            'normalizeFallbackReadings(fallbackWords);',
            "reading = Array.from(reading).filter(function(character) { return !pitchAccentNumberMarks.has(character); }).join('').trim();",
            "word.reading = reading ? '[' + reading + ']' : '';",
            '系统自动添加 [ ]',
        ]) and 'const reading = readingInput.value.trim();' not in content
        self.assert_true(
            reading_auto_brackets,
            f"[{lang_name}] 表单-读音自动补全唯一方括号并移除日语圈号音调编号",
            "读音输入缺少方括号自动补全、圈号音调清理或旧缓存/备用数据迁移逻辑",
        )

        # ---------------------------------------------------------------------
        # 测试点 45: 自定义标签行内打字编辑器 (showInlineTagInput 不使用 window.prompt)
        # ---------------------------------------------------------------------
        inline_tag_no_prompt = 'showInlineTagInput' in content and 'saveInlineTag' in content and 'prompt(' not in content
        self.assert_true(inline_tag_no_prompt, f"[{lang_name}] 交互-自定义标签采用行内高亮打字框 (绝不弹窗 prompt)", "缺少 showInlineTagInput 或使用了 window.prompt 传统弹窗")

        # ---------------------------------------------------------------------
        # 测试点 46: 页面垂直滚动条畅通性 (绝对禁止锁定 html/body overflow:hidden)
        # ---------------------------------------------------------------------
        body_scroll_unlocked = (
            bool(re.search(r'html\s*,\s*body\s*\{[^}]*overflow-y:\s*auto\s*!important;', content, re.S))
            and not bool(re.search(r'(?m)^\s*(?:html\s*,\s*)?body\s*\{[^}]*overflow(?:-y)?:\s*hidden', content, re.S))
        )
        self.assert_true(body_scroll_unlocked, f"[{lang_name}] 布局-页面 html/body 垂直滚动条畅通 (无 overflow:hidden 强行锁定)", "页面设置了 overflow:hidden 锁定高度")

        # ---------------------------------------------------------------------
        # 测试点 47: 卡片底栏加 Tag 按钮 (.add-inline-tag-btn) 事件阻断 (stopPropagation) 防护
        # ---------------------------------------------------------------------
        add_tag_stop_prop = 'event.stopPropagation()' in content and 'showInlineTagInput' in content
        self.assert_true(add_tag_stop_prop, f"[{lang_name}] 交互-卡片底部 + 加 Tag 按钮与操作栏显式绑定 stopPropagation 隔离阻断", "缺少 event.stopPropagation()，会导致点击 + 加标签时误唤起卡片详情弹窗")

        # ---------------------------------------------------------------------
        # 测试点 48: 内联翻页工具栏 (.pagination-bar / .word-list-inline-pagination) 采用 relative 相对定位 (防止 fixed 浮层遮挡与撕裂卡片按钮点击)
        # ---------------------------------------------------------------------
        pagination_bar_inline = ('.pagination-bar {' in content and 'position: relative !important;' in content) or ('.word-list-inline-pagination {' in content and 'position: relative !important;' in content)
        self.assert_true(pagination_bar_inline, f"[{lang_name}] 布局-内联翻页工具栏 position: relative 相对定位 (绝不浮动遮挡卡片按钮)", "pagination-bar 缺少 relative 相对定位，会导致 fixed 浮层遮挡底端卡片按钮导致点不动")

        # ---------------------------------------------------------------------
        # 测试点 49: 一键置底直达按钮 API (scrollToListBottom) 自动滑至 #wordList 最底端
        # ---------------------------------------------------------------------
        scroll_bottom_api = 'scrollToListBottom()' in content and 'wl.scrollTop = wl.scrollHeight' in content
        self.assert_true(scroll_bottom_api, f"[{lang_name}] 逻辑-一键置底 scrollToListBottom() 自动精确滚动至 #wordList 最底端", "scrollToListBottom 缺少 wl.scrollTop = wl.scrollHeight 置底触发")

        # ---------------------------------------------------------------------
        # 测试点 50: 卡片底部容器 (.word-footer) 包裹 .word-tags 与操作按钮，保障 Tag 与操作按钮 100% 同行同行对齐
        # ---------------------------------------------------------------------
        word_footer_alignment = 'word-footer' in content and 'word-tags' in content
        self.assert_true(word_footer_alignment, f"[{lang_name}] 布局-单词卡片底部采用 .word-footer 结构，保障 Tag 标签与操作按钮 100% 独占同一排", "缺少 word-footer 包裹，导致 Tag 栏与操作按钮折行拆成两排")

        compact_low_frequency_footer = (
            bool(re.search(
                r'\.word-footer\s*\{(?=[^}]*margin-top:\s*6px;)(?=[^}]*padding-top:\s*4px;)(?=[^}]*gap:\s*8px;)[^}]*\}',
                content,
                re.S,
            ))
            and all(token in content for token in (
                '.word-footer .word-tags {',
                '.word-footer .tag-badge {',
                '.word-footer .remove-tag-x {',
                '.word-footer .add-tag-btn {',
                'width: 18px;',
                'height: 18px;',
                '.word-footer .card-actions {',
                '.word-footer .action-btn {',
                'padding: 2px;',
                'line-height: 1;',
            ))
        )
        self.assert_true(
            compact_low_frequency_footer,
            f"[{lang_name}] 列表卡片底栏-低频Tag与操作区采用紧凑单行高度",
            "列表卡片底栏仍保留过大的上间距、内距或控件尺寸",
        )

        # ---------------------------------------------------------------------
        # 测试点 51: 列表卡片例句预览必须包含中文翻译 (.word-example-trans)
        # ---------------------------------------------------------------------
        example_trans_preview = 'word-example-trans' in content
        self.assert_true(example_trans_preview, f"[{lang_name}] 结构-单词列表卡片预览必须直接包含例句中文翻译 (.word-example-trans)", "卡片预览缺少 word-example-trans 节点，导致只显示日/韩文原句无中文意思")

        # ---------------------------------------------------------------------
        # 测试点 52: 搜索框一键清空按钮 (#searchClearBtn) 动态显隐与 clearSearch 逻辑健全
        # ---------------------------------------------------------------------
        search_clear_btn_ok = 'searchClearBtn' in content and 'clearSearch()' in content and ('clearBtn.style.display' in content or 'searchClearBtn.style.display' in content)
        self.assert_true(search_clear_btn_ok, f"[{lang_name}] 交互-搜索框输入文字自动浮现 ✕ 一键清空按钮 (#searchClearBtn) 并绑定 clearSearch()", "缺少 searchClearBtn 或 clearBtn.style.display 显隐控制")

        # ---------------------------------------------------------------------
        # 测试点 53: 全量内联 onclick 语法严谨合规 (绝对禁止出现 '' + w.id + '' 引号逃逸冲突导致的 SyntaxError)
        # ---------------------------------------------------------------------
        onclicks = re.findall(r'onclick="([^"]+)"', content)
        has_broken_onclick = any("''" in oc or "’" in oc for oc in onclicks)
        self.assert_true(not has_broken_onclick, f"[{lang_name}] 语法-全量内联 onclick 属性语法严谨合规 (无引号逃逸导致 JS 崩溃)", "发现存在单引号嵌套冲突的 onclick 属性，会导致运行时卡片与按钮点不动")

        # ---------------------------------------------------------------------
        # 测试点 54: 入口初始化 window.app 与 window.vocabApp 健全挂载防护
        # ---------------------------------------------------------------------
        expected_app_class = profile["app_class"]
        app_mount_ok = f'window.app = new {expected_app_class}()' in content and 'window.vocabApp = window.app' in content
        self.assert_true(app_mount_ok, f"[{lang_name}] 逻辑-入口 DOMContentLoaded 事件中 window.app 与 window.vocabApp 双重挂载防护", "缺少 window.vocabApp = window.app 挂载，会导致以 vocabApp 调用的函数报错")

        # ---------------------------------------------------------------------
        # 测试点 56: 目标图紧凑布局与卡片底部左右分栏
        # ---------------------------------------------------------------------
        compact_target_layout = (
            'padding: 10px 12px 44px 0;' in content
            and 'padding-right: 10px;' in content
            and 'min-height: 36px;' in content
        )
        self.assert_true(compact_target_layout, f"[{lang_name}] 目标图样式-贴边主区域与紧凑搜索栏", "主区域、列表右侧或搜索框高度未按目标图紧凑布局")

        footer_split_layout = (
            '.word-footer {' in content
            and 'justify-content: space-between;' in content
            and '.card-actions {' in content
            and 'margin-left: auto;' in content
            and 'justify-content: flex-end;' in content
        )
        self.assert_true(footer_split_layout, f"[{lang_name}] 目标图样式-Tag 左置且操作按钮右置同排", "word-footer/card-actions 缺少左右分栏布局")

        # ---------------------------------------------------------------------
        # 测试点 55: 入口 DOMContentLoaded 事件中 app = window.app 挂载防护 (防止内联 app.func 抛 ReferenceError)
        # ---------------------------------------------------------------------
        global_app_assign = 'app = window.app;' in content
        self.assert_true(global_app_assign, f"[{lang_name}] 逻辑-入口 DOMContentLoaded 事件中 app = window.app 显式赋值", "缺少 app = window.app 赋值，会导致模板中 app.xxx 调用抛出 ReferenceError 引起卡片按钮点不动")

        # ---------------------------------------------------------------------
        # 测试点 57: 昨日稳定版与当前版差异回归矩阵
        # ---------------------------------------------------------------------
        preview_body_clickable = (
            '<div class="word-example-preview">' in content
            and 'class="ex-preview-text"' in content
            and 'class="ex-preview-trans"' in content
        )
        self.assert_true(preview_body_clickable, f"[{lang_name}] 基线差异-例句与翻译使用统一预览结构且卡片主体可点击", "运行时例句预览未统一，或仍可能吞掉卡片详情点击")

        dropdown_outside_close = (
            "document.addEventListener('click', (e) =>" in content
            and 'this.closeTagFilterDropdown();' in content
        )
        self.assert_true(dropdown_outside_close, f"[{lang_name}] 基线差异-点击标签下拉外部自动关闭", "缺少 document click 外部区域关闭 Tag 下拉逻辑")

        global_tag_handlers = all(token in content for token in (
            '(window.app||window.vocabApp).showInlineTagInput(event',
            '(window.app||window.vocabApp).handleInlineTagKeydown(event',
        ))
        self.assert_true(global_tag_handlers, f"[{lang_name}] 基线差异-卡片外部 Tag 行内编辑事件使用全局安全实例", "卡片外部 Tag 事件仍依赖不稳定的裸 app 变量")

        tag_normalization_safe = (
            "String(t).replace(/^#/, '').trim()" in content
            and 'if (clean) datasetTags.add(clean);' in content
            and 'const posTags = new Set(' not in content
        )
        self.assert_true(tag_normalization_safe, f"[{lang_name}] 基线差异-自定义 Tag 去井号归一化且词性与标签字段隔离", "getAllAvailableTags 缺少稳定归一化，或仍使用旧词性排除清单")

        detached_pagination_exact = (
            'class="pagination-bar word-list-inline-pagination"' in content
            and 'style="margin-top: 2px; margin-bottom: 0px;"' in content
            and 'margin-top: 0 !important;' in content
            and 'height: 36px !important;' in content
        )
        self.assert_true(detached_pagination_exact, f"[{lang_name}] 基线差异-分页保持 wordList 外部紧凑固定结构", "分页栏未从滚动列表中分离，或紧凑间距不符合镜像规范")

        fallback_click_syntax_safe = (
            "showDetailModal('' + w.id + '')" not in content
            and 'showDetailModal(w.id)' in content
        )
        self.assert_true(fallback_click_syntax_safe, f"[{lang_name}] 基线差异-兜底卡片 onclick 不含引号逃逸错误", "兜底卡片点击仍存在拼接引号错误")

        list_header_status_control = all(token in render_list_source for token in (
            'word-card-status-btn',
            'data-mastered-word-id=',
            'aria-pressed=',
            "toggleMastered('${w.id}')",
            "w.mastered ? '✅ 已掌握' : '🔄 学习中'",
            "this.renderStarRating(w, 'word-card-rating')",
        ))
        list_status_before_rating = render_list_source.find('word-card-status-btn') < render_list_source.find("this.renderStarRating(w, 'word-card-rating')")
        self.assert_true(
            list_header_status_control and list_status_before_rating,
            f"[{lang_name}] 列表卡片-右上角星级左侧 Label 为唯一学习状态切换入口",
            "列表右上角缺少常显可切换状态 Label、未位于星级左侧，或底部状态按钮未移除",
        )

        word_copy_contract = self.quality_contract["uiContracts"]["wordCopyControl"]
        similar_copy_context_enabled = "similar-word-card-title" in word_copy_contract.get("contexts", [])
        similar_copy_match = re.search(
            r"renderSimilarBlockHtml\(similarWords, targetWord\)\s*\{(.*?)\n\s*isSimilarWordSortInteractiveTarget\(",
            content,
            re.DOTALL,
        )
        similar_copy_source = similar_copy_match.group(1) if similar_copy_match else ""
        similar_copy_button_class = str(word_copy_contract.get("similarCardClass") or "")
        similar_copy_button_markup = f'class="word-copy-btn {similar_copy_button_class}"'
        similar_copy_button_immediately_after_word = bool(re.search(
            r'<span class="similar-word-text"[^>]*>.*?</span>\s*'
            + re.escape(f'<button type="button" {similar_copy_button_markup}'),
            similar_copy_source,
            re.DOTALL,
        ))
        similar_copy_structure = (
            similar_copy_context_enabled
            and bool(similar_copy_source)
            and similar_copy_button_immediately_after_word
            and all(token in similar_copy_source for token in (
                similar_copy_button_markup,
                'data-copy-word-id="${this.escapeHtml(String(w.id))}"',
                'aria-label="复制相近词条"',
                'title="复制词条"',
                'onpointerdown="event.stopPropagation()"',
                'ontouchstart="event.stopPropagation()"',
                'onkeydown="event.stopPropagation()"',
                'copyWordText(event, this.dataset.copyWordId, this)',
            ))
            and all(
                re.search(
                    rf"(?:getElementById|byId)\('{re.escape(host_id)}'\).{{0,500}}renderSimilarBlockHtml",
                    content,
                    re.DOTALL,
                )
                for host_id in word_copy_contract.get("similarCardSharedHosts", [])
            )
        )

        word_copy_structure = all(token in content for token in (
            'id="detailWordCopyBtn"',
            'class="word-copy-btn"',
            'data-copy-word-id="${this.escapeHtml(String(w.id))}"',
            'aria-label="复制词条"',
            'onpointerdown="event.stopPropagation()"',
            'copyWordText(event, this.dataset.copyWordId, this)',
            'copyWordText(event, null, this)',
        ))
        word_copy_behavior = all(token in content for token in (
            'async copyWordText(event, wordId = null, button = null)',
            "navigator.clipboard.writeText(text)",
            "document.createElement('textarea')",
            "document.execCommand('copy')",
            "button.textContent = '✓';",
            "button.classList.add('copied');",
            "this.showToast(`✅ 已复制：${text}`)",
        ))
        word_copy_css = bool(re.search(
            r'\.word-copy-btn\s*\{[^}]*flex:\s*0\s+0\s+18px;[^}]*width:\s*18px;[^}]*height:\s*18px;[^}]*font:\s*700\s+12px/1',
            content,
            re.DOTALL,
        )) and '.word-copy-btn.copied' in content and bool(re.search(
            r'\.word-title-group\s*\{[^}]*gap:\s*6px;', content, re.DOTALL
        )) and bool(re.search(
            r'\.detail-title-group\s*\{[^}]*gap:\s*5px;', content, re.DOTALL
        )) and bool(re.search(
            r'\.similar-word-copy-btn\s*\{[^}]*align-self:\s*center;', content, re.DOTALL
        ))
        self.assert_true(
            word_copy_structure and similar_copy_structure and word_copy_behavior and word_copy_css,
            f"[{lang_name}] 词条复制-列表、详情及相近卡标题右侧紧凑按钮与事件隔离",
            "列表、详情或相近卡缺少镜像复制按钮，或相近卡按钮未紧邻词条、未复用 word-only 复制、未隔离跳转/拖动/键盘事件",
        )

        # ---------------------------------------------------------------------
        # 触发语言专属特有检测点
        # ---------------------------------------------------------------------
        if profile["secondary_field"]:
            self.test_secondary_meaning_specific(content, lang_name)

    def test_secondary_meaning_specific(self, content, lang_name):
        profile = LANGUAGE_PROFILES[lang_name]
        language_label = f"{lang_name}专属"
        field = profile["secondary_field"]
        title = profile["secondary_title"]
        input_id = profile["secondary_input_id"]
        title_badge, compact_badge = profile["secondary_badges"]
        field_pascal = field[0].upper() + field[1:]
        field_variable = field[0].lower() + field[1:]
        print("\n  --------------------------------------------------")
        print(f"  >>> [{language_label}特有测试项] 针对第二释义 ({field}) 进行深度检测...")
        print("  --------------------------------------------------")

        has_secondary_badge_css = f'.{compact_badge}' in content and f'.{title_badge}' in content and 'background:' in content
        self.assert_true(has_secondary_badge_css, f"[{language_label}] 样式-第二释义 Badge CSS 配置", f"缺少 {compact_badge}/{title_badge} 样式规则")

        has_list_secondary_badge = field in content and f'class="{title_badge}"' in content
        self.assert_true(has_list_secondary_badge, f"[{language_label}] 结构-列表标题支持渲染 {field}", f"renderWordList 模版中缺少 {field} 的第二释义 Badge")

        has_detail_secondary_badge = 'detailMeaning' in content and 'cardBackMeaning' in content and f'word.{field}' in content
        self.assert_true(has_detail_secondary_badge, f"[{language_label}] 交互-详情与复习背面展示 {field}", f"showDetailModal 或 renderCurrentCard 中缺少 word.{field}")

        has_similar_secondary_badge = 'renderSimilarBlockHtml' in content and f'w.{field}' in content
        self.assert_true(has_similar_secondary_badge, f"[{language_label}] 交互-相近表达卡片包含 {field}", f"renderSimilarBlockHtml 中缺少 w.{field} 展示")

        m = re.search(r'const samples = (\[.*?\]);', content, re.DOTALL)
        secondary_meaning_complete = True
        if m:
            try:
                import json
                samples_data = json.loads(m.group(1), strict=False)
                for item in samples_data:
                    if not item.get(field, '') and not self.spreadsheet_import_allows_empty(item, field, profile['code']):
                        secondary_meaning_complete = False
                        print(f"  ⚠️ [{language_label}] 发现缺失 {field} 的卡片: ID={item.get('id')} Word={item.get('word')}")
            except Exception as err:
                secondary_meaning_complete = False
                print(f"  ⚠️ [{language_label}] 解析 samples JSON 失败: {err}")

        self.assert_true(secondary_meaning_complete, f"[{language_label}] 数据集-第二释义完整且表格保真来源空值例外受控", f"存在未包含 {field} 且未获来源契约豁免的内置卡片")

        has_expected_tts = f"utterance.lang = '{profile['tts']}';" in content
        self.assert_true(has_expected_tts, f"[{language_label}] 语音-speakWord 发音引擎语言设置为 {profile['tts']}", f"utterance.lang 未设置为 {profile['tts']}，导致发音引擎失效或读错")

        editable_secondary_meaning = all(token in content for token in (
            f'<label class="form-label" for="{input_id}">{title}</label>',
            f'id="{input_id}"',
            f"const {field_variable}Input = document.getElementById('{input_id}');",
            f"{field_variable}Input.value = word.{field} || '';",
            f"const {field_variable} = String(draft.{field} || '').trim();",
            f'{field},',
        ))
        self.assert_true(editable_secondary_meaning, f"[{language_label}] 编辑弹窗-{title}支持回填、修改、清空与保存", f"编辑弹窗缺少 {input_id}，或 {field} 未接入回填/保存流程")

        searches_secondary_meaning = all(token in content for token in (
            f'this.normalizeMainSearchText(word.{field}).includes(q)',
            f"return {{ rank: 2, field: '{field}', exampleIndex: -1 }};",
            f'this.highlightSearchMatch(w.{field})',
        ))
        search_hint_mentions_secondary = f'placeholder="{profile["search_hint"]}"' in content
        self.assert_true(
            searches_secondary_meaning and search_hint_mentions_secondary,
            f"[{language_label}] 主搜索-支持按 {field} 筛选卡片",
            f"getSearchFilteredWords 未将 {field} 纳入匹配，或搜索提示未说明支持{title}",
        )

    def test_browser_interactions(self, filepath, lang_name):
        """在真实浏览器中执行 JS 并点击核心控件，防止静态字符串断言假通过。"""
        print("\n  --------------------------------------------------")
        print(f"  >>> [{lang_name}] 真实浏览器交互测试（Selenium + Chrome）...")
        print("  --------------------------------------------------")

        driver = None
        browser_profile = None
        profile = LANGUAGE_PROFILES[lang_name]
        lang_code = profile["code"]
        other_lang = next(iter({"kr", "jp", "en", "work"} - {lang_code}))
        secondary_field = profile["secondary_field"]
        secondary_title = profile["secondary_title"]
        secondary_input_id = profile["secondary_input_id"]
        has_secondary_meaning = bool(secondary_field)
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            from selenium.webdriver.common.by import By
            from selenium.webdriver.common.keys import Keys
            from selenium.webdriver.support.ui import WebDriverWait
            from selenium.webdriver.support import expected_conditions as EC

            options = Options()
            options.add_argument('--headless=new')
            options.add_argument('--disable-gpu')
            options.add_argument('--disable-crash-reporter')
            options.add_argument('--no-first-run')
            options.add_argument('--no-default-browser-check')
            options.add_argument('--no-sandbox')
            options.add_argument('--disable-dev-shm-usage')
            options.add_argument('--disable-software-rasterizer')
            options.add_argument('--disable-background-networking')
            options.add_argument('--window-size=430,932')
            browser_profile_root = PROJECT_ROOT / 'scratch'
            browser_profile_root.mkdir(exist_ok=True)
            browser_profile = tempfile.TemporaryDirectory(
                prefix='selenium-vocab-',
                dir=browser_profile_root,
                ignore_cleanup_errors=True,
            )
            options.add_argument(f'--user-data-dir={browser_profile.name}')
            options.set_capability('goog:loggingPrefs', {'browser': 'ALL'})
            driver = webdriver.Chrome(options=options)
            driver.get(Path(filepath).resolve().as_uri())
            WebDriverWait(driver, 20).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, '#wordList .word-card, #wordList .empty-state'))
            )
            time.sleep(0.5)

            if lang_code == 'work':
                work_seed_profile = self.quality_contract['languageProfiles']['standalone_work_vocab.html']
                work_seed_count = int(work_seed_profile['builtInWordCount'])
                work_seed_kind = work_seed_profile['seedImport']['sourceKind']
                work_initial_seed = driver.execute_script("""
                    const expectedCount = Number(arguments[0]);
                    const expectedSourceKind = String(arguments[1]);
                    const app = window.app;
                    const stored = JSON.parse(localStorage.getItem(app?.STORAGE_KEY) || '[]');
                    return Boolean(app)
                      && app.constructor?.name === 'WorkVocabApp'
                      && app.RESOURCE_LANGUAGE === 'work'
                      && Array.isArray(app.words)
                      && app.words.length === expectedCount
                      && app.words.every(word => word?.sourceKind === expectedSourceKind && word?.mastered === false)
                      && Array.isArray(stored)
                      && stored.length === expectedCount
                      && stored.every(word => word?.sourceKind === expectedSourceKind && word?.mastered === false)
                      && Number(document.getElementById('count-all')?.textContent) === expectedCount
                      && Number(document.getElementById('count-learning')?.textContent) === expectedCount
                      && Boolean(document.querySelector('#wordList .word-card'))
                      && !document.querySelector('#wordList .empty-state');
                """, work_seed_count, work_seed_kind)
                self.assert_true(
                    work_initial_seed,
                    '[工作术语] 浏览器表格种子-首次打开 2732 条且全部保持学习中并持久化',
                    'WORK 首次打开未完整装载独立表格种子、学习状态/统计不一致或错误显示空状态',
                )
                work_seed_migration = driver.execute_script("""
                    const app = window.app;
                    const originalWords = JSON.parse(JSON.stringify(app.words));
                    const originalDeleted = JSON.parse(JSON.stringify(app.getDeletedRecords()));
                    const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                    const sourceKind = String(arguments[0]);
                    const expectedSeedCount = Number(arguments[1]);
                    const target = originalWords.find(word => word?.sourceKind === sourceKind);
                    const collisionTarget = originalWords.find(word => word?.sourceKind === sourceKind && word.id !== target?.id);
                    const upgradeTarget = originalWords.find(word => word?.sourceKind === sourceKind && ![target?.id, collisionTarget?.id].includes(word.id));
                    const protectedTarget = originalWords.find(word => word?.sourceKind === sourceKind && ![target?.id, collisionTarget?.id, upgradeTarget?.id].includes(word.id));
                    const deletedTarget = originalWords.find(word => word?.sourceKind === sourceKind && ![target?.id, collisionTarget?.id, upgradeTarget?.id, protectedTarget?.id].includes(word.id));
                    if (!target || !collisionTarget || !upgradeTarget || !protectedTarget || !deletedTarget) return {setup:false};
                    const deepCopy = value => JSON.parse(JSON.stringify(value));
                    const legacyCards = [
                      {
                        id:'work_legacy_same_a', word:target.word, reading:'[legacy-a]', meaning:'历史同词释义 A',
                        enMeaning:'legacy A', partOfSpeech:'名词', tags:['legacy-a'], mastered:true, rating:4,
                        createdAt:11, updatedAt:12, manualSimilarWordIds:['work_legacy_unrelated'],
                        hiddenSimilarWordIds:[], autoSimilarWordIds:[], examples:[{example:'legacy A example', trans:'旧例句 A'}]
                      },
                      {
                        id:'work_legacy_same_b', word:target.word, reading:'[legacy-b]', meaning:'历史同词释义 B',
                        enMeaning:'legacy B', partOfSpeech:'短语', tags:['legacy-b'], mastered:false, rating:2,
                        createdAt:21, updatedAt:22, manualSimilarWordIds:[], hiddenSimilarWordIds:[],
                        autoSimilarWordIds:[], examples:[{example:'legacy B example', trans:'旧例句 B'}]
                      },
                      {
                        id:'work_legacy_unrelated', word:'历史非同词卡', reading:'[历史卡]', meaning:'历史独立释义',
                        enMeaning:'legacy unrelated', partOfSpeech:'名词', tags:['legacy-unrelated'], mastered:true, rating:5,
                        createdAt:31, updatedAt:32, manualSimilarWordIds:['work_legacy_same_a'],
                        hiddenSimilarWordIds:[], autoSimilarWordIds:[], examples:[{example:'legacy unrelated', trans:'旧独立例句'}]
                      }
                    ];
                    const expectedLegacy = Object.fromEntries(legacyCards.map(word => [word.id, deepCopy(word)]));
                    let result = {setup:true};
                    try {
                      app.words = originalWords.filter(word => String(word.id) !== String(target.id)).concat(deepCopy(legacyCards));
                      app.saveDeletedRecords({
                        work_deleted_same_word:{id:'work_deleted_same_word', word:target.word, deletedAt:1}
                      });
                      app.savePendingCloudChanges({});
                      SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                      app.refreshWordFingerprints();
                      app.loadSampleData(false);

                      const pendingAfterMerge = app.getPendingCloudChanges();
                      const deletedAfterMerge = app.getDeletedRecords();
                      const storedAfterMerge = JSON.parse(SafeStorage.getItem(app.STORAGE_KEY) || '[]');
                      const legacyUnchanged = legacyCards.every(expected => {
                        const actual = app.words.find(word => String(word.id) === expected.id);
                        return JSON.stringify(actual) === JSON.stringify(expectedLegacy[expected.id]);
                      });
                      const storedLegacyUnchanged = legacyCards.every(expected => {
                        const actual = storedAfterMerge.find(word => String(word.id) === expected.id);
                        return JSON.stringify(actual) === JSON.stringify(expectedLegacy[expected.id]);
                      });
                      const sameWordIds = app.words.filter(word => word.word === target.word).map(word => String(word.id)).sort();
                      const firstPassCount = app.words.length;
                      const firstPassSnapshot = JSON.stringify(app.words);
                      app.loadSampleData(false);
                      const secondPassCount = app.words.length;
                      const secondPassSnapshot = JSON.stringify(app.words);

                      const collisionLegacy = {
                        id:collisionTarget.id, word:'历史稳定 ID 冲突卡', reading:'[collision]', meaning:'不得覆盖的历史冲突释义',
                        enMeaning:'legacy collision', partOfSpeech:'名词', tags:['collision'], mastered:true, rating:5,
                        createdAt:41, updatedAt:42, manualSimilarWordIds:[], hiddenSimilarWordIds:[], autoSimilarWordIds:[],
                        examples:[{example:'collision example', trans:'冲突旧例句'}]
                      };
                      app.words = app.words.filter(word => String(word.id) !== String(collisionTarget.id)).concat(deepCopy(collisionLegacy));
                      app.savePendingCloudChanges({});
                      SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                      app.refreshWordFingerprints();
                      const collisionCountBefore = app.words.length;
                      app.loadSampleData(false);
                      const collisionActual = app.words.find(word => String(word.id) === String(collisionTarget.id));
                      const collisionPending = app.getPendingCloudChanges();
                      const collisionCountAfter = app.words.length;

                      app.words = originalWords.filter(word => String(word.id) !== String(deletedTarget.id)).map(deepCopy);
                      app.saveDeletedRecords({
                        [deletedTarget.id]:{id:deletedTarget.id, word:deletedTarget.word, deletedAt:71}
                      });
                      app.savePendingCloudChanges({});
                      SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                      app.refreshWordFingerprints();
                      app.loadSampleData(false);
                      const deletedSeedStayedAbsent = app.words.length === expectedSeedCount - 1
                        && !app.words.some(word => String(word.id) === String(deletedTarget.id))
                        && !app.getPendingCloudChanges()[String(deletedTarget.id)];

                      const staleSeed = {...deepCopy(upgradeTarget), meaning:'待升级旧种子', contentRevision:0, updatedAt:51};
                      const protectedSeed = {
                        ...deepCopy(protectedTarget), meaning:'用户保护的种子释义', contentRevision:0,
                        userEditedAt:61, updatedAt:61
                      };
                      app.words = originalWords.map(word => {
                        if (String(word.id) === String(upgradeTarget.id)) return staleSeed;
                        if (String(word.id) === String(protectedTarget.id)) return protectedSeed;
                        return deepCopy(word);
                      });
                      app.saveDeletedRecords({});
                      app.savePendingCloudChanges({});
                      app.markPendingCloudChanges([protectedTarget.id], 61, 'user');
                      SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                      app.refreshWordFingerprints();
                      app.loadSampleData(false);
                      const upgradedSeed = app.words.find(word => String(word.id) === String(upgradeTarget.id));
                      const stillProtectedSeed = app.words.find(word => String(word.id) === String(protectedTarget.id));
                      const revisionPending = app.getPendingCloudChanges();

                      result = {
                        ...result,
                        firstPassCount,
                        expectedCount:expectedSeedCount + legacyCards.length,
                        allLegacyUnchanged:legacyUnchanged,
                        storedLegacyUnchanged,
                        sameWordIds,
                        targetSeedPresent:app.words.some(word => String(word.id) === String(target.id)),
                        noLegacyTombstones:legacyCards.every(word => !deletedAfterMerge[word.id]),
                        noLegacyPending:legacyCards.every(word => !pendingAfterMerge[word.id]),
                        targetQueuedAsSystem:app.getPendingCloudMeta(pendingAfterMerge[String(target.id)]).source === 'system',
                        wordTombstoneDidNotBlockSeed:deletedAfterMerge.work_deleted_same_word?.word === target.word,
                        idempotent:firstPassCount === secondPassCount && firstPassSnapshot === secondPassSnapshot,
                        collisionCountStable:collisionCountBefore === collisionCountAfter,
                        collisionProtected:collisionCountBefore === firstPassCount
                          && JSON.stringify(collisionActual) === JSON.stringify(collisionLegacy)
                          && !collisionPending[String(collisionTarget.id)],
                        deletedSeedStayedAbsent,
                        staleSeedUpgraded:upgradedSeed?.meaning === upgradeTarget.meaning
                          && Number(upgradedSeed?.contentRevision || 0) === Number(upgradeTarget.contentRevision || 0)
                          && app.getPendingCloudMeta(revisionPending[String(upgradeTarget.id)]).source === 'system',
                        editedSeedProtected:stillProtectedSeed?.meaning === protectedSeed.meaning
                          && stillProtectedSeed?.userEditedAt === protectedSeed.userEditedAt
                          && app.getPendingCloudMeta(revisionPending[String(protectedTarget.id)]).source === 'user'
                      };
                    } finally {
                      app.words = originalWords;
                      app.saveDeletedRecords(originalDeleted);
                      app.savePendingCloudChanges(originalPending);
                      SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(originalWords));
                      app.refreshWordFingerprints();
                      app.renderWordList();
                      app.updateStats();
                    }
                    return result;
                """, work_seed_kind, work_seed_count)
                expected_same_word_ids = sorted(['work_legacy_same_a', 'work_legacy_same_b', 'work_benkyou_0001'])
                self.assert_true(
                    bool(
                        work_seed_migration
                        and work_seed_migration.get('setup')
                        and work_seed_migration.get('firstPassCount') == work_seed_migration.get('expectedCount') == work_seed_count + 3
                        and work_seed_migration.get('allLegacyUnchanged')
                        and work_seed_migration.get('storedLegacyUnchanged')
                        and work_seed_migration.get('sameWordIds') == expected_same_word_ids
                        and work_seed_migration.get('targetSeedPresent')
                        and work_seed_migration.get('noLegacyTombstones')
                        and work_seed_migration.get('noLegacyPending')
                        and work_seed_migration.get('targetQueuedAsSystem')
                        and work_seed_migration.get('wordTombstoneDidNotBlockSeed')
                        and work_seed_migration.get('idempotent')
                        and work_seed_migration.get('collisionCountStable')
                        and work_seed_migration.get('collisionProtected')
                        and work_seed_migration.get('deletedSeedStayedAbsent')
                        and work_seed_migration.get('staleSeedUpgraded')
                        and work_seed_migration.get('editedSeedProtected')
                    ),
                    '[工作术语] 浏览器种子迁移-同词旧卡、无元数据旧卡、ID 冲突、墓碑、幂等与修订保护',
                    f'WORK 表格种子迁移仍可能覆盖/丢弃历史用户卡或破坏稳定 ID：{work_seed_migration}',
                )
                driver.execute_script("""
                    const app = window.app;
                    const now = Date.now();
                    app.words = Array.from({length:60}, (_, index) => {
                      const number = index + 1;
                      return {
                        id:`work_browser_fixture_${number}`,
                        word:`워크용어${number}`,
                        reading:`[워크용어${number}]`,
                        pronunciationNote:number % 3 === 0 ? `발음 메모 ${number}` : '',
                        meaning:`n. 工作术语浏览器测试释义 ${number}`,
                        enMeaning:`work term ${number}`,
                        partOfSpeech:number % 2 === 0 ? '名词' : '短语',
                        tags:number % 4 === 0 ? ['browser-tag'] : [],
                        userNote:number % 5 === 0 ? `说明 ${number}` : '',
                        mastered:number % 2 === 0,
                        rating:number % 6,
                        createdAt:now - number * 1000,
                        updatedAt:now - number * 1000,
                        reviewCount:0,
                        manualSimilarWordIds:[],
                        autoSimilarWordIds:[],
                        examples:[1, 2, 3].map(exampleNumber => ({
                          example:`워크 용어 ${number} 예문 ${exampleNumber}.`,
                          trans:`工作术语 ${number} 的例句 ${exampleNumber}。`
                        }))
                      };
                    });
                    SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                    app.refreshWordFingerprints();
                    app.currentFilter = 'learning';
                    app.currentPage = 1;
                    app.renderWordList();
                    app.updateStats();
                """)

            if lang_name == '英语':
                en_initial_empty = driver.execute_script("""
                    const app = window.app;
                    return Boolean(app)
                      && Array.isArray(app.words)
                      && app.words.length === 0
                      && Number(document.getElementById('count-all')?.textContent) === 0
                      && Number(document.getElementById('count-learning')?.textContent) === 0
                      && Boolean(document.querySelector('#wordList .empty-state'));
                """)
                self.assert_true(
                    en_initial_empty,
                    '[英语] 浏览器空词库-首次打开显示 0 条与明确空状态且不递归补回样本',
                    'EN 首次打开仍含内置词、统计不为 0、没有空状态或空样本触发递归渲染',
                )

                driver.execute_script("""
                    const app = window.app;
                    const retiredOne = {id:'en_user_1', word:'actually', reading:'[old]', meaning:'旧内置词一', partOfSpeech:'副词', tags:[], examples:[]};
                    const retiredTwenty = {id:'en_user_20', word:'get used to', reading:'[old]', meaning:'旧内置词二十', partOfSpeech:'短语动词', tags:[], examples:[]};
                    const retainedUserWord = {
                      id:'en_custom_retained', word:'custom retained', reading:'[ˈkʌstəm]',
                      meaning:'adj. 用户新增且应保留的', krMeaning:'사용자 추가', partOfSpeech:'形容词',
                      tags:[], mastered:false, rating:0, createdAt:Date.now(), manualSimilarWordIds:[], autoSimilarWordIds:[],
                      examples:[{jp:'This custom word must remain.', cn:'这个用户词必须保留。'}]
                    };
                    localStorage.setItem(app.STORAGE_KEY, JSON.stringify([retiredOne, retainedUserWord, retiredTwenty]));
                    localStorage.removeItem(app.DELETED_KEY);
                    localStorage.removeItem(app.PENDING_CLOUD_KEY);
                """)
                driver.refresh()
                WebDriverWait(driver, 20).until(
                    EC.presence_of_element_located((By.CSS_SELECTOR, '#wordList .word-card'))
                )
                time.sleep(0.3)
                en_retired_cache_result = driver.execute_script("""
                    const app = window.app;
                    const retiredIds = Array.from({length:20}, (_, index) => `en_user_${index + 1}`);
                    const deleted = app.getDeletedRecords();
                    const pending = app.getPendingCloudChanges();
                    const stored = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]');
                    return {
                      onlyCustomRemains: app.words.length === 1 && app.words[0]?.id === 'en_custom_retained',
                      storedOnlyCustom: stored.length === 1 && stored[0]?.id === 'en_custom_retained',
                      allTombstoned: retiredIds.every(id => deleted[id] && deleted[id].id === id),
                      allPending: retiredIds.every(id => pending[id]),
                      noRetiredCard: !document.querySelector('#wordList [data-id^="en_user_"]'),
                    };
                """)
                self.assert_true(
                    bool(
                        en_retired_cache_result
                        and en_retired_cache_result.get('onlyCustomRemains')
                        and en_retired_cache_result.get('storedOnlyCustom')
                        and en_retired_cache_result.get('allTombstoned')
                        and en_retired_cache_result.get('allPending')
                        and en_retired_cache_result.get('noRetiredCard')
                    ),
                    '[英语] 浏览器迁移-旧 20 条稳定 ID 被移除并写墓碑，其他用户词完整保留',
                    f'EN 旧缓存迁移、墓碑或用户词保留不完整：{en_retired_cache_result}',
                )

                driver.execute_script("""
                    const app = window.app;
                    const now = Date.now();
                    app.words = Array.from({length:60}, (_, index) => {
                      const number = index + 1;
                      return {
                        id:`en_browser_fixture_${number}`,
                        word:`fx${number}`,
                        reading:`[fɪks ${number}]`,
                        pronunciationNote:number % 3 === 0 ? `pronunciation note ${number}` : '',
                        meaning:`n. browser fixture meaning ${number}`,
                        krMeaning:`한${number}`,
                        partOfSpeech:number % 2 === 0 ? '名词' : '短语',
                        tags:number % 4 === 0 ? ['browser-tag'] : [],
                        userNote:number % 5 === 0 ? `user note ${number}` : '',
                        mastered:number % 2 === 0,
                        rating:number % 6,
                        createdAt:now - number * 1000,
                        updatedAt:now - number * 1000,
                        reviewCount:0,
                        manualSimilarWordIds:[],
                        autoSimilarWordIds:[],
                        examples:[1, 2, 3].map(exampleNumber => ({
                          jp:`Browser fixture ${number} example ${exampleNumber}.`,
                          cn:`浏览器测试词 ${number} 的例句 ${exampleNumber}。`
                        }))
                      };
                    });
                    SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(app.words));
                    app.refreshWordFingerprints();
                    app.currentFilter = 'learning';
                    app.currentPage = 1;
                    app.renderWordList();
                    app.updateStats();
                """)

            required_methods = (
                'toggleTheme', 'openWordModal', 'showDetailModal', 'switchTab',
                'syncWithSupabase', 'mergeCloudRows', 'submitCloudAuth',
                'openResourceLibrary', 'handleResourceFiles', 'deleteResourceFile',
                'copyWordText'
            )
            app_ready = driver.execute_script(
                "return !!window.app && arguments[0].every("
                "name => typeof window.app[name] === 'function');",
                list(required_methods),
            )
            self.assert_true(
                app_ready,
                f"[{lang_name}] 浏览器运行期-window.app 初始化且核心交互方法可调用",
                "window.app 未正确实例化，或 toggleTheme/openWordModal/showDetailModal/switchTab 缺失",
            )

            word_copy_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const app = window.app;
                  const originalExecCommand = document.execCommand;
                  const originalShowToast = app.showToast;
                  const originalHandleSimilarWordCardClick = app.handleSimilarWordCardClick;
                  const originalStartSimilarWordSort = app.startSimilarWordSort;
                  const clipboardDescriptor = Object.getOwnPropertyDescriptor(navigator, 'clipboard');
                  const reviewHost = document.getElementById('cardBackSimilarBlock');
                  const flashcard = document.getElementById('flashcard');
                  const originalReviewHtml = reviewHost?.innerHTML || '';
                  const originalReviewFlipped = flashcard?.classList.contains('is-flipped') === true;
                  let copiedText = '';
                  let lastToast = '';
                  let similarCardClickCount = 0;
                  let similarSortStartCount = 0;
                  let detailSimilarButton = null;
                  let reviewSimilarButton = null;
                  try {
                    Object.defineProperty(navigator, 'clipboard', {
                      configurable: true,
                      value: { writeText: async text => { copiedText = String(text); } },
                    });
                    document.execCommand = command => {
                      const textarea = document.querySelector('textarea[aria-hidden="true"]');
                      if (command === 'copy' && textarea) copiedText = textarea.value;
                      return command === 'copy';
                    };
                    app.showToast = message => { lastToast = String(message); };
                    app.handleSimilarWordCardClick = function(...args) {
                      similarCardClickCount += 1;
                      return originalHandleSimilarWordCardClick.apply(app, args);
                    };
                    app.startSimilarWordSort = function(...args) {
                      similarSortStartCount += 1;
                      return originalStartSimilarWordSort.apply(app, args);
                    };
                    app.renderWordList();
                    const listButton = document.querySelector('#wordList .word-card .word-copy-btn');
                    const listCard = listButton?.closest('.word-card');
                    const listWord = app.words.find(word => String(word.id) === String(listCard?.dataset.id));
                    const similarWord = app.words.find(word =>
                      word && String(word.id) !== String(listWord?.id) && String(word.word || '').trim()
                    );
                    const detailWasClosed = !document.getElementById('detailModal')?.classList.contains('active');
                    listButton?.click();
                    await new Promise(resolve => setTimeout(resolve, 25));
                    const listResult = Boolean(listButton && listWord)
                      && copiedText === String(listWord.word)
                      && listButton.textContent === '✓'
                      && listButton.classList.contains('copied')
                      && detailWasClosed
                      && !document.getElementById('detailModal')?.classList.contains('active');

                    copiedText = '';
                    if (listWord) app.showDetailModal(listWord.id);
                    const detailButton = document.getElementById('detailWordCopyBtn');
                    detailButton?.click();
                    await new Promise(resolve => setTimeout(resolve, 25));
                    const detailResult = Boolean(detailButton && listWord)
                      && copiedText === String(listWord.word)
                      && detailButton.textContent === '✓'
                      && detailButton.classList.contains('copied')
                      && document.getElementById('detailModal')?.classList.contains('active')
                      && String(app.currentDetailWordId) === String(listWord.id)
                      && lastToast === `✅ 已复制：${listWord.word}`;

                    copiedText = '';
                    lastToast = '';
                    const detailSimilarHost = document.getElementById('detailSimilarBlock');
                    const originalDetailSimilarHtml = detailSimilarHost?.innerHTML || '';
                    if (detailSimilarHost && listWord && similarWord) {
                      detailSimilarHost.innerHTML = app.renderSimilarBlockHtml([similarWord], listWord);
                    }
                    detailSimilarButton = detailSimilarHost?.querySelector('.similar-word-copy-btn');
                    const detailSimilarWordText = detailSimilarButton?.previousElementSibling;
                    detailSimilarButton?.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true }));
                    detailSimilarButton?.click();
                    await new Promise(resolve => setTimeout(resolve, 25));
                    const detailSimilarResult = Boolean(detailSimilarButton && similarWord)
                      && detailSimilarWordText?.classList.contains('similar-word-text') === true
                      && detailSimilarWordText?.nextElementSibling === detailSimilarButton
                      && String(detailSimilarButton.dataset.copyWordId) === String(similarWord.id)
                      && copiedText === String(similarWord.word)
                      && detailSimilarButton.textContent === '✓'
                      && detailSimilarButton.classList.contains('copied')
                      && document.getElementById('detailModal')?.classList.contains('active')
                      && String(app.currentDetailWordId) === String(listWord.id)
                      && lastToast === `✅ 已复制：${similarWord.word}`
                      && similarCardClickCount === 0
                      && similarSortStartCount === 0;
                    if (detailSimilarHost) detailSimilarHost.innerHTML = originalDetailSimilarHtml;
                    app.closeDetailModal();

                    copiedText = '';
                    lastToast = '';
                    if (reviewHost && listWord && similarWord) {
                      reviewHost.innerHTML = app.renderSimilarBlockHtml([similarWord], listWord);
                    }
                    if (flashcard) flashcard.classList.add('is-flipped');
                    reviewSimilarButton = reviewHost?.querySelector('.similar-word-copy-btn');
                    const reviewSimilarWordText = reviewSimilarButton?.previousElementSibling;
                    reviewSimilarButton?.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, cancelable: true }));
                    reviewSimilarButton?.click();
                    await new Promise(resolve => setTimeout(resolve, 25));
                    const reviewSimilarResult = Boolean(reviewSimilarButton && similarWord)
                      && reviewSimilarWordText?.classList.contains('similar-word-text') === true
                      && reviewSimilarWordText?.nextElementSibling === reviewSimilarButton
                      && String(reviewSimilarButton.dataset.copyWordId) === String(similarWord.id)
                      && copiedText === String(similarWord.word)
                      && reviewSimilarButton.textContent === '✓'
                      && reviewSimilarButton.classList.contains('copied')
                      && flashcard?.classList.contains('is-flipped') === true
                      && !document.getElementById('detailModal')?.classList.contains('active')
                      && lastToast === `✅ 已复制：${similarWord.word}`
                      && similarCardClickCount === 0
                      && similarSortStartCount === 0;
                    done({listResult, detailResult, detailSimilarResult, reviewSimilarResult});
                  } catch (error) {
                    done({error: String(error && (error.stack || error.message) || error)});
                  } finally {
                    [detailSimilarButton, reviewSimilarButton].forEach(button => {
                      if (button?._copyFeedbackTimer) clearTimeout(button._copyFeedbackTimer);
                    });
                    app.closeDetailModal();
                    if (reviewHost) reviewHost.innerHTML = originalReviewHtml;
                    if (flashcard) flashcard.classList.toggle('is-flipped', originalReviewFlipped);
                    app.handleSimilarWordCardClick = originalHandleSimilarWordCardClick;
                    app.startSimilarWordSort = originalStartSimilarWordSort;
                    app.showToast = originalShowToast;
                    document.execCommand = originalExecCommand;
                    if (clipboardDescriptor) {
                      Object.defineProperty(navigator, 'clipboard', clipboardDescriptor);
                    } else {
                      delete navigator.clipboard;
                    }
                  }
                })();
            """)
            self.assert_true(
                bool(
                    word_copy_result
                    and not word_copy_result.get('error')
                    and all(word_copy_result.get(key) for key in (
                        'listResult', 'detailResult', 'detailSimilarResult', 'reviewSimilarResult'
                    ))
                ),
                f"[{lang_name}] 浏览器词条复制-列表/详情/相近卡复制原词且父级跳转拖动完全隔离",
                f"复制按钮未复制纯词条、未显示勾号反馈，或相近卡误触发详情跳转/拖动/翻面：{word_copy_result}",
            )

            search_all_status_result = driver.execute_script("""
                const app = window.app;
                const searchInput = document.getElementById('searchInput');
                const activeMainFilter = () => document.querySelector('#filterPills .pill-btn.active')?.dataset.filter || '';
                const originalState = {
                  words: app.words,
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchMainFilterBeforeSearch: app.searchMainFilterBeforeSearch,
                  searchPageBeforeSearch: app.searchPageBeforeSearch,
                  selectedPartOfSpeech: new Set(app.selectedPartOfSpeech || []),
                  selectedTags: new Set(app.selectedTags || []),
                  currentPage: app.currentPage,
                  inputValue: searchInput?.value || '',
                };
                try {
                  app.words = [
                    {id:'search_all_learning', word:'跨状态搜索词', reading:'', meaning:'学习中结果', partOfSpeech:'名词', tags:['保留Tag'], mastered:false, rating:0, examples:[]},
                    {id:'search_all_mastered', word:'跨状态搜索词', reading:'', meaning:'已掌握结果', partOfSpeech:'名词', tags:['保留Tag'], mastered:true, rating:0, examples:[]},
                  ];
                  app.subFilter = 'all';
                  app.selectedPartOfSpeech = new Set(['名词']);
                  app.selectedTags = new Set(['保留Tag']);
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  app.setMainFilter('learning');
                  app.currentPage = 4;
                  if (searchInput) searchInput.value = '跨状态搜索词';
                  app.onSearchInput('跨状态搜索词');
                  const visibleIds = Array.from(document.querySelectorAll('#wordList .word-card')).map(card => card.dataset.id);
                  const switchedToAll = app.currentFilter === 'all'
                    && activeMainFilter() === 'all'
                    && app.searchMainFilterBeforeSearch === 'learning'
                    && app.searchPageBeforeSearch === 4
                    && app.currentPage === 1;
                  const searchesBothStatuses = visibleIds.includes('search_all_learning')
                    && visibleIds.includes('search_all_mastered')
                    && visibleIds.length === 2;
                  app.currentPage = 3;
                  if (searchInput) searchInput.value = '跨状态搜索';
                  app.onSearchInput('跨状态搜索');
                  const continuedTypingKeepsOrigin = app.currentFilter === 'all'
                    && activeMainFilter() === 'all'
                    && app.searchMainFilterBeforeSearch === 'learning'
                    && app.searchPageBeforeSearch === 4
                    && app.currentPage === 1;
                  const secondaryFiltersPreserved = app.subFilter === 'all'
                    && app.selectedPartOfSpeech.has('名词')
                    && app.selectedPartOfSpeech.size === 1
                    && app.selectedTags.has('保留Tag')
                    && app.selectedTags.size === 1;
                  app.clearSearch();
                  const clearRestoresLearning = app.currentFilter === 'learning'
                    && activeMainFilter() === 'learning'
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null
                    && app.searchQuery === ''
                    && searchInput?.value === ''
                    && app.currentPage === 1;

                  app.setMainFilter('mastered');
                  app.currentPage = 5;
                  if (searchInput) searchInput.value = '跨状态搜索词';
                  app.onSearchInput('跨状态搜索词');
                  const masteredSearchStartsWithAll = app.currentFilter === 'all'
                    && activeMainFilter() === 'all'
                    && app.searchMainFilterBeforeSearch === 'mastered'
                    && app.searchPageBeforeSearch === 5;
                  if (searchInput) searchInput.value = '';
                  app.onSearchInput('');
                  const deletingInputRestoresMastered = app.currentFilter === 'mastered'
                    && activeMainFilter() === 'mastered'
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null
                    && app.currentPage === 1;

                  app.setMainFilter('all');
                  if (searchInput) searchInput.value = '跨状态搜索词';
                  app.onSearchInput('跨状态搜索词');
                  app.clearSearch();
                  const allOriginRemainsAll = app.currentFilter === 'all'
                    && activeMainFilter() === 'all'
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null;

                  app.setMainFilter('learning');
                  if (searchInput) searchInput.value = '跨状态搜索词';
                  app.onSearchInput('跨状态搜索词');
                  app.setMainFilter('mastered');
                  app.onSearchInput('跨状态搜索词');
                  const manualFilterSurvivesContinuedTyping = app.currentFilter === 'mastered'
                    && activeMainFilter() === 'mastered'
                    && app.searchMainFilterBeforeSearch === 'mastered'
                    && app.searchPageBeforeSearch === 1;
                  app.clearSearch();
                  const manualFilterBecomesRestoreTarget = app.currentFilter === 'mastered'
                    && activeMainFilter() === 'mastered'
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null
                    && app.currentPage === 1;
                  return {
                    switchedToAll,
                    searchesBothStatuses,
                    continuedTypingKeepsOrigin,
                    secondaryFiltersPreserved,
                    clearRestoresLearning,
                    masteredSearchStartsWithAll,
                    deletingInputRestoresMastered,
                    allOriginRemainsAll,
                    manualFilterSurvivesContinuedTyping,
                    manualFilterBecomesRestoreTarget,
                  };
                } finally {
                  app.words = originalState.words;
                  app.subFilter = originalState.subFilter;
                  app.selectedPartOfSpeech = originalState.selectedPartOfSpeech;
                  app.selectedTags = originalState.selectedTags;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  if (searchInput) searchInput.value = originalState.inputValue;
                  app.setMainFilter(originalState.currentFilter);
                  app.searchQuery = originalState.searchQuery;
                  app.searchMainFilterBeforeSearch = originalState.searchMainFilterBeforeSearch;
                  app.searchPageBeforeSearch = originalState.searchPageBeforeSearch;
                  app.currentPage = originalState.currentPage;
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(search_all_status_result and all(search_all_status_result.values())),
                f"[{lang_name}] 浏览器搜索-首次覆盖全部、清空恢复来源且手动 Label 优先",
                f"搜索首次切换、来源恢复、持续输入、次级筛选或手动 Label 优先逻辑异常：{search_all_status_result}",
            )

            case_insensitive_search_result = driver.execute_script("""
                const app = window.app;
                const searchInput = document.getElementById('searchInput');
                const visibleIds = () => Array.from(document.querySelectorAll('#wordList .word-card')).map(card => card.dataset.id);
                const originalState = {
                  words: app.words,
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchMainFilterBeforeSearch: app.searchMainFilterBeforeSearch,
                  searchPageBeforeSearch: app.searchPageBeforeSearch,
                  selectedPartOfSpeech: new Set(app.selectedPartOfSpeech || []),
                  selectedTags: new Set(app.selectedTags || []),
                  currentPage: app.currentPage,
                  pageSize: app.pageSize,
                  inputValue: searchInput?.value || '',
                };
                const target = {
                  id: 'case_insensitive_target',
                  word: 'affinity',
                  reading: '[MiXeDRead]',
                  meaning: 'CaseSensitiveMeaning',
                  krMeaning: 'SecondaryAffinity',
                  enMeaning: 'SecondaryAffinity',
                  partOfSpeech: '名词',
                  tags: [],
                  mastered: false,
                  rating: 0,
                  examples: [],
                };
                const decoy = {
                  id: 'case_insensitive_decoy',
                  word: 'unrelated',
                  reading: '[other]',
                  meaning: '无关结果',
                  krMeaning: '无关第二释义',
                  enMeaning: 'unrelated secondary',
                  partOfSpeech: '名词',
                  tags: [],
                  mastered: false,
                  rating: 0,
                  examples: [],
                };
                const runQuery = query => {
                  if (searchInput) searchInput.value = query;
                  app.onSearchInput(query);
                  const ids = visibleIds();
                  return ids.length === 1 && ids[0] === target.id;
                };
                try {
                  app.words = [target, decoy];
                  app.subFilter = 'all';
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.pageSize = 50;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  app.setMainFilter('all');
                  const uppercaseQueryMatchesLowercaseWord = runQuery('Affinity');
                  const lowercaseQueryMatchesMixedReading = runQuery('mixedread');
                  const uppercaseQueryMatchesMixedMeaning = runQuery('CASESENSITIVEMEANING');
                  const appClass = app.constructor?.name || '';
                  const hasSecondarySearch = appClass !== 'KrVocabApp';
                  const secondaryProfileFieldMatches = !hasSecondarySearch || runQuery('SECONDARYAFFINITY');
                  return {
                    uppercaseQueryMatchesLowercaseWord,
                    lowercaseQueryMatchesMixedReading,
                    uppercaseQueryMatchesMixedMeaning,
                    secondaryProfileFieldMatches,
                  };
                } finally {
                  app.words = originalState.words;
                  app.subFilter = originalState.subFilter;
                  app.selectedPartOfSpeech = originalState.selectedPartOfSpeech;
                  app.selectedTags = originalState.selectedTags;
                  app.pageSize = originalState.pageSize;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  if (searchInput) searchInput.value = originalState.inputValue;
                  app.setMainFilter(originalState.currentFilter);
                  app.searchQuery = originalState.searchQuery;
                  app.searchMainFilterBeforeSearch = originalState.searchMainFilterBeforeSearch;
                  app.searchPageBeforeSearch = originalState.searchPageBeforeSearch;
                  app.currentPage = originalState.currentPage;
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(case_insensitive_search_result and all(case_insensitive_search_result.values())),
                f"[{lang_name}] 浏览器搜索-单词读音释义及第二释义均忽略大小写",
                f"主搜索仍因查询或候选字段大小写不同漏掉结果：{case_insensitive_search_result}",
            )

            ranked_highlighted_search_result = driver.execute_script("""
                const secondaryField = arguments[0];
                const app = window.app;
                const searchInput = document.getElementById('searchInput');
                const visibleIds = () => Array.from(document.querySelectorAll('#wordList .word-card')).map(card => card.dataset.id);
                const makeWord = (id, overrides = {}) => ({
                  id,
                  word: '无关词条',
                  reading: '[unrelated]',
                  meaning: '无关释义',
                  krMeaning: '无关第二释义',
                  enMeaning: 'unrelated secondary',
                  partOfSpeech: '名词',
                  tags: [],
                  mastered: false,
                  rating: 0,
                  createdAt: 100,
                  examples: [{ example: '첫 번째 무관 원문', trans: '第一条无关译文' }],
                  ...overrides,
                });
                const words = [
                  makeWord('search_example_translation', {
                    createdAt: 2,
                    examples: [
                      { example: '첫 번째 번역 카드', trans: '第一条翻译卡片' },
                      { example: '두 번째 번역 카드', trans: '后续 NEEDLE 译文' },
                    ],
                  }),
                  makeWord('search_word_newer', { word: 'needleNewer', createdAt: 20 }),
                  makeWord('search_meaning', { meaning: '含有 NEEDLE 的中文释义', createdAt: 3 }),
                  makeWord('search_example_source', {
                    createdAt: 1,
                    examples: [
                      { example: '첫 번째 원문 카드', trans: '第一条原文卡片' },
                      { example: '후속 needle 원문', trans: '后续原文译文' },
                    ],
                  }),
                  makeWord('search_reading', { reading: '[NeEdLeRead]', createdAt: 4 }),
                  makeWord('search_word_older', { word: 'NeedleOlder', createdAt: 10 }),
                ];
                if (secondaryField) {
                  words.push(makeWord('search_secondary', {
                    [secondaryField]: 'Secondary NEEDLE meaning',
                    createdAt: 5,
                  }));
                }
                const originalState = {
                  words: app.words,
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchMainFilterBeforeSearch: app.searchMainFilterBeforeSearch,
                  searchPageBeforeSearch: app.searchPageBeforeSearch,
                  selectedPartOfSpeech: new Set(app.selectedPartOfSpeech || []),
                  selectedTags: new Set(app.selectedTags || []),
                  currentPage: app.currentPage,
                  pageSize: app.pageSize,
                  ratingSort: app.ratingSort,
                  inputValue: searchInput?.value || '',
                };
                try {
                  app.words = words;
                  app.subFilter = 'all';
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.pageSize = 50;
                  app.ratingSort = 'createdAsc';
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  app.setMainFilter('all');
                  if (searchInput) searchInput.value = 'NeEdLe';
                  app.onSearchInput('NeEdLe');

                  const expectedIds = [
                    'search_word_older',
                    'search_word_newer',
                    'search_reading',
                    'search_meaning',
                    ...(secondaryField ? ['search_secondary'] : []),
                    'search_example_source',
                    'search_example_translation',
                  ];
                  const ids = visibleIds();
                  const priorityAndStableOrder = JSON.stringify(ids) === JSON.stringify(expectedIds);
                  const wordHighlighted = Boolean(document.querySelector('[data-id="search_word_older"] .word-text mark.search-match-highlight'));
                  const readingHighlighted = Boolean(document.querySelector('[data-id="search_reading"] .word-reading mark.search-match-highlight'));
                  const meaningHighlighted = Boolean(document.querySelector('[data-id="search_meaning"] .word-meaning mark.search-match-highlight'));
                  const sourceCard = document.querySelector('[data-id="search_example_source"]');
                  const translationCard = document.querySelector('[data-id="search_example_translation"]');
                  const matchingLaterExamplesPreviewed = sourceCard?.querySelector('.ex-preview-text')?.textContent.includes('후속 needle 원문')
                    && translationCard?.querySelector('.ex-preview-trans')?.textContent.includes('后续 NEEDLE 译文')
                    && Boolean(sourceCard.querySelector('.ex-preview-text mark.search-match-highlight'))
                    && Boolean(translationCard.querySelector('.ex-preview-trans mark.search-match-highlight'));
                  const allVisibleMatchesHighlighted = document.querySelectorAll('#wordList mark.search-match-highlight').length >= expectedIds.length;

                  app.searchQuery = '<tag>';
                  const safeHost = document.createElement('div');
                  safeHost.innerHTML = app.highlightSearchMatch('prefix <tag> suffix');
                  const safeEscapedHighlight = safeHost.querySelector('mark')?.textContent === '<tag>' && !safeHost.querySelector('tag');
                  app.searchQuery = 'NeEdLe';
                  app.clearSearch();
                  const clearRemovesHighlight = document.querySelectorAll('#wordList mark.search-match-highlight').length === 0;
                  return {
                    priorityAndStableOrder,
                    wordHighlighted,
                    readingHighlighted,
                    meaningHighlighted,
                    matchingLaterExamplesPreviewed,
                    allVisibleMatchesHighlighted,
                    safeEscapedHighlight,
                    clearRemovesHighlight,
                  };
                } finally {
                  app.words = originalState.words;
                  app.subFilter = originalState.subFilter;
                  app.selectedPartOfSpeech = originalState.selectedPartOfSpeech;
                  app.selectedTags = originalState.selectedTags;
                  app.pageSize = originalState.pageSize;
                  app.ratingSort = originalState.ratingSort;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  if (searchInput) searchInput.value = originalState.inputValue;
                  app.setMainFilter(originalState.currentFilter);
                  app.searchQuery = originalState.searchQuery;
                  app.searchMainFilterBeforeSearch = originalState.searchMainFilterBeforeSearch;
                  app.searchPageBeforeSearch = originalState.searchPageBeforeSearch;
                  app.currentPage = originalState.currentPage;
                  app.renderWordList();
                }
            """, secondary_field or '')
            self.assert_true(
                bool(ranked_highlighted_search_result and all(ranked_highlighted_search_result.values())),
                f"[{lang_name}] 浏览器搜索-字段优先级、同级稳定排序、后续例句预览与安全高亮",
                f"主搜索排序、例句检索、命中高亮或清空恢复异常：{ranked_highlighted_search_result}",
            )

            search_page_restore_result = driver.execute_script("""
                const app = window.app;
                const searchInput = document.getElementById('searchInput');
                const pageSizeSelect = document.getElementById('pageSizeSelect');
                const activeMainFilter = () => document.querySelector('#filterPills .pill-btn.active')?.dataset.filter || '';
                const visibleIds = () => Array.from(document.querySelectorAll('#wordList .word-card')).map(card => card.dataset.id);
                const originalState = {
                  words: app.words,
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchMainFilterBeforeSearch: app.searchMainFilterBeforeSearch,
                  searchPageBeforeSearch: app.searchPageBeforeSearch,
                  selectedPartOfSpeech: new Set(app.selectedPartOfSpeech || []),
                  selectedTags: new Set(app.selectedTags || []),
                  currentPage: app.currentPage,
                  pageSize: app.pageSize,
                  ratingSort: app.ratingSort,
                  inputValue: searchInput?.value || '',
                  pageSizeValue: pageSizeSelect?.value || '',
                };
                const makeWord = (id, word, mastered, createdAt) => ({
                  id,
                  word,
                  reading: '',
                  meaning: `页码测试释义 ${id}`,
                  partOfSpeech: '名词',
                  tags: [],
                  mastered,
                  rating: 0,
                  createdAt,
                  updatedAt: createdAt,
                  examples: [],
                });
                const learningWords = Array.from({length: 180}, (_, index) =>
                  makeWord(`search_page_learning_${index + 1}`, `分页来源词${index + 1}`, false, index + 1));
                const searchHits = Array.from({length: 12}, (_, index) =>
                  makeWord(`search_page_hit_${index + 1}`, `页码搜索命中${index + 1}`, false, 1000 + index));
                const masteredWords = Array.from({length: 20}, (_, index) =>
                  makeWord(`search_page_mastered_${index + 1}`, `已掌握分页词${index + 1}`, true, 2000 + index));
                const fullWords = [...learningWords, ...searchHits, ...masteredWords];
                try {
                  app.words = fullWords;
                  app.pageSize = 10;
                  app.ratingSort = 'createdAsc';
                  app.subFilter = 'all';
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  if (searchInput) searchInput.value = '';
                  if (pageSizeSelect) pageSizeSelect.value = '10';
                  app.setMainFilter('learning');
                  app.currentPage = 18;
                  app.renderWordList();
                  const originPageRendered = app.currentPage === 18
                    && visibleIds().includes('search_page_learning_171');

                  if (searchInput) searchInput.value = '页码搜索命中';
                  app.onSearchInput('页码搜索命中');
                  const searchStartsAtFirstAndCapturesOrigin = app.currentFilter === 'all'
                    && activeMainFilter() === 'all'
                    && app.currentPage === 1
                    && app.searchPageBeforeSearch === 18
                    && app.searchMainFilterBeforeSearch === 'learning'
                    && visibleIds().includes('search_page_hit_1');

                  app.onPageJumpChange('2');
                  const searchResultPaginationKeepsOrigin = app.currentPage === 2
                    && app.searchPageBeforeSearch === 18
                    && visibleIds().includes('search_page_hit_11');

                  app.clearSearch();
                  const clearRestoresOriginPage = app.currentFilter === 'learning'
                    && activeMainFilter() === 'learning'
                    && app.currentPage === 18
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null
                    && visibleIds().includes('search_page_learning_171');

                  app.onSearchInput('');
                  const duplicateBlankKeepsRestoredPage = app.currentPage === 18
                    && app.searchPageBeforeSearch === null
                    && visibleIds().includes('search_page_learning_171');

                  app.currentPage = 17;
                  app.renderWordList();
                  if (searchInput) searchInput.value = '页码搜索命中';
                  app.onSearchInput('页码搜索命中');
                  if (searchInput) searchInput.value = '';
                  app.onSearchInput('');
                  const typingDeletionRestoresOriginPage = app.currentPage === 17
                    && app.searchPageBeforeSearch === null
                    && visibleIds().includes('search_page_learning_161');

                  app.currentPage = 18;
                  app.renderWordList();
                  if (searchInput) searchInput.value = '页码搜索命中';
                  app.onSearchInput('页码搜索命中');
                  app.words = learningWords.slice(0, 50);
                  if (searchInput) searchInput.value = '';
                  app.onSearchInput('');
                  const missingOriginPageClamped = app.currentPage === 5
                    && app.searchPageBeforeSearch === null
                    && visibleIds().includes('search_page_learning_41');

                  app.words = fullWords;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  app.setMainFilter('learning');
                  app.currentPage = 18;
                  app.renderWordList();
                  if (searchInput) searchInput.value = '页码搜索命中';
                  app.onSearchInput('页码搜索命中');
                  app.setMainFilter('mastered');
                  app.onSearchInput('页码搜索命中');
                  const manualFilterSetsFirstAsRestorePage = app.currentFilter === 'mastered'
                    && activeMainFilter() === 'mastered'
                    && app.currentPage === 1
                    && app.searchMainFilterBeforeSearch === 'mastered'
                    && app.searchPageBeforeSearch === 1;
                  app.clearSearch();
                  const manualFilterRestoresFirstPage = app.currentFilter === 'mastered'
                    && activeMainFilter() === 'mastered'
                    && app.currentPage === 1
                    && app.searchMainFilterBeforeSearch === null
                    && app.searchPageBeforeSearch === null;

                  return {
                    originPageRendered,
                    searchStartsAtFirstAndCapturesOrigin,
                    searchResultPaginationKeepsOrigin,
                    clearRestoresOriginPage,
                    duplicateBlankKeepsRestoredPage,
                    typingDeletionRestoresOriginPage,
                    missingOriginPageClamped,
                    manualFilterSetsFirstAsRestorePage,
                    manualFilterRestoresFirstPage,
                  };
                } finally {
                  app.words = originalState.words;
                  app.pageSize = originalState.pageSize;
                  app.ratingSort = originalState.ratingSort;
                  app.subFilter = originalState.subFilter;
                  app.selectedPartOfSpeech = originalState.selectedPartOfSpeech;
                  app.selectedTags = originalState.selectedTags;
                  app.searchQuery = '';
                  app.searchMainFilterBeforeSearch = null;
                  app.searchPageBeforeSearch = null;
                  if (searchInput) searchInput.value = originalState.inputValue;
                  if (pageSizeSelect) pageSizeSelect.value = originalState.pageSizeValue;
                  app.setMainFilter(originalState.currentFilter);
                  app.searchQuery = originalState.searchQuery;
                  app.searchMainFilterBeforeSearch = originalState.searchMainFilterBeforeSearch;
                  app.searchPageBeforeSearch = originalState.searchPageBeforeSearch;
                  app.currentPage = originalState.currentPage;
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(search_page_restore_result and all(search_page_restore_result.values())),
                f"[{lang_name}] 浏览器搜索-第18页搜索后清空恢复原页并安全裁剪",
                f"搜索页码快照、结果翻页隔离、清空恢复、重复空输入、有效页裁剪或手动状态上下文异常：{search_page_restore_result}",
            )

            excel_export_result = driver.execute_async_script("""
                const secondaryField = arguments[0] || '';
                const secondaryTitle = arguments[1] || '';
                const secondaryOptionId = arguments[2] || '';
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const originalWords = app.words;
                  const originalToast = app.showToast;
                  const originalDefaultDownload = app.downloadExcelBlobToDefaultLocation;
                  const hadOwnPicker = Object.prototype.hasOwnProperty.call(window, 'showSaveFilePicker');
                  const originalPicker = window.showSaveFilePicker;
                  const withSecondary = (word, value) => secondaryField
                    ? {...word, [secondaryField]:value}
                    : word;
                  const fixtures = [
                    withSecondary({id:'excel-a', word:'导出词甲', reading:'[发音甲]', pronunciationNote:'发音备注甲', userNote:'说明甲', partOfSpeech:'名词、短语', meaning:'中文甲', mastered:false, rating:4, tags:['重点'], manualSimilarWordIds:['excel-b','excel-c'], examples:[{example:'第一组原句甲', trans:'第一组翻译甲'}, {example:'第二组原句甲', trans:'第二组翻译甲'}]}, 'Secondary A'),
                    withSecondary({id:'excel-b', word:'导出词乙', reading:'[不应导出的关联词发音乙]', pronunciationNote:'不应导出的关联词备注乙', userNote:'不应导出的关联词说明乙', partOfSpeech:'动词', meaning:'中文乙', mastered:true, rating:5, tags:['重点','复习'], manualSimilarWordIds:['excel-a'], examples:[{example:'第一组原句乙', trans:'第一组翻译乙'}]}, 'Secondary B'),
                    withSecondary({id:'excel-c', word:'导出词丙', reading:'[不应导出的关联词发音丙]', pronunciationNote:'不应导出的关联词备注丙', userNote:'不应导出的关联词说明丙', partOfSpeech:'形容词', meaning:'中文丙', mastered:false, rating:4, tags:['其他'], manualSimilarWordIds:['excel-a'], examples:[]}, 'Secondary C'),
                    withSecondary({id:'excel-d', word:'导出词丁', partOfSpeech:'副词', meaning:'中文丁', mastered:true, rating:2, tags:[], examples:[]}, 'Secondary D')
                  ];
                  try {
                    app.words = fixtures;
                    app.openExcelExportModal();
                    const modalActive = document.getElementById('excelExportModal')?.classList.contains('active');
                    const scopeValues = Array.from(document.querySelectorAll('input[name="excelExportScope"]')).map(input => input.value);
                    const tagButtonCount = document.querySelectorAll('#excelExportTagList .excel-export-tag-option').length;
                    const ratingButtonCount = document.querySelectorAll('#excelExportRatingList .excel-export-tag-option').length;
                    const saveLocationControlHidden = document.getElementById('excelExportChooseLocation') === null
                      && document.querySelector('.excel-export-save-location') === null;
                    const columnInputs = Array.from(document.querySelectorAll('input[name="excelExportColumn"]'));
                    const hasSecondaryMeaning = Boolean(secondaryField);
                    const allColumnKeys = hasSecondaryMeaning
                      ? ['word', 'partOfSpeech', 'meaning', secondaryField, 'example', 'reading', 'pronunciationNote', 'userNote', 'similarWords']
                      : ['word', 'partOfSpeech', 'meaning', 'example', 'reading', 'pronunciationNote', 'userNote', 'similarWords'];
                    const visibleColumnInputs = columnInputs.filter(input => !input.closest('label')?.hidden);
                    const columnCount = visibleColumnInputs.length;
                    const expectedDefaults = hasSecondaryMeaning ? `word,partOfSpeech,meaning,${secondaryField},example` : 'word,partOfSpeech,meaning,example';
                    const defaultColumnSelection = visibleColumnInputs.filter(input => input.checked).map(input => input.value).join(',') === expectedDefaults
                      && [...app.excelExportSelectedColumns].join(',') === expectedDefaults;
                    const secondaryOption = secondaryOptionId ? document.getElementById(secondaryOptionId) : null;
                    const languageColumnVisibility = hasSecondaryMeaning
                      ? secondaryOption?.hidden === false
                        && secondaryOption?.querySelector('input')?.value === secondaryField
                        && secondaryOption?.textContent.includes(secondaryTitle)
                        && document.getElementById('excelExportMeaningLabel')?.textContent === '中文释义'
                      : document.getElementById('excelExportMeaningLabel')?.textContent === '中文意思';
                    app.excelExportScope = 'all';
                    const allCount = app.getExcelExportWords().length;
                    app.excelExportScope = 'learning';
                    const learningCount = app.getExcelExportWords().length;
                    app.excelExportScope = 'mastered';
                    const masteredCount = app.getExcelExportWords().length;
                    app.excelExportScope = 'tags';
                    app.excelExportTags = new Set();
                    app.updateExcelExportState();
                    const tagEmptyBlocked = document.getElementById('confirmExcelExportBtn')?.disabled === true;
                    app.excelExportTags = new Set(['重点', '其他']);
                    const tagAnyCount = app.getExcelExportWords().length;
                    app.excelExportScope = 'ratings';
                    app.excelExportRatings = new Set();
                    app.updateExcelExportState();
                    const ratingEmptyBlocked = document.getElementById('confirmExcelExportBtn')?.disabled === true;
                    app.excelExportRatings = new Set([4, 5]);
                    const ratingAnyCount = app.getExcelExportWords().length;
                    const blob = app.createVocabularyXlsxBlob([fixtures[0]]);
                    const bytes = Array.from(new Uint8Array(await blob.arrayBuffer()));
                    ['partOfSpeech', 'example'].forEach(key => {
                      const input = document.querySelector(`input[name="excelExportColumn"][value="${key}"]`);
                      input.checked = false;
                      input.dispatchEvent(new Event('change', {bubbles:true}));
                    });
                    const defaultColumnsCanBeUnchecked = [...app.excelExportSelectedColumns].join(',') === (hasSecondaryMeaning ? `word,meaning,${secondaryField}` : 'word,meaning');
                    const customColumnsBlob = app.createVocabularyXlsxBlob([fixtures[0]]);
                    const customColumnsBytes = Array.from(new Uint8Array(await customColumnsBlob.arrayBuffer()));
                    allColumnKeys.forEach(key => app.setExcelExportColumn(key, false));
                    const zeroColumnsBlocked = document.getElementById('confirmExcelExportBtn')?.disabled === true
                      && (document.getElementById('excelExportSummary')?.textContent || '').includes('至少选择一个导出列');
                    allColumnKeys.forEach(key => app.setExcelExportColumn(key, true));
                    const allColumnsBlob = app.createVocabularyXlsxBlob([fixtures[0]]);
                    const allColumnsBytes = Array.from(new Uint8Array(await allColumnsBlob.arrayBuffer()));
                    const optionalColumnSummary = document.getElementById('excelExportSummary')?.textContent || '';
                    const toastMessages = [];
                    let defaultDownloadCount = 0;
                    let pickerSuggestedName = '';
                    let pickerWriteType = '';
                    let pickerClosed = false;
                    app.showToast = message => toastMessages.push(String(message));
                    app.downloadExcelBlobToDefaultLocation = () => { defaultDownloadCount += 1; };
                    app.excelExportScope = 'all';
                    Object.defineProperty(window, 'showSaveFilePicker', {configurable:true, writable:true, value:async options => {
                      pickerSuggestedName = options?.suggestedName || '';
                      return {createWritable:async () => ({
                        write:async value => { pickerWriteType = value?.type || ''; },
                        close:async () => { pickerClosed = true; }
                      })};
                    }});
                    await app.exportSelectedWordsToExcel();
                    const pickerSuccessClosedModal = !document.getElementById('excelExportModal')?.classList.contains('active');
                    app.openExcelExportModal();
                    Object.defineProperty(window, 'showSaveFilePicker', {configurable:true, writable:true, value:async () => { throw new DOMException('cancelled', 'AbortError'); }});
                    await app.exportSelectedWordsToExcel();
                    const cancelKeptModalOpen = document.getElementById('excelExportModal')?.classList.contains('active') === true;
                    const cancelAvoidedDownload = defaultDownloadCount === 0;
                    Object.defineProperty(window, 'showSaveFilePicker', {configurable:true, writable:true, value:undefined});
                    await app.exportSelectedWordsToExcel();
                    const unsupportedFallback = defaultDownloadCount === 1
                      && toastMessages.some(message => message.includes('浏览器默认下载位置'))
                      && toastMessages.every(message => !message.includes('不支持'));
                    done({modalActive, scopeValues, tagButtonCount, ratingButtonCount, saveLocationControlHidden, columnCount, defaultColumnSelection, languageColumnVisibility, defaultColumnsCanBeUnchecked, zeroColumnsBlocked, optionalColumnSummary, allCount, learningCount, masteredCount, tagEmptyBlocked, tagAnyCount, ratingEmptyBlocked, ratingAnyCount, pickerSuggestedName, pickerWriteType, pickerClosed, pickerSuccessClosedModal, cancelKeptModalOpen, cancelAvoidedDownload, unsupportedFallback, blobType:blob.type, bytes, customColumnsBytes, allColumnsBytes});
                  } catch (error) {
                    done({error:String(error)});
                  } finally {
                    app.showToast = originalToast;
                    app.downloadExcelBlobToDefaultLocation = originalDefaultDownload;
                    if (hadOwnPicker) Object.defineProperty(window, 'showSaveFilePicker', {configurable:true, writable:true, value:originalPicker});
                    else delete window.showSaveFilePicker;
                    app.words = originalWords;
                    app.closeExcelExportModal();
                    app.renderWordList();
                    app.updateStats();
                  }
                })();
            """, secondary_field or "", secondary_title or "", profile["secondary_option_id"] or "")
            excel_xlsx_valid = False
            excel_custom_columns_valid = False
            excel_optional_columns_valid = False
            excel_deflated_parse_ok = False
            excel_xlsx_detail = ""
            try:
                excel_bytes = bytes(excel_export_result.get('bytes') or [])
                with zipfile.ZipFile(io.BytesIO(excel_bytes), 'r') as workbook_zip:
                    workbook_names = set(workbook_zip.namelist())
                    sheet_xml = workbook_zip.read('xl/worksheets/sheet1.xml').decode('utf-8')
                    styles_xml = workbook_zip.read('xl/styles.xml').decode('utf-8')
                meaning_ok = (
                    '中文释义' in sheet_xml
                    and secondary_title in sheet_xml
                    and '中文甲' in sheet_xml
                    and 'Secondary A' in sheet_xml
                    and '中文甲\nSecondary A' not in sheet_xml
                ) if has_secondary_meaning else ('中文甲' in sheet_xml and 'Secondary A' not in sheet_xml)
                header_ok = all(title in sheet_xml for title in (
                    ('单词', '词性', '中文释义', secondary_title, profile['source_label']) if has_secondary_meaning
                    else ('单词', '词性', '中文意思', '韩中例句')
                ))
                excel_xlsx_valid = bool(
                    {'[Content_Types].xml', 'xl/workbook.xml', 'xl/worksheets/sheet1.xml', 'xl/styles.xml'}.issubset(workbook_names)
                    and sheet_xml.count('<row ') == 2
                    and header_ok and meaning_ok
                    and '名词、短语' in sheet_xml
                    and '第一组原句甲\n第一组翻译甲' in sheet_xml
                    and '第二组原句甲' not in sheet_xml
                    and not any(title in sheet_xml for title in ('发音备注', '说明', '相近词汇'))
                    and (('<autoFilter ref="A1:E2"/>' in sheet_xml) if has_secondary_meaning else ('<autoFilter ref="A1:D2"/>' in sheet_xml))
                    and '<b/>' in styles_xml and 'fgColor rgb="FFD946EF"' in styles_xml
                    and 'wrapText="1"' in styles_xml
                )
                custom_columns_bytes = bytes(excel_export_result.get('customColumnsBytes') or [])
                with zipfile.ZipFile(io.BytesIO(custom_columns_bytes), 'r') as workbook_zip:
                    custom_columns_sheet_xml = workbook_zip.read('xl/worksheets/sheet1.xml').decode('utf-8')
                custom_meaning_title = '中文释义' if has_secondary_meaning else '中文意思'
                excel_custom_columns_valid = bool(
                    '单词' in custom_columns_sheet_xml
                    and custom_meaning_title in custom_columns_sheet_xml
                    and ((secondary_title in custom_columns_sheet_xml and 'Secondary A' in custom_columns_sheet_xml) if has_secondary_meaning else 'Secondary A' not in custom_columns_sheet_xml)
                    and '词性' not in custom_columns_sheet_xml
                    and profile['source_label'] not in custom_columns_sheet_xml
                    and (('<autoFilter ref="A1:C2"/>' in custom_columns_sheet_xml) if has_secondary_meaning else ('<autoFilter ref="A1:B2"/>' in custom_columns_sheet_xml))
                )
                all_columns_bytes = bytes(excel_export_result.get('allColumnsBytes') or [])
                with zipfile.ZipFile(io.BytesIO(all_columns_bytes), 'r') as workbook_zip:
                    all_columns_sheet_xml = workbook_zip.read('xl/worksheets/sheet1.xml').decode('utf-8')
                excel_optional_columns_valid = bool(
                    all(title in all_columns_sheet_xml for title in ('发音', '发音备注', '说明', '相近词汇'))
                    and '[发音甲]' in all_columns_sheet_xml
                    and '发音备注甲' in all_columns_sheet_xml
                    and '说明甲' in all_columns_sheet_xml
                    and '导出词乙：中文乙\n导出词丙：中文丙' in all_columns_sheet_xml
                    and 'Secondary B' not in all_columns_sheet_xml
                    and 'Secondary C' not in all_columns_sheet_xml
                    and '不应导出的关联词发音乙' not in all_columns_sheet_xml
                    and '不应导出的关联词备注乙' not in all_columns_sheet_xml
                    and '不应导出的关联词说明乙' not in all_columns_sheet_xml
                    and '第一组原句乙' not in all_columns_sheet_xml
                    and (('<autoFilter ref="A1:I2"/>' in all_columns_sheet_xml) if has_secondary_meaning else ('<autoFilter ref="A1:H2"/>' in all_columns_sheet_xml))
                )
                deflated_buffer = io.BytesIO()
                with zipfile.ZipFile(io.BytesIO(all_columns_bytes), 'r') as source_zip:
                    with zipfile.ZipFile(deflated_buffer, 'w', compression=zipfile.ZIP_DEFLATED) as target_zip:
                        for entry_name in source_zip.namelist():
                            target_zip.writestr(entry_name, source_zip.read(entry_name))
                deflated_rows = driver.execute_async_script("""
                    const bytes = new Uint8Array(arguments[0]);
                    const done = arguments[1];
                    const file = new File([bytes], 'excel-edited-and-compressed.xlsx', {type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'});
                    window.app.parseVocabularyXlsxFile(file)
                      .then(rows => done({header:rows?.[0]?.[0], rowCount:rows?.length || 0}))
                      .catch(error => done({error:String(error)}));
                """, list(deflated_buffer.getvalue()))
                excel_deflated_parse_ok = deflated_rows == {'header': '单词', 'rowCount': 2}
            except Exception as error:
                excel_xlsx_detail = str(error)
            self.assert_true(
                bool(
                    excel_export_result
                    and excel_export_result.get('modalActive')
                    and excel_export_result.get('scopeValues') == ['all', 'learning', 'mastered', 'tags', 'ratings']
                    and excel_export_result.get('tagButtonCount') == 3
                    and excel_export_result.get('ratingButtonCount') == 6
                    and excel_export_result.get('saveLocationControlHidden')
                    and excel_export_result.get('columnCount') == (9 if has_secondary_meaning else 8)
                    and excel_export_result.get('defaultColumnSelection')
                    and excel_export_result.get('languageColumnVisibility')
                    and excel_export_result.get('defaultColumnsCanBeUnchecked')
                    and excel_export_result.get('zeroColumnsBlocked')
                    and f"{9 if has_secondary_meaning else 8} 列" in str(excel_export_result.get('optionalColumnSummary', ''))
                    and excel_export_result.get('allCount') == 4
                    and excel_export_result.get('learningCount') == 2
                    and excel_export_result.get('masteredCount') == 2
                    and excel_export_result.get('tagEmptyBlocked')
                    and excel_export_result.get('tagAnyCount') == 3
                    and excel_export_result.get('ratingEmptyBlocked')
                    and excel_export_result.get('ratingAnyCount') == 3
                    and str(excel_export_result.get('pickerSuggestedName', '')).endswith('.xlsx')
                    and excel_export_result.get('pickerWriteType') == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                    and excel_export_result.get('pickerClosed')
                    and excel_export_result.get('pickerSuccessClosedModal')
                    and excel_export_result.get('cancelKeptModalOpen')
                    and excel_export_result.get('cancelAvoidedDownload')
                    and excel_export_result.get('unsupportedFallback')
                    and excel_export_result.get('blobType') == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
                    and excel_xlsx_valid
                    and excel_custom_columns_valid
                    and excel_optional_columns_valid
                    and excel_deflated_parse_ok
                ),
                f"[{lang_name}] 浏览器 Excel 导出-语言 profile 第二释义拆列、列复选、零列拦截与有效 XLSX",
                f"Excel 导出运行结果或压缩包内容错误：{excel_export_result}; {excel_xlsx_detail}",
            )

            excel_import_result = driver.execute_async_script("""
                const secondaryField = arguments[0] || '';
                const secondaryTitle = arguments[1] || '';
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const originalWords = JSON.parse(JSON.stringify(app.words || []));
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                  const historyKey = app.getCloudSyncUndoHistoryKey();
                  const originalHistory = await DurableStorage.getItem(historyKey);
                  const originalToast = app.showToast;
                  const originalSaveData = app.saveData;
                  const toastMessages = [];
                  const withSecondary = (word, value) => secondaryField
                    ? {...word, [secondaryField]:value}
                    : word;
                  const fixtures = [
                    withSecondary({id:'roundtrip-a', word:'回导原词甲', reading:'[旧读音甲]', pronunciationNote:'旧发音备注甲', userNote:'旧说明甲', partOfSpeech:'名词', meaning:'旧释义甲', mastered:false, rating:4, tags:['重点'], manualSimilarWordIds:['roundtrip-b','roundtrip-c'], hiddenSimilarWordIds:[], examples:[{example:'第一例句甲', trans:'第一翻译甲'}, {example:'第二例句甲', trans:'第二翻译甲'}], example:'第一例句甲\\n第二例句甲', exampleTrans:'第一翻译甲\\n第二翻译甲', updatedAt:100, createdAt:90}, 'Secondary old A'),
                    withSecondary({id:'roundtrip-b', word:'回导词乙', reading:'[读音乙]', pronunciationNote:'', userNote:'', partOfSpeech:'动词', meaning:'旧释义乙', mastered:true, rating:5, tags:['复习'], manualSimilarWordIds:['roundtrip-a'], hiddenSimilarWordIds:[], examples:[{example:'第一例句乙', trans:'第一翻译乙'}], example:'第一例句乙', exampleTrans:'第一翻译乙', updatedAt:100, createdAt:90}, 'Secondary old B'),
                    withSecondary({id:'roundtrip-c', word:'回导词丙', reading:'[读音丙]', pronunciationNote:'', userNote:'', partOfSpeech:'形容词', meaning:'旧释义丙', mastered:false, rating:1, tags:['保留Tag'], manualSimilarWordIds:['roundtrip-a'], hiddenSimilarWordIds:[], examples:[{example:'第一例句丙', trans:'第一翻译丙'}], example:'第一例句丙', exampleTrans:'第一翻译丙', updatedAt:100, createdAt:90}, 'Secondary old C')
                  ];
                  const rebuildWorkbook = async (blob, mutateSheet) => {
                    const entries = await app.readVocabularyXlsxEntries(blob);
                    const decoder = new TextDecoder('utf-8');
                    const rebuilt = Array.from(entries.entries()).map(([name, data]) => ({
                      name,
                      data: name === 'xl/worksheets/sheet1.xml' ? mutateSheet(decoder.decode(data)) : data
                    }));
                    return app.buildStoredZip(rebuilt);
                  };
                  const importBlob = async (blob, name) => {
                    const target = {files:[new File([blob], name, {type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})], value:'selected'};
                    return await app.importVocabularyExcelFile({target});
                  };
                  try {
                    app.showToast = message => toastMessages.push(String(message));
                    app.words = JSON.parse(JSON.stringify(fixtures));
                    app.savePendingCloudChanges({});
                    app.refreshWordFingerprints();
                    await DurableStorage.setItem(historyKey, []);
                    const hasSecondaryMeaning = Boolean(secondaryField);
                    app.excelExportSelectedColumns = new Set(hasSecondaryMeaning
                      ? ['word','partOfSpeech','meaning',secondaryField,'example','reading','pronunciationNote','userNote','similarWords']
                      : ['word','partOfSpeech','meaning','example','reading','pronunciationNote','userNote','similarWords']);
                    const sourceBlob = app.createVocabularyXlsxBlob([app.words[0], app.words[1]]);
                    const sourceEntries = await app.readVocabularyXlsxEntries(sourceBlob);
                    const sourceSheet = new TextDecoder('utf-8').decode(sourceEntries.get('xl/worksheets/sheet1.xml'));
                    const hiddenStableIdPresent = sourceSheet.includes('__EVIE_WORD_ID__') && sourceSheet.includes('hidden="1"') && sourceSheet.includes('roundtrip-a');
                    const separateMeaningColumns = hasSecondaryMeaning
                      ? sourceSheet.includes('中文释义')
                        && sourceSheet.includes(secondaryTitle)
                        && sourceSheet.includes('旧释义甲')
                        && sourceSheet.includes('Secondary old A')
                        && !sourceSheet.includes('中韩意思')
                      : sourceSheet.includes('中文意思') && !sourceSheet.includes('Secondary old A');
                    const meaningTitle = app.getVocabularyExcelImportDefinitions().find(definition => definition.key === 'meaning')?.title;
                    const subsetWithoutWordPlan = app.prepareVocabularyExcelImport([
                      [meaningTitle, '__EVIE_WORD_ID__'],
                      ['subset-meaning-update', 'roundtrip-a']
                    ]);
                    const customSubsetWithoutWordAccepted = subsetWithoutWordPlan.changedIds.includes('roundtrip-a')
                      && subsetWithoutWordPlan.words.find(word => word.id === 'roundtrip-a')?.meaning === 'subset-meaning-update';
                    const independentSecondaryMeaningImport = !hasSecondaryMeaning || (() => {
                      const plan = app.prepareVocabularyExcelImport([
                        [secondaryTitle, '__EVIE_WORD_ID__'],
                        ['Secondary isolated update', 'roundtrip-a']
                      ]);
                      const plannedWord = plan.words.find(word => word.id === 'roundtrip-a');
                      return plannedWord?.meaning === '旧释义甲' && plannedWord?.[secondaryField] === 'Secondary isolated update';
                    })();
                    const partOfSpeechTitle = app.getVocabularyExcelImportDefinitions().find(definition => definition.key === 'partOfSpeech')?.title;
                    const multiPartOfSpeechPlan = app.prepareVocabularyExcelImport([
                      [partOfSpeechTitle, '__EVIE_WORD_ID__'],
                      ['名词, 短语；副词', 'roundtrip-a']
                    ]);
                    const plannedMultiPartOfSpeechWord = multiPartOfSpeechPlan.words.find(word => word.id === 'roundtrip-a');
                    const multiPartOfSpeechNormalized = plannedMultiPartOfSpeechWord?.partOfSpeech === '名词、短语、副词'
                      && !plannedMultiPartOfSpeechWord?.tags?.some(tag => ['名词', '短语', '副词'].includes(tag));
                    let workOptionalExcelRoundTrip = true;
                    let workLegacyBlankWordRequiresStableId = true;
                    if (app.RESOURCE_LANGUAGE === 'work') {
                      const sourceOnly = {
                        ...JSON.parse(JSON.stringify(app.words[0])),
                        word:'', partOfSpeech:'', meaning:'',
                        examples:[{example:'Excel 仅源侧例句', trans:''}],
                        example:'Excel 仅源侧例句', exampleTrans:''
                      };
                      const translationOnly = {
                        ...JSON.parse(JSON.stringify(app.words[1])),
                        word:'', partOfSpeech:'', meaning:'',
                        examples:[{example:'', trans:'Excel 仅译侧例句'}],
                        example:'', exampleTrans:'Excel 仅译侧例句'
                      };
                      const optionalBlob = app.createVocabularyXlsxBlob([sourceOnly, translationOnly]);
                      const optionalRows = await app.parseVocabularyXlsxFile(optionalBlob);
                      const optionalPlan = app.prepareVocabularyExcelImport(optionalRows);
                      const optionalA = optionalPlan.words.find(word => word.id === 'roundtrip-a');
                      const optionalB = optionalPlan.words.find(word => word.id === 'roundtrip-b');
                      const optionalPairsA = app.getParsedExamples(optionalA);
                      const optionalPairsB = app.getParsedExamples(optionalB);
                      workOptionalExcelRoundTrip = optionalPlan.changedIds.includes('roundtrip-a')
                        && optionalPlan.changedIds.includes('roundtrip-b')
                        && optionalA?.word === '' && optionalA?.partOfSpeech === '' && optionalA?.meaning === ''
                        && optionalB?.word === '' && optionalB?.partOfSpeech === '' && optionalB?.meaning === ''
                        && optionalPairsA[0]?.example === 'Excel 仅源侧例句' && optionalPairsA[0]?.trans === ''
                        && optionalPairsB[0]?.example === '' && optionalPairsB[0]?.trans === 'Excel 仅译侧例句'
                        && optionalA?.example === 'Excel 仅源侧例句' && optionalA?.exampleTrans === ''
                        && optionalB?.example === '' && optionalB?.exampleTrans === 'Excel 仅译侧例句';
                      try {
                        app.prepareVocabularyExcelImport([
                          ['单词', '中文释义'],
                          ['', '旧版无稳定 ID 不得靠空词名定位']
                        ]);
                        workLegacyBlankWordRequiresStableId = false;
                      } catch (error) {
                        workLegacyBlankWordRequiresStableId = String(error?.message || error).includes('稳定词条标识');
                      }
                    }
                    let legacyMissingWordRejected = false;
                    try {
                      app.prepareVocabularyExcelImport([[meaningTitle], ['legacy-without-word']]);
                    } catch (error) {
                      legacyMissingWordRejected = String(error?.message || error).includes('第一列表头');
                    }
                    const sharedRows = app.parseVocabularyWorksheetRows(
                      '<?xml version="1.0"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c></row><row r="2"><c r="A2" t="s"><v>1</v></c></row></sheetData></worksheet>',
                      '<?xml version="1.0"?><sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>单词</t></si><si><r><t>共享</t></r><r><t>文本</t></r></si></sst>'
                    );
                    const sharedStringsParsed = sharedRows?.[0]?.[0] === '单词' && sharedRows?.[1]?.[0] === '共享文本';

                    const badHeaderBlob = await rebuildWorkbook(sourceBlob, xml => xml.replace('>单词<', '>字段名<'));
                    const beforeBadWords = JSON.stringify(app.words);
                    const beforeBadHistory = JSON.stringify(await app.getCloudSyncUndoHistory());
                    const badHeaderRejected = (await importBlob(badHeaderBlob, 'bad-header.xlsx')) === false
                      && JSON.stringify(app.words) === beforeBadWords
                      && JSON.stringify(await app.getCloudSyncUndoHistory()) === beforeBadHistory
                      && toastMessages.some(message => message.includes('格式不对'));

                    const badIdBlob = await rebuildWorkbook(sourceBlob, xml => xml.replace('>roundtrip-a<', '>unknown-language-id<'));
                    const badIdRejected = (await importBlob(badIdBlob, 'bad-id.xlsx')) === false
                      && JSON.stringify(app.words) === beforeBadWords
                      && JSON.stringify(await app.getCloudSyncUndoHistory()) === beforeBadHistory;

                    const validBlob = await rebuildWorkbook(sourceBlob, xml => xml
                      .replaceAll('回导原词甲', '回导改名甲')
                      .replaceAll('旧释义甲', '新释义甲')
                      .replaceAll('Secondary old A', 'Secondary new A')
                      .replaceAll('第一例句甲', '导入第一例句甲')
                      .replaceAll('第一翻译甲', '导入第一翻译甲')
                      .replaceAll('[旧读音甲]', '[新读音甲]')
                      .replaceAll('旧发音备注甲', '新发音备注甲')
                      .replaceAll('旧说明甲', '新说明甲')
                      .replaceAll('回导词乙：旧释义乙\\n回导词丙：旧释义丙', '回导词乙：旧释义乙'));
                    const validImported = await importBlob(validBlob, 'valid-roundtrip.xlsx');
                    const importedA = app.words.find(word => word.id === 'roundtrip-a');
                    const importedB = app.words.find(word => word.id === 'roundtrip-b');
                    const importedC = app.words.find(word => word.id === 'roundtrip-c');
                    const importedPairs = app.getParsedExamples(importedA);
                    const pendingAfterImport = app.getPendingCloudChanges();
                    const historyAfterImport = await app.getCloudSyncUndoHistory();
                    const fieldUpdatesApplied = importedA?.word === '回导改名甲'
                      && importedA?.meaning === '新释义甲'
                      && importedA?.reading === '[新读音甲]'
                      && importedA?.pronunciationNote === '新发音备注甲'
                      && importedA?.userNote === '新说明甲'
                      && (!hasSecondaryMeaning || importedA?.[secondaryField] === 'Secondary new A')
                      && importedPairs.length === 2
                      && importedPairs[0]?.example === '导入第一例句甲'
                      && importedPairs[0]?.trans === '导入第一翻译甲'
                      && importedPairs[1]?.example === '第二例句甲';
                    const relationsApplied = JSON.stringify(importedA?.manualSimilarWordIds) === JSON.stringify(['roundtrip-b'])
                      && importedB?.manualSimilarWordIds?.includes('roundtrip-a')
                      && !importedC?.manualSimilarWordIds?.includes('roundtrip-a');
                    const pendingFieldsTracked = pendingAfterImport['roundtrip-a']?.fields?.includes('word')
                      && pendingAfterImport['roundtrip-a']?.fields?.includes('meaning')
                      && (!hasSecondaryMeaning || pendingAfterImport['roundtrip-a']?.fields?.includes(secondaryField))
                      && pendingAfterImport['roundtrip-a']?.fields?.includes('examples')
                      && pendingAfterImport['roundtrip-c']?.fields?.includes('manualSimilarWordIds');
                    const importSnapshotSaved = historyAfterImport.length === 1
                      && historyAfterImport[0]?.action === 'Excel 导入'
                      && historyAfterImport[0]?.cloud?.available === false
                      && historyAfterImport[0]?.local?.words?.find(word => word.id === 'roundtrip-a')?.word === '回导原词甲';

                    await app.openCloudSyncUndoConfirm(historyAfterImport[0]?.id);
                    const bothRestoreDisabled = document.getElementById('cloudUndoRestoreBothBtn')?.style.display === 'none';
                    const localRestored = await app.restoreCloudSyncSnapshot(false);
                    const restoredA = app.words.find(word => word.id === 'roundtrip-a');
                    const restoredC = app.words.find(word => word.id === 'roundtrip-c');
                    const importRollbackWorked = localRestored === true
                      && restoredA?.word === '回导原词甲'
                      && restoredA?.meaning === '旧释义甲'
                      && restoredC?.manualSimilarWordIds?.includes('roundtrip-a');

                    const wordsBeforeFailure = JSON.stringify(app.words);
                    const pendingBeforeFailure = JSON.stringify(app.getPendingCloudChanges());
                    const historyBeforeFailure = JSON.stringify(await app.getCloudSyncUndoHistory());
                    app.saveData = () => { app._lastSaveDataDurablePromise = null; return false; };
                    const doubleStoreFailureRejected = (await importBlob(validBlob, 'storage-failure.xlsx')) === false;
                    app.saveData = originalSaveData;
                    const failedImportRolledBack = doubleStoreFailureRejected
                      && JSON.stringify(app.words) === wordsBeforeFailure
                      && JSON.stringify(app.getPendingCloudChanges()) === pendingBeforeFailure
                      && JSON.stringify(await app.getCloudSyncUndoHistory()) === historyBeforeFailure;

                    done({hiddenStableIdPresent, separateMeaningColumns, customSubsetWithoutWordAccepted, independentSecondaryMeaningImport, multiPartOfSpeechNormalized, workOptionalExcelRoundTrip, workLegacyBlankWordRequiresStableId, legacyMissingWordRejected, sharedStringsParsed, badHeaderRejected, badIdRejected, validImported, fieldUpdatesApplied, relationsApplied, pendingFieldsTracked, importSnapshotSaved, bothRestoreDisabled, importRollbackWorked, failedImportRolledBack});
                  } catch (error) {
                    done({error:String(error), stack:String(error?.stack || '')});
                  } finally {
                    app.saveData = originalSaveData;
                    app.showToast = originalToast;
                    app.words = originalWords;
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    await app.persistSyncedData();
                    await DurableStorage.setItem(historyKey, Array.isArray(originalHistory) ? originalHistory : []);
                    app.closeCloudSyncUndoConfirm();
                    app.renderWordList();
                    app.updateStats();
                  }
                })();
            """, secondary_field or "", secondary_title or "")
            self.assert_true(
                bool(excel_import_result and all(excel_import_result.values())),
                f"[{lang_name}] 浏览器 Excel 回导-严格格式、稳定覆盖、版本历史、回滚与失败原子性",
                f"Excel 回导全流程失败：{excel_import_result}",
            )

            driver.find_element(By.ID, 'resourceLibraryBtn').click()
            WebDriverWait(driver, 5).until(
                lambda active_driver: active_driver.execute_script(
                    "return document.getElementById('resourceLibraryModal')?.classList.contains('active');"
                )
            )
            resource_initial_state = driver.execute_script("""
                const modal = document.getElementById('resourceLibraryModal');
                const input = document.getElementById('resourceFileInput');
                const notice = modal?.querySelector('.resource-library-notice');
                return !!modal && !!input && input.multiple && !!notice
                  && notice.textContent.includes('勾选云同步中的“学习资料”')
                  && notice.textContent.includes('打开时再下载文件');
            """)
            self.assert_true(
                bool(resource_initial_state),
                f"[{lang_name}] 浏览器资料库-点击 Header 按钮打开弹窗并显示本地保存边界",
                "资料库弹窗未打开、多文件选择器无效或未显示本地保存提示",
            )

            resource_language_isolation_result = driver.execute_async_script("""
                const currentLanguage = arguments[0];
                const otherLanguage = arguments[1];
                const done = arguments[2];
                (async () => {
                  const app = window.app;
                  const now = Date.now();
                  const foreignId = 'foreign-language-resource';
                  const legacyId = 'legacy-language-resource';
                  try {
                    const db = await app.openResourceDatabase();
                    await new Promise((resolve, reject) => {
                      const transaction = db.transaction(app.RESOURCE_STORE_NAME, 'readwrite');
                      const store = transaction.objectStore(app.RESOURCE_STORE_NAME);
                      store.put({id:foreignId, language:otherLanguage, name:'foreign-language.txt', type:'text/plain', size:1, addedAt:now, updatedAt:now, sortOrder:0, orderUpdatedAt:now, orderDirty:false, cloudState:'pending'});
                      store.put({id:legacyId, name:'legacy-language.txt', type:'text/plain', size:1, addedAt:now - 1, updatedAt:now - 1, sortOrder:1, orderUpdatedAt:now - 1, orderDirty:false, cloudState:'pending'});
                      transaction.oncomplete = () => resolve();
                      transaction.onerror = () => reject(transaction.error);
                    });
                    db.close();
                    await app.loadResourceFiles();
                    const visible = app.resourceFiles.map(item => item.name);
                    const inspectDb = await app.openResourceDatabase();
                    const allRecords = await new Promise((resolve, reject) => {
                      const transaction = inspectDb.transaction(app.RESOURCE_STORE_NAME, 'readonly');
                      const request = transaction.objectStore(app.RESOURCE_STORE_NAME).getAll();
                      request.onsuccess = () => resolve(request.result || []);
                      request.onerror = () => reject(request.error);
                    });
                    inspectDb.close();
                    const migratedLanguage = allRecords.find(item => item.id === legacyId)?.language || '';
                    const cleanupDb = await app.openResourceDatabase();
                    await new Promise((resolve, reject) => {
                      const transaction = cleanupDb.transaction(app.RESOURCE_STORE_NAME, 'readwrite');
                      const store = transaction.objectStore(app.RESOURCE_STORE_NAME);
                      store.delete(foreignId);
                      store.delete(legacyId);
                      transaction.oncomplete = () => resolve();
                      transaction.onerror = () => reject(transaction.error);
                    });
                    cleanupDb.close();
                    await app.loadResourceFiles();
                    done({currentLanguage, visible, migratedLanguage, remaining:app.resourceFiles.length});
                  } catch (error) {
                    done({error:String(error)});
                  }
                })();
            """, lang_code, other_lang)
            expected_legacy_visible = ['legacy-language.txt'] if lang_code == 'jp' else []
            self.assert_true(
                bool(
                    resource_language_isolation_result
                    and resource_language_isolation_result.get('currentLanguage') == lang_code
                    and resource_language_isolation_result.get('visible') == expected_legacy_visible
                    and resource_language_isolation_result.get('migratedLanguage') == 'jp'
                    and resource_language_isolation_result.get('remaining') == 0
                ),
                f"[{lang_name}] 浏览器资料库-隐藏另一语言记录并将旧无语言资料确定迁移到 JP",
                f"资料语言隔离或旧数据迁移错误：{resource_language_isolation_result}",
            )

            resource_upload_result = driver.execute_async_script("""
                const done = arguments[0];
                const file = new File(['vocab resource regression'], 'selenium-resource.txt', {type:'text/plain'});
                window.app.handleResourceFiles([file]).then(() => {
                  const card = document.querySelector('#resourceFileList .resource-file-card');
                  done({
                    count: window.app.resourceFiles.length,
                    name: card?.querySelector('.resource-file-name')?.textContent || '',
                    persisted: window.app.resourceFiles[0]?.blob instanceof Blob,
                    language: window.app.resourceFiles[0]?.language || '',
                    status: document.getElementById('resourceFileStatus')?.textContent || ''
                  });
                }).catch(error => done({error:String(error)}));
            """)
            self.assert_true(
                bool(
                    resource_upload_result
                    and resource_upload_result.get('count') == 1
                    and resource_upload_result.get('name') == 'selenium-resource.txt'
                    and resource_upload_result.get('persisted')
                    and resource_upload_result.get('language') == lang_code
                    and '已保存 1 个文件' in resource_upload_result.get('status', '')
                ),
                f"[{lang_name}] 浏览器资料库-文本文件写入 IndexedDB 后才显示并报告成功",
                f"资料文件未持久化、未渲染或成功状态错误：{resource_upload_result}",
            )

            resource_reload_result = driver.execute_async_script("""
                const done = arguments[0];
                window.app.resourceFiles = [];
                window.app.loadResourceFiles().then(() => done({
                  count: window.app.resourceFiles.length,
                  name: window.app.resourceFiles[0]?.name || '',
                  cardCount: document.querySelectorAll('#resourceFileList .resource-file-card').length
                })).catch(error => done({error:String(error)}));
            """)
            self.assert_true(
                bool(
                    resource_reload_result
                    and resource_reload_result.get('count') == 1
                    and resource_reload_result.get('name') == 'selenium-resource.txt'
                    and resource_reload_result.get('cardCount') == 1
                ),
                f"[{lang_name}] 浏览器资料库-清空内存后仍能从 IndexedDB 恢复列表",
                f"资料只停留在内存或重读未刷新列表：{resource_reload_result}",
            )

            resource_order_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const app = window.app;
                  try {
                    const extras = [
                      new File(['order-a'], 'resource-order-a.txt', {type:'text/plain'}),
                      new File(['order-b'], 'resource-order-b.txt', {type:'text/plain'})
                    ];
                    await app.handleResourceFiles(extras);
                    const before = app.resourceFiles.map(item => item.name);
                    const moved = app.resourceFiles[app.resourceFiles.length - 1];
                    const movedCard = Array.from(document.querySelectorAll('#resourceFileList .resource-file-card'))
                      .find(card => String(card.dataset.resourceId || '') === String(moved?.id || ''));
                    const handle = movedCard?.querySelector('.resource-file-drag-handle');
                    handle?.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowUp', bubbles:true, cancelable:true}));
                    for (let attempt = 0; attempt < 40; attempt += 1) {
                      if ((document.getElementById('resourceFileStatus')?.textContent || '').includes('已保存资料顺序')) break;
                      await new Promise(resolve => setTimeout(resolve, 25));
                    }
                    const afterDom = Array.from(document.querySelectorAll('#resourceFileList .resource-file-name')).map(node => node.textContent);
                    app.resourceFiles = [];
                    await app.loadResourceFiles();
                    const afterReload = app.resourceFiles.map(item => item.name);
                    const normalizedOrder = app.resourceFiles.every((item, index) => item.sortOrder === index && item.orderDirty === true && item.orderUpdatedAt > 0);
                    const extraIds = app.resourceFiles.filter(item => item.name.startsWith('resource-order-')).map(item => item.id);
                    const db = await app.openResourceDatabase();
                    await new Promise((resolve, reject) => {
                      const transaction = db.transaction(app.RESOURCE_STORE_NAME, 'readwrite');
                      const store = transaction.objectStore(app.RESOURCE_STORE_NAME);
                      extraIds.forEach(id => store.delete(id));
                      transaction.oncomplete = resolve;
                      transaction.onerror = () => reject(transaction.error || new Error('排序测试清理失败'));
                    });
                    db.close();
                    await app.loadResourceFiles();
                    done({
                      handleCount: document.querySelectorAll('#resourceFileList .resource-file-drag-handle').length,
                      before, afterDom, afterReload, normalizedOrder,
                      remaining: app.resourceFiles.map(item => item.name)
                    });
                  } catch (error) {
                    done({error:String(error)});
                  }
                })();
            """)
            self.assert_true(
                bool(
                    resource_order_result
                    and resource_order_result.get('before') != resource_order_result.get('afterDom')
                    and resource_order_result.get('afterDom') == resource_order_result.get('afterReload')
                    and resource_order_result.get('normalizedOrder')
                    and resource_order_result.get('remaining') == ['selenium-resource.txt']
                    and resource_order_result.get('handleCount') == 1
                ),
                f"[{lang_name}] 浏览器资料排序-键盘移动复用拖动持久化入口并在重载后保持",
                f"资料排序手柄、顺序重排、IndexedDB 持久化或测试清理失败：{resource_order_result}",
            )

            resource_cloud_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const app = window.app;
                  const userId = '00000000-0000-4000-8000-000000000001';
                  const originals = {
                    fetch: app.fetchResourceCloudRows,
                    upload: app.uploadResourceWithRetry,
                    upsert: app.upsertResourceMetadataRows,
                    order: app.upsertResourceOrderRows,
                    remove: app.deleteResourceStorageObject,
                    session: app.getValidCloudSession,
                    download: app.downloadResourceBlobFromStorage
                  };
                  const events = [];
                  try {
                    app.fetchResourceCloudRows = async () => [];
                    app.uploadResourceWithRetry = async () => { throw new Error('simulated upload interruption'); };
                    let failedUploadPreserved = false;
                    try { await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId); } catch (error) {}
                    await app.loadResourceFiles();
                    const pendingAfterFailure = app.resourceFiles.find(item => item.name === 'selenium-resource.txt');
                    failedUploadPreserved = !!pendingAfterFailure
                      && pendingAfterFailure.cloudState === 'pending'
                      && pendingAfterFailure.blob instanceof Blob;
                    app.uploadResourceWithRetry = async (token, path, record) => {
                      events.push({kind:'upload', path, name:record.name});
                      return true;
                    };
                    app.upsertResourceMetadataRows = async (token, uid, records) => {
                      events.push({kind:'metadata', ids:records.map(item => String(item.id || item.resource_id))});
                    };
                    app.upsertResourceOrderRows = async (token, uid, records) => {
                      events.push({kind:'order-metadata', ids:records.map(item => String(item.id || item.resource_id))});
                    };
                    app.deleteResourceStorageObject = async () => true;
                    await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId);
                    const local = app.resourceFiles.find(item => item.name === 'selenium-resource.txt');
                    const uploaded = !!local && local.cloudState === 'synced'
                      && local.storagePath.startsWith(userId + '/' + app.RESOURCE_LANGUAGE + '/' + local.id + '/')
                      && local.sha256.length === 64
                      && events.some(event => event.kind === 'upload' && event.name === local.name)
                      && events.some(event => event.kind === 'metadata' && event.ids.includes(String(local.id)));

                    events.length = 0;
                    await app.persistResourceFileOrder(app.resourceFiles.map(item => item.id));
                    const orderOnlyLocal = app.resourceFiles.find(item => item.name === 'selenium-resource.txt');
                    app.fetchResourceCloudRows = async () => [{
                      language: app.RESOURCE_LANGUAGE,
                      resource_id: orderOnlyLocal.id, name: orderOnlyLocal.name, mime_type: orderOnlyLocal.type,
                      size: orderOnlyLocal.size, sha256: orderOnlyLocal.sha256, storage_path: orderOnlyLocal.storagePath,
                      sort_order: orderOnlyLocal.sortOrder, order_updated_at: 0,
                      updated_at: orderOnlyLocal.updatedAt, deleted_at: null
                    }];
                    await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId);
                    const orderMetadataOnly = events.some(event => event.kind === 'order-metadata')
                      && !events.some(event => event.kind === 'upload');

                    const remoteId = 'remote-resource-regression';
                    const remoteUpdatedAt = Date.now() + 1000;
                    app.fetchResourceCloudRows = async () => [{
                      language: app.RESOURCE_LANGUAGE,
                      resource_id: local.id, name: local.name, mime_type: local.type,
                      size: local.size, sha256: local.sha256, storage_path: local.storagePath,
                      updated_at: local.updatedAt, deleted_at: null
                    }, {
                      language: app.RESOURCE_LANGUAGE,
                      resource_id: remoteId, name: 'remote-only.txt', mime_type: 'text/plain',
                      size: 19, sha256: '', storage_path: userId + '/' + app.RESOURCE_LANGUAGE + '/' + remoteId + '/' + remoteId + '.txt',
                      updated_at: remoteUpdatedAt, deleted_at: null
                    }];
                    await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId);
                    const remoteBefore = app.resourceFiles.find(item => item.id === remoteId);
                    app.getValidCloudSession = async () => ({access_token:'resource-test-token'});
                    app.downloadResourceBlobFromStorage = async () => new Blob(['remote lazy content'], {type:'text/plain'});
                    const remoteCached = await app.ensureResourceBlob(remoteBefore);
                    const lazyDownloaded = !!remoteBefore && !(remoteBefore.blob instanceof Blob)
                      && remoteCached.blob instanceof Blob && remoteCached.blob.size === 19;
                    await app.applyResourceTombstone({id:remoteId, language:app.RESOURCE_LANGUAGE, name:'remote-only.txt', storagePath:remoteBefore.storagePath, deletedAt:Date.now() + 2000, syncedAt:Date.now()});
                    await app.removeResourceDeletion(remoteId);
                    await app.loadResourceFiles();
                    done({failedUploadPreserved, uploaded, orderMetadataOnly, lazyDownloaded, remaining:app.resourceFiles.map(item => item.name), events});
                  } catch (error) {
                    done({error:String(error), events});
                  } finally {
                    app.fetchResourceCloudRows = originals.fetch;
                    app.uploadResourceWithRetry = originals.upload;
                    app.upsertResourceMetadataRows = originals.upsert;
                    app.upsertResourceOrderRows = originals.order;
                    app.deleteResourceStorageObject = originals.remove;
                    app.getValidCloudSession = originals.session;
                    app.downloadResourceBlobFromStorage = originals.download;
                  }
                })();
            """)
            self.assert_true(
                bool(
                    resource_cloud_result
                    and resource_cloud_result.get('failedUploadPreserved')
                    and resource_cloud_result.get('uploaded')
                    and resource_cloud_result.get('orderMetadataOnly')
                    and resource_cloud_result.get('lazyDownloaded')
                    and resource_cloud_result.get('remaining') == ['selenium-resource.txt']
                ),
                f"[{lang_name}] 浏览器资料云同步-待处理上传、元数据合并与远端文件懒下载缓存",
                f"资料云同步或按需下载流程不完整：{resource_cloud_result}",
            )

            resource_rename_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const app = window.app;
                  const target = app.resourceFiles.find(item => item.name === 'selenium-resource.txt');
                  if (!target) throw new Error('rename target missing');
                  const originalSnapshot = {
                    id:target.id, type:target.type, size:target.size, sha256:target.sha256,
                    storagePath:target.storagePath, blob:target.blob
                  };
                  const card = Array.from(document.querySelectorAll('#resourceFileList .resource-file-card'))
                    .find(item => String(item.dataset.resourceId || '') === String(target.id));
                  const renameButton = card?.querySelector('.resource-file-action.rename');
                  const downloadButton = Array.from(card?.querySelectorAll('.resource-file-action') || [])
                    .find(button => button.title === '下载原文件');
                  const buttonOrderCorrect = !!renameButton && !!downloadButton
                    && renameButton.compareDocumentPosition(downloadButton) === Node.DOCUMENT_POSITION_FOLLOWING;
                  renameButton?.click();
                  await new Promise(resolve => requestAnimationFrame(resolve));
                  const modal = document.getElementById('resourceRenameModal');
                  const input = document.getElementById('resourceRenameInput');
                  const extension = document.getElementById('resourceRenameExtension');
                  const status = document.getElementById('resourceRenameStatus');
                  const modalOpened = !!modal?.classList.contains('active')
                    && input?.value === 'selenium-resource' && extension?.textContent === '.txt';

                  input.value = '   ';
                  const blankBlocked = !(await app.renameResourceFile())
                    && modal.classList.contains('active') && status.textContent.includes('请输入文件名');
                  input.value = 'bad/name';
                  const invalidBlocked = !(await app.renameResourceFile())
                    && status.textContent.includes('文件名不能包含');

                  const duplicateId = 'resource-rename-duplicate-' + app.RESOURCE_LANGUAGE;
                  await app.putResourceRecords({
                    ...target, id:duplicateId, name:'rename-duplicate.txt', addedAt:Date.now(), updatedAt:Date.now(),
                    sortOrder:Number(target.sortOrder || 0) + 1, metadataDirty:true
                  });
                  await app.loadResourceFiles();
                  input.value = 'rename-duplicate';
                  const duplicateBlocked = !(await app.renameResourceFile())
                    && status.textContent.includes('已存在同名文件');
                  const db = await app.openResourceDatabase();
                  await new Promise((resolve, reject) => {
                    const transaction = db.transaction(app.RESOURCE_STORE_NAME, 'readwrite');
                    transaction.objectStore(app.RESOURCE_STORE_NAME).delete(duplicateId);
                    transaction.oncomplete = resolve;
                    transaction.onerror = () => reject(transaction.error || new Error('rename duplicate cleanup failed'));
                  });
                  db.close();
                  await app.loadResourceFiles();

                  input.value = 'selenium-resource-renamed';
                  const renamed = await app.renameResourceFile();
                  const renameSuccessStatus = document.getElementById('resourceFileStatus')?.textContent || '';
                  app.resourceFiles = [];
                  await app.loadResourceFiles();
                  const persisted = app.resourceFiles.find(item => item.id === target.id);
                  const cardName = document.querySelector('#resourceFileList .resource-file-name')?.textContent || '';
                  done({
                    buttonOrderCorrect, modalOpened, blankBlocked, invalidBlocked, duplicateBlocked, renamed,
                    modalClosed:!modal.classList.contains('active'),
                    persistedName:persisted?.name || '', cardName,
                    metadataDirty:persisted?.metadataDirty === true,
                    invariantFields:!!persisted && persisted.id === originalSnapshot.id
                      && persisted.type === originalSnapshot.type && persisted.size === originalSnapshot.size
                      && persisted.sha256 === originalSnapshot.sha256 && persisted.storagePath === originalSnapshot.storagePath
                      && persisted.blob instanceof Blob,
                    renameSuccessStatus
                  });
                })().catch(error => done({error:String(error && error.message || error)}));
            """)
            self.assert_true(
                bool(
                    resource_rename_result
                    and resource_rename_result.get('buttonOrderCorrect')
                    and resource_rename_result.get('modalOpened')
                    and resource_rename_result.get('blankBlocked')
                    and resource_rename_result.get('invalidBlocked')
                    and resource_rename_result.get('duplicateBlocked')
                    and resource_rename_result.get('renamed')
                    and resource_rename_result.get('modalClosed')
                    and resource_rename_result.get('persistedName') == 'selenium-resource-renamed.txt'
                    and resource_rename_result.get('cardName') == 'selenium-resource-renamed.txt'
                    and resource_rename_result.get('metadataDirty')
                    and resource_rename_result.get('invariantFields')
                    and '已修改为 selenium-resource-renamed.txt' in resource_rename_result.get('renameSuccessStatus', '')
                ),
                f"[{lang_name}] 浏览器资料重命名-下载左侧图标、页内校验、扩展名保护与 IndexedDB 持久化",
                f"资料重命名入口、校验、持久化或不可变文件字段错误：{resource_rename_result}",
            )

            resource_rename_cloud_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const app = window.app;
                  const userId = '00000000-0000-4000-8000-000000000001';
                  const target = app.resourceFiles.find(item => item.name === 'selenium-resource-renamed.txt');
                  const originals = {
                    fetch:app.fetchResourceCloudRows,
                    upload:app.uploadResourceWithRetry,
                    upsert:app.upsertResourceMetadataRows,
                    order:app.upsertResourceOrderRows
                  };
                  let uploadCalls = 0;
                  const metadataNames = [];
                  try {
                    app.fetchResourceCloudRows = async () => [{
                      language:app.RESOURCE_LANGUAGE, resource_id:target.id, name:'selenium-resource.txt',
                      mime_type:target.type, size:target.size, sha256:target.sha256,
                      storage_path:target.storagePath, sort_order:target.sortOrder,
                      order_updated_at:target.orderUpdatedAt, updated_at:target.updatedAt - 1, deleted_at:null
                    }];
                    app.uploadResourceWithRetry = async () => { uploadCalls += 1; return true; };
                    app.upsertResourceMetadataRows = async (token, uid, records) => {
                      metadataNames.push(...records.map(record => record.name));
                      return true;
                    };
                    app.upsertResourceOrderRows = async () => true;
                    const synced = await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId);
                    const current = app.resourceFiles.find(item => item.id === target.id);
                    done({
                      synced, uploadCalls, metadataNames,
                      name:current?.name || '', metadataDirty:current?.metadataDirty,
                      blobPreserved:current?.blob instanceof Blob
                    });
                  } catch (error) {
                    done({error:String(error && error.message || error), uploadCalls, metadataNames});
                  } finally {
                    app.fetchResourceCloudRows = originals.fetch;
                    app.uploadResourceWithRetry = originals.upload;
                    app.upsertResourceMetadataRows = originals.upsert;
                    app.upsertResourceOrderRows = originals.order;
                  }
                })();
            """)
            self.assert_true(
                bool(
                    resource_rename_cloud_result
                    and resource_rename_cloud_result.get('synced')
                    and resource_rename_cloud_result.get('uploadCalls') == 0
                    and resource_rename_cloud_result.get('metadataNames') == ['selenium-resource-renamed.txt']
                    and resource_rename_cloud_result.get('name') == 'selenium-resource-renamed.txt'
                    and resource_rename_cloud_result.get('metadataDirty') is False
                    and resource_rename_cloud_result.get('blobPreserved')
                ),
                f"[{lang_name}] 浏览器资料重命名-云同步只更新名称元数据且不重复上传 Blob",
                f"资料改名触发了 Blob 上传、未清理待办或没有传播新名称：{resource_rename_cloud_result}",
            )

            resource_action_result = driver.execute_script("""
                const id = window.app.resourceFiles.find(item => item.name === 'selenium-resource-renamed.txt')?.id;
                const originalClick = HTMLAnchorElement.prototype.click;
                const clicks = [];
                HTMLAnchorElement.prototype.click = function() {
                  clicks.push({target:this.target || '', download:this.download || '', href:this.href || ''});
                };
                window.app.openResourceFile(id);
                window.app.downloadResourceFile(id);
                HTMLAnchorElement.prototype.click = originalClick;
                return clicks;
            """)
            self.assert_true(
                bool(
                    resource_action_result
                    and len(resource_action_result) == 2
                    and resource_action_result[0].get('target') == '_blank'
                    and resource_action_result[0].get('href', '').startswith('blob:')
                    and resource_action_result[1].get('download') == 'selenium-resource-renamed.txt'
                ),
                f"[{lang_name}] 浏览器资料库-文件卡片打开与原文件下载使用 Blob URL",
                f"打开或下载动作没有保留原文件：{resource_action_result}",
            )

            resource_image_preview_result = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const pngBase64 = 'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=';
                  const bytes = Uint8Array.from(atob(pngBase64), char => char.charCodeAt(0));
                  const file = new File([bytes], 'preview-regression.png', {type:'image/png'});
                  const originalOpen = window.open;
                  let openedWindows = 0;
                  try {
                    await window.app.handleResourceFiles([file]);
                    const record = window.app.resourceFiles.find(item => item.name === file.name);
                    window.open = () => { openedWindows += 1; return null; };
                    const opened = await window.app.openResourceFile(record?.id);
                    const modal = document.getElementById('resourceImagePreviewModal');
                    const image = document.getElementById('resourceImagePreview');
                    const title = document.getElementById('resourceImagePreviewTitle');
                    done({
                      id: record?.id || '', opened, openedWindows,
                      modalActive: !!modal?.classList.contains('active'),
                      ariaHidden: modal?.getAttribute('aria-hidden'),
                      imageSrc: image?.getAttribute('src') || '',
                      imageAlt: image?.alt || '', title: title?.textContent || '',
                      libraryActive: !!document.getElementById('resourceLibraryModal')?.classList.contains('active'),
                      objectUrlTracked: String(window.app._resourceImagePreviewObjectUrl || '').startsWith('blob:')
                    });
                  } catch (error) {
                    done({error:String(error), openedWindows});
                  } finally {
                    window.open = originalOpen;
                  }
                })();
            """)
            self.assert_true(
                bool(
                    resource_image_preview_result
                    and resource_image_preview_result.get('opened')
                    and resource_image_preview_result.get('openedWindows') == 0
                    and resource_image_preview_result.get('modalActive')
                    and resource_image_preview_result.get('ariaHidden') == 'false'
                    and resource_image_preview_result.get('imageSrc', '').startswith('blob:')
                    and resource_image_preview_result.get('imageAlt') == 'preview-regression.png'
                    and resource_image_preview_result.get('title') == 'preview-regression.png'
                    and resource_image_preview_result.get('libraryActive')
                    and resource_image_preview_result.get('objectUrlTracked')
                ),
                f"[{lang_name}] 浏览器资料图片-点击后在当前页面预览且不新开窗口",
                f"图片没有进入页内预览层或仍触发新窗口：{resource_image_preview_result}",
            )

            driver.find_element(By.ID, 'closeResourceImagePreviewBtn').click()
            resource_image_close_result = driver.execute_script("""
                const modal = document.getElementById('resourceImagePreviewModal');
                const image = document.getElementById('resourceImagePreview');
                return {
                  modalActive: !!modal?.classList.contains('active'),
                  ariaHidden: modal?.getAttribute('aria-hidden'),
                  hasImageSrc: image?.hasAttribute('src'),
                  trackedUrl: window.app._resourceImagePreviewObjectUrl || '',
                  libraryActive: !!document.getElementById('resourceLibraryModal')?.classList.contains('active')
                };
            """)
            self.assert_true(
                bool(
                    resource_image_close_result
                    and not resource_image_close_result.get('modalActive')
                    and resource_image_close_result.get('ariaHidden') == 'true'
                    and not resource_image_close_result.get('hasImageSrc')
                    and not resource_image_close_result.get('trackedUrl')
                    and resource_image_close_result.get('libraryActive')
                ),
                f"[{lang_name}] 浏览器资料图片-点击×关闭后回到列表并释放 Blob URL",
                f"关闭图片预览后没有恢复资料列表或仍残留临时图片：{resource_image_close_result}",
            )

            resource_image_cleanup = driver.execute_async_script("""
                const resourceId = arguments[0];
                const done = arguments[1];
                const originalConfirm = window.confirm;
                window.confirm = () => true;
                window.app.deleteResourceFile(resourceId).then(() => {
                  window.confirm = originalConfirm;
                  done(window.app.resourceFiles.map(item => item.name));
                }).catch(error => {
                  window.confirm = originalConfirm;
                  done({error:String(error)});
                });
            """, resource_image_preview_result.get('id') if resource_image_preview_result else None)
            self.assert_true(
                resource_image_cleanup == ['selenium-resource-renamed.txt'],
                f"[{lang_name}] 浏览器资料图片-预览测试文件清理后不影响原资料",
                f"图片测试文件清理异常：{resource_image_cleanup}",
            )

            resource_delete_result = driver.execute_async_script("""
                const done = arguments[0];
                const id = window.app.resourceFiles.find(item => item.name === 'selenium-resource-renamed.txt')?.id;
                const originalConfirm = window.confirm;
                window.confirm = () => true;
                window.app.deleteResourceFile(id).then(async () => {
                  window.confirm = originalConfirm;
                  const deletions = await window.app.getResourceDeletions();
                  const tombstone = deletions.find(item => String(item.id) === String(id));
                  done({
                    id,
                    count: window.app.resourceFiles.length,
                    empty: !!document.querySelector('#resourceFileList .resource-file-empty'),
                    tombstone: !!tombstone && Number(tombstone.deletedAt) > 0 && tombstone.syncedAt === 0
                  });
                }).catch(error => {
                  window.confirm = originalConfirm;
                  done({error:String(error)});
                });
            """)
            self.assert_true(
                bool(resource_delete_result and resource_delete_result.get('count') == 0 and resource_delete_result.get('empty') and resource_delete_result.get('tombstone')),
                f"[{lang_name}] 浏览器资料库-确认删除后持久化墓碑并恢复空状态",
                f"文件删除后 IndexedDB 或空状态未同步：{resource_delete_result}",
            )

            resource_delete_sync_result = driver.execute_async_script("""
                const targetId = arguments[0];
                const done = arguments[1];
                (async () => {
                  const app = window.app;
                  const userId = '00000000-0000-4000-8000-000000000001';
                  const originals = {
                    fetch: app.fetchResourceCloudRows,
                    upload: app.uploadResourceWithRetry,
                    upsert: app.upsertResourceMetadataRows,
                    remove: app.deleteResourceStorageObject
                  };
                  const order = [];
                  try {
                    app.fetchResourceCloudRows = async () => [];
                    app.uploadResourceWithRetry = async () => true;
                    app.upsertResourceMetadataRows = async (token, uid, records) => {
                      if (records.some(item => String(item.id || item.resource_id) === String(targetId))) order.push('metadata');
                    };
                    app.deleteResourceStorageObject = async (token, path) => {
                      if (path.includes(String(targetId))) order.push('storage-delete');
                      return true;
                    };
                    await app.syncResourceLibraryWithSupabase({access_token:'resource-test-token'}, userId);
                    const tombstones = await app.getResourceDeletions();
                    const target = tombstones.find(item => String(item.id) === String(targetId));
                    done({order, synced:!!target && Number(target.syncedAt) > 0, visible:app.resourceFiles.length});
                  } catch (error) {
                    done({error:String(error), order});
                  } finally {
                    app.fetchResourceCloudRows = originals.fetch;
                    app.uploadResourceWithRetry = originals.upload;
                    app.upsertResourceMetadataRows = originals.upsert;
                    app.deleteResourceStorageObject = originals.remove;
                  }
                })();
            """, resource_delete_result.get('id') if resource_delete_result else None)
            self.assert_true(
                bool(
                    resource_delete_sync_result
                    and resource_delete_sync_result.get('order') == ['metadata', 'storage-delete']
                    and resource_delete_sync_result.get('synced')
                    and resource_delete_sync_result.get('visible') == 0
                ),
                f"[{lang_name}] 浏览器资料云同步-删除先传播墓碑再删除 Storage 对象",
                f"资料删除传播顺序或已同步状态错误：{resource_delete_sync_result}",
            )
            driver.find_element(By.ID, 'closeResourceLibraryBtn').click()
            self.assert_true(
                not driver.execute_script("return document.getElementById('resourceLibraryModal')?.classList.contains('active');"),
                f"[{lang_name}] 浏览器资料库-关闭按钮退出弹窗",
                "资料库关闭按钮点击后弹窗仍处于 active 状态",
            )

            default_page_size_result = driver.execute_script("""
                const select = document.getElementById('pageSizeSelect');
                return {
                  appPageSize: window.app?.pageSize,
                  selectedValue: select?.value,
                  selectedOption: select?.selectedOptions?.[0]?.textContent.trim(),
                  allowedValues: Array.from(select?.options || []).map(option => option.value)
                };
            """)
            self.assert_true(
                bool(
                    default_page_size_result
                    and default_page_size_result.get('appPageSize') == 50
                    and default_page_size_result.get('selectedValue') == '50'
                    and default_page_size_result.get('selectedOption') == '50 条'
                    and default_page_size_result.get('allowedValues') == ['10', '20', '50']
                ),
                f"[{lang_name}] 浏览器分页-首次加载默认每页 50 条",
                f"默认分页状态不一致：{default_page_size_result}",
            )

            all_tag_dropdown_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                try {
                  const partOfSpeechValues = ['词汇', '动词', '形容词', '副词', '接续词', '连体词', '形容动词', '名词', '短语', '惯用句', '语法', '句型', '助词', '助动词'];
                  app.words = partOfSpeechValues.map((partOfSpeech, index) => ({
                    id: 'tag_filter_probe_' + index,
                    word: 'probe_' + index,
                    meaning: '测试',
                    partOfSpeech,
                    tags: index === 0 ? ['我的自定义标签'] : (index === 1 ? ['#第二个自定义标签'] : []),
                    mastered: false
                  }));
                  const available = app.getAllAvailableTags();
                  if (typeof app.renderTagDropdownMenu === 'function') app.renderTagDropdownMenu();
                  else app.renderTagDropdownItems();
                  const rendered = Array.from(document.querySelectorAll('#tagDropdownList .tag-name'))
                    .map(el => el.textContent.replace(/^#/, '').trim());
                  const tagButton = document.getElementById('tagDropdownBtn');
                  const partOfSpeechButton = document.getElementById('partOfSpeechDropdownBtn');
                  return {
                    available,
                    rendered,
                    compactIconButton: !!tagButton
                      && !tagButton.textContent.includes('标签')
                      && tagButton.textContent.includes('🏷️')
                      && tagButton.getAttribute('aria-label') === '按标签过滤'
                      && tagButton.getBoundingClientRect().width < partOfSpeechButton.getBoundingClientRect().width,
                    customTagsOnly: available.length === 2
                      && rendered.length === 2
                      && ['我的自定义标签', '第二个自定义标签'].every(tag => available.includes(tag) && rendered.includes(tag))
                      && partOfSpeechValues.every(partOfSpeech => !available.includes(partOfSpeech) && !rendered.includes(partOfSpeech))
                  };
                } finally {
                  app.words = originalWords;
                  app.renderWordList();
                  if (typeof app.renderTagDropdownMenu === 'function') app.renderTagDropdownMenu();
                  else app.renderTagDropdownItems();
                }
            """)
            self.assert_true(
                bool(all_tag_dropdown_result and all_tag_dropdown_result.get('customTagsOnly')),
                f"[{lang_name}] 浏览器标签下拉-仅渲染自定义 Tag 且不混入独立词性",
                f"标签列表错误：{all_tag_dropdown_result}",
            )
            self.assert_true(
                bool(all_tag_dropdown_result and all_tag_dropdown_result.get('compactIconButton')),
                f"[{lang_name}] 浏览器标签筛选-仅保留图案且实际宽度小于词性按钮",
                f"标签筛选按钮仍有文字或宽度未缩小：{all_tag_dropdown_result}",
            )

            tag_filter_reset_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalPartOfSpeech = new Set(app.selectedPartOfSpeech || []);
                const originalTags = new Set(app.selectedTags || []);
                const originalSearchQuery = app.searchQuery;
                const originalPage = app.currentPage;
                try {
                  app.words = [
                    {id:'tag_filter_alpha', word:'标签甲', meaning:'标签测试甲', partOfSpeech:'名词', tags:['联合标签'], mastered:false, rating:0, examples:[]},
                    {id:'tag_filter_beta', word:'标签乙', meaning:'标签测试乙', partOfSpeech:'动词', tags:['其他标签'], mastered:false, rating:0, examples:[]},
                    {id:'tag_filter_both', word:'标签丙', meaning:'标签测试丙', partOfSpeech:'短语', tags:['联合标签', '其他标签'], mastered:false, rating:0, examples:[]}
                  ];
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.searchQuery = '';
                  app.currentPage = 1;
                  app.renderWordList();
                  app.toggleTagFilter('联合标签');
                  app.toggleTagFilter('其他标签');
                  app.renderTagDropdownItems();

                  const badge = document.getElementById('tagDropdownBadge');
                  const button = document.getElementById('tagDropdownBtn');
                  const quickResetButton = document.getElementById('tagQuickResetBtn');
                  const dropdownMenu = document.getElementById('tagDropdownMenu');
                  const activeTagsBar = document.getElementById('activeTagsBar');
                  app.closeTagFilterDropdown();
                  const quickResetPlacementValid = quickResetButton?.parentElement?.id === 'tagDropdownContainer'
                    && quickResetButton?.previousElementSibling?.id === 'tagDropdownBtn';
                  const quickResetRect = quickResetButton?.getBoundingClientRect();
                  const quickResetVisibleWhileCollapsed = dropdownMenu?.style.display !== 'block'
                    && badge?.textContent === '2'
                    && badge?.style.display === 'inline-flex'
                    && quickResetButton?.style.display === 'inline-flex'
                    && getComputedStyle(quickResetButton).display !== 'none'
                    && quickResetRect?.width >= 26
                    && quickResetRect?.height >= 26;
                  const oldSummaryHidden = activeTagsBar?.innerHTML === ''
                    && activeTagsBar?.style.display === 'none'
                    && activeTagsBar?.getAttribute('aria-hidden') === 'true';

                  app.currentPage = 3;
                  quickResetButton?.click();
                  const idsAfterQuickReset = app.getSearchFilteredWords().map(word => word.id).sort();
                  const quickResetRestoredAllTags = app.selectedTags.size === 0
                    && app.currentPage === 1
                    && idsAfterQuickReset.join('|') === ['tag_filter_alpha', 'tag_filter_beta', 'tag_filter_both'].join('|')
                    && badge?.style.display === 'none'
                    && badge?.textContent === '0'
                    && quickResetButton?.style.display === 'none'
                    && !button?.classList.contains('has-active-tags');

                  const resetButton = document.getElementById('tagDropdownResetBtn');
                  const resetPlacementValid = resetButton?.parentElement?.id === 'tagDropdownMenu'
                    && resetButton?.previousElementSibling?.id === 'tagDropdownList';
                  app.toggleTagFilter('联合标签');
                  app.toggleTagFilter('其他标签');
                  app.currentPage = 3;
                  resetButton?.click();
                  app.renderTagDropdownItems();
                  const idsAfterFooterReset = app.getSearchFilteredWords().map(word => word.id).sort();
                  const footerResetRestoredAllTags = app.selectedTags.size === 0
                    && app.currentPage === 1
                    && idsAfterFooterReset.join('|') === ['tag_filter_alpha', 'tag_filter_beta', 'tag_filter_both'].join('|')
                    && badge?.style.display === 'none'
                    && badge?.textContent === '0'
                    && quickResetButton?.style.display === 'none'
                    && document.querySelectorAll('#tagDropdownList .tag-dropdown-item.selected').length === 0;
                  return {
                    quickResetPlacementValid,
                    quickResetVisibleWhileCollapsed,
                    oldSummaryHidden,
                    quickResetRestoredAllTags,
                    resetPlacementValid,
                    footerResetRestoredAllTags
                  };
                } finally {
                  app.words = originalWords;
                  app.selectedPartOfSpeech = originalPartOfSpeech;
                  app.selectedTags = originalTags;
                  app.searchQuery = originalSearchQuery;
                  app.currentPage = originalPage;
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('quickResetPlacementValid')),
                f"[{lang_name}] 浏览器标签筛选-快捷重置紧邻 Tag 图标右侧",
                f"Tag 快捷重置位置错误：{tag_filter_reset_result}",
            )
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('quickResetVisibleWhileCollapsed')),
                f"[{lang_name}] 浏览器标签筛选-收起且有数字时显示可点击快捷重置",
                f"Tag 快捷重置显隐或尺寸错误：{tag_filter_reset_result}",
            )
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('oldSummaryHidden')),
                f"[{lang_name}] 浏览器标签筛选-搜索框下方旧摘要保持隐藏",
                f"activeTagsBar 仍显示内容：{tag_filter_reset_result}",
            )
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('quickResetRestoredAllTags')),
                f"[{lang_name}] 浏览器标签筛选-快捷重置清空选择并恢复显示全部",
                f"Tag 快捷重置未恢复默认状态：{tag_filter_reset_result}",
            )
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('resetPlacementValid')),
                f"[{lang_name}] 浏览器标签筛选-下拉重置固定在滚动列表底部",
                f"Tag 下拉重置位置错误：{tag_filter_reset_result}",
            )
            self.assert_true(
                bool(tag_filter_reset_result and tag_filter_reset_result.get('footerResetRestoredAllTags')),
                f"[{lang_name}] 浏览器标签筛选-下拉底部重置清空选择并恢复显示全部",
                f"Tag 下拉重置未恢复默认状态：{tag_filter_reset_result}",
            )

            part_of_speech_filter_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalPartOfSpeech = new Set(app.selectedPartOfSpeech || []);
                const originalTags = new Set(app.selectedTags || []);
                const originalSearchQuery = app.searchQuery;
                const originalPage = app.currentPage;
                try {
                  app.words = [
                    {id:'pos_filter_noun', word:'词性名词', meaning:'名词测试', partOfSpeech:'名词', tags:['联合筛选'], mastered:false, rating:0, examples:[]},
                    {id:'pos_filter_verb', word:'词性动词', meaning:'动词测试', partOfSpeech:'动词', tags:['其他标签'], mastered:false, rating:0, examples:[]},
                    {id:'pos_filter_phrase', word:'词性短语', meaning:'短语测试', partOfSpeech:'短语', tags:['联合筛选'], mastered:false, rating:0, examples:[]},
                    {id:'pos_filter_custom', word:'词性短副', meaning:'动态词性测试', partOfSpeech:'短副', tags:[], mastered:false, rating:0, examples:[]},
                    {id:'pos_filter_multi', word:'词性多选', meaning:'多个词性测试', partOfSpeech:'动词、短语', tags:['联合筛选'], mastered:false, rating:0, examples:[]}
                  ];
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.searchQuery = '';
                  app.currentPage = 1;
                  app.renderWordList();
                  app.renderPartOfSpeechDropdownItems();
                  const available = app.getAllAvailablePartOfSpeech();
                  const rendered = Array.from(document.querySelectorAll('#partOfSpeechDropdownList .tag-name')).map(el => el.textContent.trim());
                  app.renderPartOfSpeechOptions();
                  const suggested = Array.from(document.querySelectorAll('#partOfSpeechOptions .part-of-speech-option')).map(el => el.querySelector('span:last-child')?.textContent.trim());
                  const partOfSpeechInput = document.getElementById('inputPartOfSpeech');
                  const partOfSpeechOptions = document.getElementById('partOfSpeechOptions');
                  app.openWordModal();
                  partOfSpeechInput.click();
                  const clickOpenedAllSuggestions = partOfSpeechOptions.hidden === false
                    && getComputedStyle(partOfSpeechOptions).display !== 'none'
                    && Array.from(partOfSpeechOptions.querySelectorAll('.part-of-speech-option')).map(el => el.querySelector('span:last-child')?.textContent.trim()).sort().join('|') === ['动词', '名词', '短副', '短语'].sort().join('|');
                  app.selectPartOfSpeechOption('名词');
                  const firstSelectionCloses = partOfSpeechInput.value === '名词'
                    && partOfSpeechOptions.hidden === true
                    && partOfSpeechInput.getAttribute('aria-expanded') === 'false';
                  app.openPartOfSpeechOptions(true);
                  const firstSelectionRestored = partOfSpeechOptions.querySelectorAll('.part-of-speech-option.selected').length === 1
                    && partOfSpeechOptions.querySelector('.part-of-speech-option.selected')?.getAttribute('aria-selected') === 'true';
                  app.selectPartOfSpeechOption('动词');
                  const multiSelectClosesAfterEach = partOfSpeechInput.value === '名词、动词'
                    && partOfSpeechOptions.hidden === true;
                  app.openPartOfSpeechOptions(true);
                  const multiSelectionRestored = partOfSpeechOptions.hidden === false
                    && partOfSpeechOptions.querySelectorAll('.part-of-speech-option.selected').length === 2
                    && Array.from(partOfSpeechOptions.querySelectorAll('.part-of-speech-option.selected')).every(option => option.getAttribute('aria-selected') === 'true');
                  app.selectPartOfSpeechOption('名词');
                  const secondClickCancelsAndCloses = partOfSpeechInput.value === '动词'
                    && partOfSpeechOptions.hidden === true;
                  app.openPartOfSpeechOptions(true);
                  const cancellationRestored = partOfSpeechOptions.hidden === false
                    && partOfSpeechOptions.querySelectorAll('.part-of-speech-option.selected').length === 1;
                  app.closeWordModal();
                  app.togglePartOfSpeechFilter('名词');
                  const nounOnly = app.getSearchFilteredWords().map(word => word.id);
                  app.togglePartOfSpeechFilter('动词');
                  const nounOrVerb = app.getSearchFilteredWords().map(word => word.id).sort();
                  app.selectedTags = new Set(['联合筛选']);
                  app.renderWordList();
                  const combined = app.getSearchFilteredWords().map(word => word.id);
                  const badge = document.getElementById('partOfSpeechDropdownBadge');
                  const button = document.getElementById('partOfSpeechDropdownBtn');
                  const activeBadgeCount = badge?.textContent;
                  const activeBadgeVisible = badge?.style.display === 'inline-flex';
                  const activeButton = button?.classList.contains('has-active-part-of-speech') === true;
                  const multiWordBadges = Array.from(document.querySelector('[data-id="pos_filter_multi"]')?.querySelectorAll('.part-of-speech-label') || []).map(label => label.textContent.trim());
                  const multiValueCountedPerPart = app.getPartOfSpeechCount('动词') === 2
                    && app.getPartOfSpeechCount('短语') === 2;

                  const quickResetButton = document.getElementById('partOfSpeechQuickResetBtn');
                  const dropdownMenu = document.getElementById('partOfSpeechDropdownMenu');
                  app.closePartOfSpeechFilterDropdown();
                  const quickResetPlacementValid = quickResetButton?.parentElement?.id === 'partOfSpeechDropdownContainer'
                    && quickResetButton?.previousElementSibling?.id === 'partOfSpeechDropdownBtn';
                  const quickResetRect = quickResetButton?.getBoundingClientRect();
                  const quickResetVisibleWhileCollapsed = dropdownMenu?.style.display !== 'block'
                    && quickResetButton?.style.display === 'inline-flex'
                    && getComputedStyle(quickResetButton).display !== 'none'
                    && quickResetRect?.width >= 26
                    && quickResetRect?.height >= 26;
                  app.currentPage = 3;
                  quickResetButton?.click();
                  const idsAfterQuickReset = app.getSearchFilteredWords().map(word => word.id).sort();
                  const quickResetRestoredAllPartOfSpeech = app.selectedPartOfSpeech.size === 0
                    && app.selectedTags.has('联合筛选')
                    && app.currentPage === 1
                    && idsAfterQuickReset.join('|') === ['pos_filter_multi', 'pos_filter_noun', 'pos_filter_phrase'].join('|')
                    && badge?.style.display === 'none'
                    && badge?.textContent === '0'
                    && quickResetButton?.style.display === 'none'
                    && !button?.classList.contains('has-active-part-of-speech');

                  const resetButton = document.getElementById('partOfSpeechDropdownResetBtn');
                  const resetPlacementValid = resetButton?.parentElement?.id === 'partOfSpeechDropdownMenu'
                    && resetButton?.previousElementSibling?.id === 'partOfSpeechDropdownList';
                  app.selectedTags = new Set();
                  app.togglePartOfSpeechFilter('名词');
                  app.togglePartOfSpeechFilter('动词');
                  app.currentPage = 3;
                  resetButton?.click();
                  const idsAfterReset = app.getSearchFilteredWords().map(word => word.id).sort();
                  const resetRestoredAll = app.selectedPartOfSpeech.size === 0
                    && app.currentPage === 1
                    && idsAfterReset.join('|') === ['pos_filter_custom', 'pos_filter_multi', 'pos_filter_noun', 'pos_filter_phrase', 'pos_filter_verb'].join('|')
                    && badge?.style.display === 'none'
                    && badge?.textContent === '0'
                    && !button?.classList.contains('has-active-part-of-speech')
                    && document.querySelectorAll('#partOfSpeechDropdownList .tag-dropdown-item.selected').length === 0;

                  // 回归用户反馈：内部残留 3 个已不存在的词性时，Badge 曾显示 3、下拉却零勾选，并把统计筛成 0。
                  app.selectedPartOfSpeech = new Set(['失效词性甲', '失效词性乙', '失效词性丙']);
                  app.renderWordList();
                  app.renderPartOfSpeechDropdownItems();
                  const checkedAfterStaleState = document.querySelectorAll('#partOfSpeechDropdownList .tag-dropdown-item.selected').length;
                  const staleStateSelfHealed = app.selectedPartOfSpeech.size === 0
                    && badge?.style.display === 'none'
                    && !button?.classList.contains('has-active-part-of-speech')
                    && checkedAfterStaleState === 0
                    && Number(document.getElementById('count-all')?.textContent) === 5;
                  return {
                    available,
                    rendered,
                    suggested,
                    clickOpenedAllSuggestions,
                    firstSelectionCloses,
                    firstSelectionRestored,
                    multiSelectClosesAfterEach,
                    multiSelectionRestored,
                    secondClickCancelsAndCloses,
                    cancellationRestored,
                    nounOnly,
                    nounOrVerb,
                    combined,
                    multiWordBadges,
                    multiValueCountedPerPart,
                    badgeCount: activeBadgeCount,
                    badgeVisible: activeBadgeVisible,
                    buttonActive: activeButton,
                    quickResetPlacementValid,
                    quickResetVisibleWhileCollapsed,
                    quickResetRestoredAllPartOfSpeech,
                    resetPlacementValid,
                    resetRestoredAll,
                    staleStateSelfHealed
                  };
                } finally {
                  app.words = originalWords;
                  app.selectedPartOfSpeech = originalPartOfSpeech;
                  app.selectedTags = originalTags;
                  app.searchQuery = originalSearchQuery;
                  app.currentPage = originalPage;
                  app.renderWordList();
                }
            """)
            part_of_speech_filter_ok = bool(
                part_of_speech_filter_result
                and sorted(part_of_speech_filter_result.get('available') or []) == ['动词', '名词', '短副', '短语']
                and sorted(part_of_speech_filter_result.get('rendered') or []) == ['动词', '名词', '短副', '短语']
                and part_of_speech_filter_result.get('nounOnly') == ['pos_filter_noun']
                and part_of_speech_filter_result.get('nounOrVerb') == ['pos_filter_multi', 'pos_filter_noun', 'pos_filter_verb']
                and part_of_speech_filter_result.get('combined') == ['pos_filter_noun', 'pos_filter_multi']
                and part_of_speech_filter_result.get('badgeCount') == '2'
                and part_of_speech_filter_result.get('badgeVisible')
                and part_of_speech_filter_result.get('buttonActive')
            )
            self.assert_true(
                part_of_speech_filter_ok,
                f"[{lang_name}] 浏览器词性筛选-独立多选、计数及 Tag 联合过滤完整",
                f"词性筛选运行结果异常：{part_of_speech_filter_result}",
            )
            self.assert_true(
                bool(part_of_speech_filter_result
                     and sorted(part_of_speech_filter_result.get('suggested') or []) == ['动词', '名词', '短副', '短语']
                     and part_of_speech_filter_result.get('clickOpenedAllSuggestions')
                     and part_of_speech_filter_result.get('firstSelectionCloses')
                     and part_of_speech_filter_result.get('firstSelectionRestored')
                     and part_of_speech_filter_result.get('multiSelectClosesAfterEach')
                     and part_of_speech_filter_result.get('multiSelectionRestored')
                     and part_of_speech_filter_result.get('secondClickCancelsAndCloses')
                     and part_of_speech_filter_result.get('cancellationRestored')),
                f"[{lang_name}] 新增/编辑弹窗-词性候选每次选择后折叠且再次展开可多选或取消",
                f"弹窗词性建议未随当前词库同步：{part_of_speech_filter_result}",
            )
            self.assert_true(
                bool(part_of_speech_filter_result
                     and sorted(part_of_speech_filter_result.get('multiWordBadges') or []) == ['动词', '短语']
                     and part_of_speech_filter_result.get('multiValueCountedPerPart')),
                f"[{lang_name}] 浏览器词性多值-卡片独立 Badge 且各筛选计数分别命中",
                f"多词性展示或包含计数异常：{part_of_speech_filter_result}",
            )
            self.assert_true(
                bool(part_of_speech_filter_result and part_of_speech_filter_result.get('staleStateSelfHealed')),
                f"[{lang_name}] 浏览器词性筛选-无勾选时 Badge 归零且不会把统计筛成 0",
                f"失效词性状态未自动清理：{part_of_speech_filter_result}",
            )
            self.assert_true(
                bool(part_of_speech_filter_result
                     and part_of_speech_filter_result.get('resetPlacementValid')
                     and part_of_speech_filter_result.get('resetRestoredAll')),
                f"[{lang_name}] 浏览器词性筛选-底部重置按钮一键恢复显示全部",
                f"词性筛选重置按钮位置或运行结果异常：{part_of_speech_filter_result}",
            )
            self.assert_true(
                bool(part_of_speech_filter_result
                     and part_of_speech_filter_result.get('quickResetPlacementValid')
                     and part_of_speech_filter_result.get('quickResetVisibleWhileCollapsed')
                     and part_of_speech_filter_result.get('quickResetRestoredAllPartOfSpeech')),
                f"[{lang_name}] 浏览器词性筛选-收起状态快捷重置按钮按数量显隐并恢复全部词性",
                f"收起状态快捷重置按钮位置、显隐或运行结果异常：{part_of_speech_filter_result}",
            )

            inline_existing_tag_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalPending = app.getPendingCloudChanges();
                const originalState = {
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchTerm: app.searchTerm,
                  currentPage: app.currentPage
                };
                const prefix = app.RESOURCE_LANGUAGE;
                const targetId = prefix + '_inline_existing_target';
                try {
                  app.words = [
                    {id:targetId, word:'Tag目标词', meaning:'测试已有标签选择', partOfSpeech:'名词', tags:[], rating:0, mastered:false, examples:[], updatedAt:1001},
                    {id:prefix + '_inline_existing_source_a', word:'来源甲', meaning:'来源', partOfSpeech:'名词', tags:['自定义甲','易忘'], rating:0, mastered:false, examples:[], updatedAt:1002},
                    {id:prefix + '_inline_existing_source_b', word:'来源乙', meaning:'来源', partOfSpeech:'动词', tags:['自定义乙'], rating:0, mastered:false, examples:[], updatedAt:1003}
                  ];
                  app.currentFilter = 'all';
                  app.subFilter = 'all';
                  app.searchTerm = '';
                  app.currentPage = 1;
                  app.refreshWordFingerprints();
                  app.renderWordList();
                  const card = document.querySelector(`.word-card[data-id="${targetId}"]`);
                  const nextCard = card && card.nextElementSibling && card.nextElementSibling.classList.contains('word-card') ? card.nextElementSibling : null;
                  const cardHeightBefore = card ? card.getBoundingClientRect().height : 0;
                  const addButton = card && card.querySelector('.add-tag-btn');
                  if (!addButton) return {error:'未找到卡片加 Tag 按钮'};
                  addButton.click();
                  const editor = document.getElementById('activeInlineTagEditor');
                  const input = editor && editor.querySelector('.inline-tag-input');
                  const dropdown = editor && editor.querySelector('.inline-existing-tags-dropdown');
                  const cardHeightAfter = card ? card.getBoundingClientRect().height : 0;
                  const dropdownRect = dropdown ? dropdown.getBoundingClientRect() : null;
                  const nextCardRect = nextCard ? nextCard.getBoundingClientRect() : null;
                  const optionTexts = editor ? [...editor.querySelectorAll('.inline-existing-tag-option')].map(option => option.textContent.trim()) : [];
                  const startsWithReusableDropdown = !!editor && !!input
                    && !editor.querySelector('.inline-quick-tag-chip')
                    && !editor.querySelector('.inline-existing-tags-header')
                    && !editor.textContent.includes('选择词库已有 Tag')
                    && optionTexts.includes('#自定义甲') && optionTexts.includes('#自定义乙')
                    && optionTexts.includes('#易忘')
                    && !optionTexts.includes('#名词') && !optionTexts.includes('#动词');
                  const floatsOverFollowingCard = !!dropdown && getComputedStyle(dropdown).position === 'absolute'
                    && cardHeightAfter <= cardHeightBefore + 8
                    && (!nextCardRect || (dropdownRect && dropdownRect.bottom > nextCardRect.top))
                    && Number.parseInt(getComputedStyle(dropdown).zIndex || '0', 10) >= 1300;
                  input.value = '自定义乙';
                  input.dispatchEvent(new Event('input', {bubbles:true}));
                  const visibleAfterFilter = [...editor.querySelectorAll('.inline-existing-tag-option')]
                    .filter(option => option.style.display !== 'none')
                    .map(option => option.textContent.trim());
                  input.value = '';
                  input.dispatchEvent(new Event('input', {bubbles:true}));
                  const reusableOption = [...editor.querySelectorAll('.inline-existing-tag-option')]
                    .find(option => option.textContent.trim() === '#自定义甲');
                  const reusableRect = reusableOption ? reusableOption.getBoundingClientRect() : null;
                  const hitTarget = reusableRect
                    ? document.elementFromPoint(reusableRect.left + reusableRect.width / 2, reusableRect.top + reusableRect.height / 2)
                    : null;
                  const hitOption = hitTarget && hitTarget.closest('.inline-existing-tag-option');
                  const pointerHitIsOption = hitOption === reusableOption;
                  if (hitOption) {
                    hitOption.dispatchEvent(new PointerEvent('pointerdown', {
                      bubbles:true,
                      cancelable:true,
                      pointerType:'mouse',
                      clientX:reusableRect.left + reusableRect.width / 2,
                      clientY:reusableRect.top + reusableRect.height / 2
                    }));
                  }
                  const selectedExistingTag = app.words.find(word => word.id === targetId)?.tags.includes('自定义甲') === true;
                  return {
                    startsWithReusableDropdown,
                    floatsOverFollowingCard,
                    pointerHitIsOption,
                    filtersExistingTags: visibleAfterFilter.length === 1 && visibleAfterFilter[0] === '#自定义乙',
                    selectedExistingTag
                  };
                } finally {
                  app.words = originalWords;
                  app.currentFilter = originalState.currentFilter;
                  app.subFilter = originalState.subFilter;
                  app.searchTerm = originalState.searchTerm;
                  app.currentPage = originalState.currentPage;
                  app.savePendingCloudChanges(originalPending);
                  app.persistSyncedData();
                  app.refreshWordFingerprints();
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(inline_existing_tag_result and inline_existing_tag_result.get('startsWithReusableDropdown')),
                f"[{lang_name}] 浏览器卡片加 Tag-不显示固定易忘或多余标题并列出已有 Tag",
                f"已有 Tag 下拉内容错误、未排除当前卡片 Tag，或仍存在固定易忘/标题文字：{inline_existing_tag_result}",
            )
            self.assert_true(
                bool(inline_existing_tag_result and inline_existing_tag_result.get('floatsOverFollowingCard')),
                f"[{lang_name}] 浏览器卡片加 Tag-下拉浮层覆盖后续卡片且不撑高当前卡片",
                f"下拉框仍扩大卡片高度、没有覆盖后续卡片或浮层层级不足：{inline_existing_tag_result}",
            )
            self.assert_true(
                bool(inline_existing_tag_result and inline_existing_tag_result.get('filtersExistingTags')),
                f"[{lang_name}] 浏览器卡片加 Tag-输入文字实时筛选已有 Tag 下拉框",
                f"输入筛选没有只保留匹配 Tag：{inline_existing_tag_result}",
            )
            self.assert_true(
                bool(inline_existing_tag_result and inline_existing_tag_result.get('pointerHitIsOption')),
                f"[{lang_name}] 浏览器卡片加 Tag-浮层选项实际命中不被下方卡片抢走点击",
                f"elementFromPoint 命中的不是 Tag 选项，说明下方卡片仍覆盖点击层：{inline_existing_tag_result}",
            )
            self.assert_true(
                bool(inline_existing_tag_result and inline_existing_tag_result.get('selectedExistingTag')),
                f"[{lang_name}] 浏览器卡片加 Tag-pointerdown 在 blur 重绘前完成选择并持久化",
                f"真实指针按下已有 Tag 后没有加入目标卡片：{inline_existing_tag_result}",
            )

            driver.find_element(By.ID, 'cloudSyncBtn').click()
            WebDriverWait(driver, 5).until(
                lambda active_driver: active_driver.execute_script(
                    "const m=document.getElementById('cloudSyncOptionsModal'); return !!m && m.style.display==='flex';"
                )
            )
            cloud_option_defaults = driver.execute_script("""
                const upload = document.getElementById('cloudUploadLocalCheckbox');
                const download = document.getElementById('cloudDownloadLatestCheckbox');
                const resources = document.getElementById('cloudSyncResourcesCheckbox');
                const execute = document.getElementById('cloudSyncExecuteBtn');
                const warning = document.getElementById('cloudDownloadDiscardWarning');
                return !!upload && !!download && !!resources && !!execute && !!warning
                  && !upload.checked && !download.checked && !resources.checked && execute.disabled
                  && warning.style.display === 'none';
            """)
            self.assert_true(
                bool(cloud_option_defaults),
                f"[{lang_name}] 浏览器真实点击-云同步三项默认均不勾选以防误上传",
                "打开云同步选择窗口后有选项被默认勾选，仍可能误传或误覆盖",
            )

            cloud_undo_controls = driver.execute_async_script("""
                const done = arguments[0];
                (async () => {
                  const history = await window.app.getCloudSyncUndoHistory();
                  const undo = document.getElementById('cloudSyncUndoBtn');
                  const historyButton = document.getElementById('cloudSyncHistoryBtn');
                  done({
                    historyLength:history.length,
                    controlsPresent:!!undo && !!historyButton,
                    stateMatches:!!undo && !!historyButton && undo.disabled === (history.length === 0) && historyButton.disabled === (history.length === 0)
                  });
                })().catch(error => done({error:String(error && error.message || error)}));
            """)
            self.assert_true(
                bool(cloud_undo_controls and cloud_undo_controls.get('controlsPresent') and cloud_undo_controls.get('stateMatches')),
                f"[{lang_name}] 浏览器云同步-撤销与历史按钮按本机快照状态安全启停",
                f"撤销入口缺失或没有根据 IndexedDB 历史启停：{cloud_undo_controls}",
            )

            driver.find_element(By.ID, 'cloudSyncResourcesCheckbox').click()
            resource_only_option = driver.execute_script("""
                const execute = document.getElementById('cloudSyncExecuteBtn');
                const discard = document.getElementById('cloudDownloadDiscardWarning');
                const uploadOnly = document.getElementById('cloudUploadOnlyNotice');
                return !!execute && !execute.disabled
                  && discard.style.display === 'none' && uploadOnly.style.display === 'none';
            """)
            self.assert_true(
                bool(resource_only_option),
                f"[{lang_name}] 浏览器云同步-可只选择学习资料且不触发词库覆盖警告",
                "资料同步仍依赖词库上传/下载，或错误触发词库覆盖警告",
            )
            driver.find_element(By.ID, 'cloudSyncResourcesCheckbox').click()

            driver.find_element(By.ID, 'cloudDownloadLatestCheckbox').click()
            download_only_warning = driver.execute_script("""
                const execute = document.getElementById('cloudSyncExecuteBtn');
                const warning = document.getElementById('cloudDownloadDiscardWarning');
                return !!execute && !execute.disabled && !!warning && warning.style.display === 'block'
                  && warning.textContent.includes('永久丢弃本浏览器未上传的修改');
            """)
            self.assert_true(
                bool(download_only_warning),
                f"[{lang_name}] 浏览器云同步-只勾选同步云端时显示本地修改丢弃警告",
                "下载覆盖模式未显示醒目的不可逆丢弃提醒",
            )

            driver.find_element(By.ID, 'cloudUploadLocalCheckbox').click()
            driver.find_element(By.ID, 'cloudDownloadLatestCheckbox').click()
            upload_only_warning = driver.execute_script("""
                const warning = document.getElementById('cloudUploadOnlyNotice');
                return !!warning && warning.style.display === 'block'
                  && warning.textContent.includes('完整词库覆盖云端')
                  && warning.textContent.includes('云端独有');
            """)
            self.assert_true(
                bool(upload_only_warning),
                f"[{lang_name}] 浏览器云同步-只上传时明确提示本地整库成为云端最新版本",
                "只上传模式未说明会覆盖云端并删除云端独有内容",
            )

            driver.find_element(By.ID, 'cloudDownloadLatestCheckbox').click()
            driver.find_element(By.ID, 'cloudSyncExecuteBtn').click()
            WebDriverWait(driver, 5).until(
                lambda active_driver: active_driver.execute_script(
                    "const m=document.getElementById('cloudAuthModal'); return !!m && m.style.display==='flex';"
                )
            )
            cloud_auth_visible = driver.execute_script(
                "const o=window.app.pendingCloudSyncSelection; return !!document.getElementById('cloudAuthEmail') && !!document.getElementById('cloudAuthPassword') && !!o && o.uploadLocal===true && o.downloadCloud===true;"
            )
            self.assert_true(
                cloud_auth_visible,
                f"[{lang_name}] 浏览器真实点击-选择同步方向后打开登录并保留所选模式",
                "未登录时执行云同步没有展示登录界面，或登录前丢失了所选同步方向",
            )

            driver.execute_script("""
                window.__originalCloudAuthRequest = window.app.cloudAuthRequest;
                window.__signupProbe = null;
                window.app.cloudAuthRequest = async function(path, body) {
                  window.__signupProbe = {path, body};
                  await new Promise(resolve => setTimeout(resolve, 80));
                  return {user:{id:'pending-email-confirmation'}, session:null};
                };
                document.getElementById('cloudAuthEmail').value = 'signup-test@example.com';
                document.getElementById('cloudAuthPassword').value = 'safe-test-password';
            """)
            driver.find_element(By.ID, 'cloudSignUpBtn').click()
            WebDriverWait(driver, 5).until(
                lambda active_driver: '注册请求已提交' in active_driver.find_element(By.ID, 'cloudAuthStatus').text
            )
            signup_result = driver.execute_script("""
                const probe = window.__signupProbe;
                const status = document.getElementById('cloudAuthStatus');
                const button = document.getElementById('cloudSignUpBtn');
                window.app.cloudAuthRequest = window.__originalCloudAuthRequest;
                return {
                  requested: !!probe && probe.path.startsWith('signup?redirect_to=') && probe.body.email === 'signup-test@example.com',
                  redirectCorrect: !!probe && decodeURIComponent(probe.path.split('redirect_to=')[1] || '').includes('evie410927.github.io/Evie-study/standalone_' + window.app.RESOURCE_LANGUAGE + '_vocab.html'),
                  statusVisible: !!status && status.style.display === 'block' && status.textContent.includes('注册请求已提交'),
                  buttonRestored: !!button && !button.disabled && button.textContent === '首次注册'
                };
            """)
            self.assert_true(
                bool(signup_result and signup_result.get('requested')),
                f"[{lang_name}] 浏览器真实点击-首次注册按钮确实发起 signup 请求",
                "点击 #cloudSignUpBtn 后没有调用云端 signup 接口",
            )
            self.assert_true(
                bool(signup_result and signup_result.get('redirectCorrect')),
                f"[{lang_name}] 浏览器真实点击-确认邮件 redirect_to 指向当前 GitHub Pages 页面",
                "signup 请求仍会把邮箱确认链接导向 localhost 或错误语言页面",
            )
            self.assert_true(
                bool(signup_result and signup_result.get('statusVisible')),
                f"[{lang_name}] 浏览器真实点击-注册结果在登录弹窗内部清晰可见",
                "注册结果仍被弹窗遮挡或没有写入 #cloudAuthStatus",
            )
            self.assert_true(
                bool(signup_result and signup_result.get('buttonRestored')),
                f"[{lang_name}] 浏览器真实点击-注册完成后按钮恢复可再次操作",
                "注册请求结束后 #cloudSignUpBtn 仍处于禁用或加载状态",
            )

            callback_result = driver.execute_script("""
                const app = window.app;
                const originalSave = app.saveCloudSession;
                let captured = null;
                app.saveCloudSession = data => { captured = data; return data; };
                location.hash = '#access_token=callback-test-token&refresh_token=callback-refresh&expires_in=3600&type=signup';
                const consumed = app.consumeCloudAuthCallback();
                app.saveCloudSession = originalSave;
                return {consumed, captured, hashCleared: !location.hash};
            """)
            self.assert_true(
                bool(callback_result and callback_result.get('consumed') and callback_result.get('captured', {}).get('access_token') == 'callback-test-token'),
                f"[{lang_name}] 浏览器邮箱回跳-自动保存 Supabase 登录会话",
                "确认邮件返回页面后没有消费 access_token 并完成登录",
            )
            self.assert_true(
                bool(callback_result and callback_result.get('hashCleared')),
                f"[{lang_name}] 浏览器邮箱回跳-登录后清除地址栏敏感 token",
                "邮箱确认 token 仍残留在地址栏 hash 中",
            )
            driver.execute_script("window.app.closeCloudAuthModal()")

            manual_sync_result = driver.execute_async_script("""
                const done = arguments[0];
                const app = window.app;
                const originalGetSession = app.getCloudSession;
                const originalSync = app.syncWithSupabase;
                let calls = 0;
                app.getCloudSession = () => ({access_token:'auto-sync-test-token'});
                app.syncWithSupabase = async () => { calls += 1; return true; };
                const scheduled = app.scheduleCloudSync(0);
                setTimeout(() => {
                  app.getCloudSession = originalGetSession;
                  app.syncWithSupabase = originalSync;
                  done({scheduled, calls});
                }, 80);
            """)
            self.assert_true(
                bool(manual_sync_result and not manual_sync_result.get('scheduled') and manual_sync_result.get('calls') == 0),
                f"[{lang_name}] 浏览器本地编辑-不会绕过云端版本门禁自动上传",
                "本地编辑仍会自动调用同步引擎，可能在用户点击云朵前覆盖另一设备版本",
            )

            pending_rebuild_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalPending = app.getPendingCloudChanges();
                const migrationKey = app.CLOUD_FIELD_PENDING_MIGRATION_KEY;
                const originalMigration = migrationKey ? SafeStorage.getItem(migrationKey) : null;
                const prefix = app.RESOURCE_LANGUAGE;
                const id = prefix + '_pending_rebuild';
                try {
                  app.words = [{id, word:'本地改名', rating:4, createdAt:10, userEditedAt:400, updatedAt:500, fieldUpdatedAt:{word:400, rating:500}}];
                  app.savePendingCloudChanges({});
                  if (migrationKey) SafeStorage.removeItem(migrationKey);
                  const rebuilt = app.rebuildPendingFieldsFromWordMetadata();
                  const meta = app.getPendingCloudMeta(app.getPendingCloudChanges()[id]);
                  return {rebuilt, source:meta.source, fields:meta.fields, done:migrationKey && SafeStorage.getItem(migrationKey) === 'done'};
                } finally {
                  app.words = originalWords;
                  app.savePendingCloudChanges(originalPending);
                  if (migrationKey) {
                    if (originalMigration === null) SafeStorage.removeItem(migrationKey);
                    else SafeStorage.setItem(migrationKey, originalMigration);
                  }
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                }
            """)
            self.assert_true(
                bool(pending_rebuild_result and pending_rebuild_result.get('rebuilt') == 1 and pending_rebuild_result.get('source') == 'user' and set(pending_rebuild_result.get('fields', [])) == {'word', 'rating'} and pending_rebuild_result.get('done')),
                f"[{lang_name}] 浏览器升级迁移-现有改名与星级字段重新取得待上传状态",
                "旧版本中已改好的词名/星级没有从 fieldUpdatedAt 重建为明确的用户待上传字段",
            )

            rename_reconciliation_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalPending = app.getPendingCloudChanges();
                const prefix = app.RESOURCE_LANGUAGE;
                const target = prefix === 'kr' ? originalWords.find(word => word.word === '둥그라미') : originalWords.find(word => word && word.id);
                if (!target) return {targetFound:false};
                const originalName = target.word;
                const renamedName = prefix === 'kr' ? '동그라미' : `${originalName}（用户改名）`;
                const editAt = Date.now() + 1000;
                try {
                  const edited = {...target, word:renamedName, userEditedAt:editAt, updatedAt:editAt, fieldUpdatedAt:{...(target.fieldUpdatedAt || {}), word:editAt}};
                  const staleSample = {...target, word:originalName, userEditedAt:0, updatedAt:editAt + 100};
                  app.words = originalWords.flatMap(word => String(word.id) === String(target.id) ? [edited, staleSample] : [word]);
                  app.savePendingCloudChanges({});
                  app.refreshWordFingerprints();
                  app.loadSampleData(false);
                  const sameIdCards = app.words.filter(word => String(word.id) === String(target.id));
                  const pendingMeta = app.getPendingCloudMeta(app.getPendingCloudChanges()[String(target.id)]);
                  return {
                    targetFound:true,
                    onlyOneStableId:sameIdCards.length === 1,
                    renamedPreserved:sameIdCards.length === 1 && sameIdCards[0].word === renamedName,
                    oldSampleNotRevived:!app.words.some(word => String(word.id) === String(target.id) && word.word === originalName),
                    queuedAsUserEdit:pendingMeta.source === 'user'
                  };
                } finally {
                  app.words = originalWords;
                  app.savePendingCloudChanges(originalPending);
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                }
            """)
            self.assert_true(
                bool(rename_reconciliation_result and rename_reconciliation_result.get('targetFound') and rename_reconciliation_result.get('onlyOneStableId') and rename_reconciliation_result.get('renamedPreserved') and rename_reconciliation_result.get('oldSampleNotRevived') and rename_reconciliation_result.get('queuedAsUserEdit')),
                f"[{lang_name}] 浏览器数据升级-改词名后旧样本不复活且改名版本重新排队上传",
                "用户改词名后 loadSampleData 又补回同 ID 的旧词名，或没有保留并上传用户版本",
            )

            revision_gate_result = driver.execute_script("""
                const app = window.app;
                const originalWords = app.words;
                const originalDeleted = app.getDeletedRecords();
                const originalPending = app.getPendingCloudChanges();
                const originalBaseline = SafeStorage.getItem(app.CLOUD_BASE_REVISION_KEY);
                const prefix = app.RESOURCE_LANGUAGE;
                try {
                  app.words = [
                    {id: prefix + '_rating', word:'빼돌리다', meaning:'手机旧释义', rating:4, mastered:false, tags:[], updatedAt:400},
                    {id: prefix + '_circle', word:'둥그라미', meaning:'手机旧释义', rating:1, mastered:true, tags:[], updatedAt:401},
                    {id: prefix + '_status', word:'덤벙대다', meaning:'手机旧释义', rating:0, mastered:true, tags:[], updatedAt:402},
                    {id: prefix + '_new_word', word:'삐걱거리다', meaning:'本机新增词', rating:0, mastered:false, tags:[], createdAt:9003, updatedAt:9003}
                  ];
                  app.saveDeletedRecords({});
                  app.savePendingCloudChanges({
                    [prefix + '_rating']:{changedAt:9000, source:'user', fields:['rating']},
                    [prefix + '_circle']:{changedAt:9001, source:'user', fields:['word','rating','mastered']},
                    [prefix + '_status']:{changedAt:9002, source:'user', fields:['mastered']},
                    [prefix + '_new_word']:{changedAt:9003, source:'user', fields:['word','meaning','rating','mastered','tags']}
                  });
                  app.refreshWordFingerprints();
                  const cloudRows = [
                    {word_id:'__sync_meta__', updated_at:10000, deleted_at:null, payload:{schema:1, revision:2, updatedBy:'browser-device'}},
                    {word_id:prefix + '_rating', updated_at:500, deleted_at:null, payload:{id:prefix + '_rating', word:'빼돌리다', meaning:'浏览器释义', rating:5, mastered:false, tags:[]}},
                    {word_id:prefix + '_circle', updated_at:501, deleted_at:null, payload:{id:prefix + '_circle', word:'동그라미', meaning:'浏览器释义', rating:2, mastered:true, tags:[]}},
                    {word_id:prefix + '_status', updated_at:502, deleted_at:null, payload:{id:prefix + '_status', word:'덤벙대다', meaning:'浏览器释义', rating:0, mastered:false, tags:[]}}
                  ];
                  SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, '1');
                  const split = app.splitCloudRows(cloudRows);
                  const versionMismatch = app.getCloudBaselineRevision() !== split.revision;
                  const merged = app.mergeCloudRows(split.dataRows);
                  app.saveCloudBaselineRevision(split.revision);
                  const ratingWord = app.words.find(w => w.id === prefix + '_rating');
                  const circleWord = app.words.find(w => w.id === prefix + '_circle');
                  const statusWord = app.words.find(w => w.id === prefix + '_status');
                  const newWord = app.words.find(w => w.id === prefix + '_new_word');
                  const localChangesPreserved = ratingWord?.rating === 4 && ratingWord?.meaning === '浏览器释义'
                    && circleWord?.word === '둥그라미' && circleWord?.rating === 1 && circleWord?.mastered === true && circleWord?.meaning === '浏览器释义'
                    && statusWord?.mastered === true && statusWord?.meaning === '浏览器释义'
                    && newWord?.word === '삐걱거리다';
                  const pendingRows = app.buildCloudRows('00000000-0000-0000-0000-000000000000', split.dataRows, false);
                  const pendingPreserved = Object.keys(app.getPendingCloudChanges()).length === 4
                    && pendingRows.length === 4 && pendingRows.some(row => row.word_id === prefix + '_new_word' && row.payload.word === '삐걱거리다');
                  const metaExcluded = split.dataRows.length === 3 && !app.words.some(word => word.id === '__sync_meta__');
                  const fullBootstrapRows = app.buildCloudRows('00000000-0000-0000-0000-000000000000', split.dataRows, true);
                  const forceAllUploadsWholeLibrary = fullBootstrapRows.length === 4;
                  app.clearUploadedCloudChanges(pendingRows);
                  const cloudRowsAfterConflictUpload = split.dataRows.concat([
                    {word_id:prefix + '_new_word', updated_at:9003, deleted_at:null, payload:{...newWord}}
                  ]);
                  app.refreshWordFingerprints();
                  const before = Number(ratingWord.updatedAt || 0);
                  ratingWord.rating = 3;
                  app.markLocallyChangedWords();
                  const deltaRows = app.buildCloudRows('00000000-0000-0000-0000-000000000000', cloudRowsAfterConflictUpload, false);
                  const baselineMatchedDeltaUpload = app.getCloudBaselineRevision() === 2
                    && deltaRows.length === 1 && deltaRows[0].word_id === prefix + '_rating' && deltaRows[0].payload.rating === 3;
                  const localEditTracked = Number(ratingWord.updatedAt || 0) > before;
                  return {versionMismatch, merged, localChangesPreserved, pendingPreserved, metaExcluded, forceAllUploadsWholeLibrary, baselineMatchedDeltaUpload, localEditTracked};
                } finally {
                  app.words = originalWords;
                  app.saveDeletedRecords(originalDeleted);
                  app.savePendingCloudChanges(originalPending);
                  if (originalBaseline === null) SafeStorage.removeItem(app.CLOUD_BASE_REVISION_KEY);
                  else SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, originalBaseline);
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                }
            """)
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('versionMismatch')),
                f"[{lang_name}] 浏览器双设备模拟-准确识别另一设备整库新版本",
                "本机基线版本与云端版本不一致时没有识别出必须先下载",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('localChangesPreserved')),
                f"[{lang_name}] 浏览器双设备模拟-逐字段合并远端更新并保留本机用户编辑",
                "版本冲突后本机明确编辑字段被远端覆盖，或远端未冲突字段没有同步下来",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('pendingPreserved')),
                f"[{lang_name}] 浏览器双设备模拟-远端新版不会吞掉本机新增词与待上传队列",
                "版本冲突合并后本机新增的 삐걱거리다 消失，或没有继续进入差量上传",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('metaExcluded')),
                f"[{lang_name}] 浏览器双设备模拟-云端版本元数据不会渲染成单词卡片",
                "__sync_meta__ 被误当作普通词条载入列表",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('forceAllUploadsWholeLibrary')),
                f"[{lang_name}] 浏览器双设备模拟-首次点击设备建立完整云端基准",
                "新协议首次初始化没有上传本机完整词库，第二台设备可能得到残缺快照",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('baselineMatchedDeltaUpload')),
                f"[{lang_name}] 浏览器双设备模拟-基线一致后只上传重新修改的词条",
                "同步远端版本后重新修改时，不能按待上传队列进行安全差量上传",
            )
            self.assert_true(
                bool(revision_gate_result and revision_gate_result.get('localEditTracked')),
                f"[{lang_name}] 浏览器双设备模拟-本地任意字段编辑更新时间自动刷新",
                "Tag 等编辑没有更新卡片 updatedAt，无法可靠上传",
            )

            if lang_code == 'work':
                active_empty_cloud_result = driver.execute_script("""
                    const app = window.app;
                    const originalWords = app.words;
                    const id = 'work_active_empty_cloud_contract';
                    const ownsEmptyFields = value => ['word', 'meaning', 'partOfSpeech'].every(field =>
                      Object.prototype.hasOwnProperty.call(value || {}, field) && value[field] === ''
                    );
                    try {
                      const localWord = {
                        id,
                        word:'旧术语',
                        meaning:'旧中文释义',
                        partOfSpeech:'名词',
                        fieldUpdatedAt:{word:100, meaning:100, partOfSpeech:100},
                        updatedAt:100
                      };
                      const cloudPayload = {
                        id,
                        word:'',
                        meaning:'',
                        partOfSpeech:'',
                        fieldUpdatedAt:{word:200, meaning:200, partOfSpeech:200},
                        updatedAt:200
                      };
                      const merged = app.mergeWordFields(localWord, cloudPayload, 100, 200);
                      const blankWord = {
                        id,
                        word:'',
                        meaning:'',
                        partOfSpeech:'',
                        reading:'',
                        pronunciationNote:'',
                        enMeaning:'',
                        userNote:'',
                        example:'',
                        exampleTrans:'',
                        examples:[],
                        tags:[],
                        manualSimilarWordIds:[],
                        autoSimilarWordIds:[],
                        mastered:false,
                        rating:0,
                        createdAt:300,
                        updatedAt:300,
                        fieldUpdatedAt:{word:300, meaning:300, partOfSpeech:300}
                      };
                      app.words = [blankWord];
                      const rows = app.buildCloudRows('00000000-0000-0000-0000-000000000000', [], false);
                      const payload = rows.find(row => row.word_id === id)?.payload;
                      return {
                        newerCloudEmptyValuesWin: ownsEmptyFields(merged),
                        blankPayloadKeepsOwnProperties: ownsEmptyFields(payload),
                        blankPayloadStableId: payload?.id === id
                      };
                    } finally {
                      app.words = originalWords;
                    }
                """)
                self.assert_true(
                    bool(
                        active_empty_cloud_result
                        and active_empty_cloud_result.get('newerCloudEmptyValuesWin')
                        and active_empty_cloud_result.get('blankPayloadKeepsOwnProperties')
                        and active_empty_cloud_result.get('blankPayloadStableId')
                    ),
                    "[工作术语] 浏览器云同步-主动空值按字段时间覆盖并保留空字段 own-property",
                    "较新的云端空 word/meaning/partOfSpeech 未覆盖本地旧值，或全空卡 buildCloudRows payload 丢失空字段/稳定 ID",
                )

            strict_sync_flow_result = driver.execute_async_script("""
                const done = arguments[0];
                const app = window.app;
                const originalWords = app.words;
                const originalDeleted = app.getDeletedRecords();
                const originalPending = app.getPendingCloudChanges();
                const originalBaseline = SafeStorage.getItem(app.CLOUD_BASE_REVISION_KEY);
                const originals = {
                  getValidCloudSession:app.getValidCloudSession,
                  fetchCloudRows:app.fetchCloudRows,
                  upsertCloudRows:app.upsertCloudRows,
                  upsertCloudMeta:app.upsertCloudMeta,
                  upsertRawCloudRows:app.upsertRawCloudRows,
                  saveCloudSyncUndoSnapshot:app.saveCloudSyncUndoSnapshot,
                  syncResourceLibraryWithSupabase:app.syncResourceLibraryWithSupabase,
                  showToast:app.showToast
                };
                const prefix = app.RESOURCE_LANGUAGE;
                const id = prefix + '_strict_flow';
                const newId = prefix + '_strict_new_word';
                (async () => {
                  let rowUploadCalls = 0;
                  let metaUploadCalls = 0;
                  let uploadedRevision = null;
                  const toastMessages = [];
                  let cloudRows = [
                    {word_id:'__sync_meta__', updated_at:2000, deleted_at:null, payload:{schema:1, revision:2, updatedBy:'other-device'}},
                    {word_id:id, updated_at:2001, deleted_at:null, payload:{id, word:'远端版本', meaning:'远端修改', rating:5, mastered:true, tags:[]}}
                  ];
                  app.words = [
                    {id, word:'本机冲突版本', meaning:'本机修改', rating:1, mastered:false, tags:[], updatedAt:9999},
                    {id:newId, word:'삐걱거리다', meaning:'本机新增词', rating:0, mastered:false, tags:[], createdAt:10000, updatedAt:10000}
                  ];
                  app.saveDeletedRecords({});
                  app.savePendingCloudChanges({
                    [id]:{changedAt:9999, source:'user', fields:['word','rating','mastered']},
                    [newId]:{changedAt:10000, source:'user', fields:['word','meaning','rating','mastered','tags']}
                  });
                  await app.saveCloudBaselineRevision(1);
                  app.refreshWordFingerprints();
                  app.getValidCloudSession = async () => ({access_token:'strict-sync-token', user:{id:'00000000-0000-0000-0000-000000000000'}});
                  app.fetchCloudRows = async () => cloudRows;
                  app.upsertCloudRows = async (token, userId, rows, forceAll) => {
                    rowUploadCalls += 1;
                    return app.buildCloudRows(userId, rows, forceAll);
                  };
                  app.upsertCloudMeta = async (token, userId, revision) => {
                    metaUploadCalls += 1;
                    uploadedRevision = revision;
                    return {revision};
                  };
                  app.showToast = message => toastMessages.push(String(message));

                  const firstToastStart = toastMessages.length;
                  const conflictSyncOk = await app.syncWithSupabase(true);
                  const firstSyncToasts = toastMessages.slice(firstToastStart);
                  const afterPull = app.words.find(word => word.id === id);
                  const newWordAfterConflict = app.words.find(word => word.id === newId);
                  const conflictMergedAndUploaded = conflictSyncOk
                    && rowUploadCalls === 1 && metaUploadCalls === 1 && uploadedRevision === 3
                    && afterPull?.word === '本机冲突版本' && afterPull?.rating === 1 && afterPull?.mastered === false
                    && newWordAfterConflict?.word === '삐걱거리다'
                    && Object.keys(app.getPendingCloudChanges()).length === 0
                    && app.getCloudBaselineRevision() === 3;
                  const firstSuccessNoticeSimple = firstSyncToasts.includes('✅ 上传完成，同步完成')
                    && firstSyncToasts.every(message => !message.includes('版本') && !message.includes('项数据'));

                  // 模拟另一设备基于版本 3 又上传了版本 4；本机此时没有修改，应只接收完整云端快照。
                  cloudRows = [
                    {word_id:'__sync_meta__', updated_at:3000, deleted_at:null, payload:{schema:1, revision:4, updatedBy:'other-device'}},
                    {word_id:id, updated_at:3001, deleted_at:null, payload:{id, word:'远端第二版', meaning:'远端再次修改', rating:3, mastered:false, tags:[]}},
                    {word_id:newId, updated_at:3002, deleted_at:null, payload:{id:newId, word:'삐걱거리다', meaning:'已上传的新词', rating:0, mastered:false, tags:[]}}
                  ];
                  const secondToastStart = toastMessages.length;
                  const secondPullOk = await app.syncWithSupabase(true);
                  const secondSyncToasts = toastMessages.slice(secondToastStart);
                  const afterSecondPull = app.words.find(word => word.id === id);
                  const secondRemoteSyncedWithoutRepeatedDiscard = secondPullOk
                    && rowUploadCalls === 1 && metaUploadCalls === 1
                    && afterSecondPull?.word === '远端第二版' && afterSecondPull?.rating === 3
                    && app.words.some(word => word.id === newId && word.word === '삐걱거리다')
                    && Object.keys(app.getPendingCloudChanges()).length === 0
                    && app.getCloudBaselineRevision() === 4
                    && secondSyncToasts.includes('✅ 同步完成')
                    && secondSyncToasts.every(message => !message.includes('版本') && !message.includes('项数据'));

                  afterSecondPull.rating = 4;
                  afterSecondPull.updatedAt = Date.now();
                  app.markPendingCloudChanges([id], afterSecondPull.updatedAt, 'user', {[id]:['rating']});
                  app.refreshWordFingerprints();
                  const uploadSyncOk = await app.syncWithSupabase(false);
                  const safeUploadAfterPull = uploadSyncOk
                    && rowUploadCalls === 2 && metaUploadCalls === 2
                    && uploadedRevision === 5 && app.getCloudBaselineRevision() === 5;
                  done({conflictMergedAndUploaded, firstSuccessNoticeSimple, secondRemoteSyncedWithoutRepeatedDiscard, safeUploadAfterPull});
                })().catch(error => done({error:String(error && error.message || error)})).finally(() => {
                  app.getValidCloudSession = originals.getValidCloudSession;
                  app.fetchCloudRows = originals.fetchCloudRows;
                  app.upsertCloudRows = originals.upsertCloudRows;
                  app.upsertCloudMeta = originals.upsertCloudMeta;
                  app.showToast = originals.showToast;
                  app.words = originalWords;
                  app.saveDeletedRecords(originalDeleted);
                  app.savePendingCloudChanges(originalPending);
                  if (originalBaseline === null) SafeStorage.removeItem(app.CLOUD_BASE_REVISION_KEY);
                  else SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, originalBaseline);
                  app._cloudSyncing = false;
                  app._cloudSyncPending = false;
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                });
            """)
            self.assert_true(
                bool(strict_sync_flow_result and strict_sync_flow_result.get('conflictMergedAndUploaded')),
                f"[{lang_name}] 浏览器真实同步门禁-远端版本较新时保留并上传本机新增词",
                f"同步主流程仍吞掉本机新增词或没有将合并结果上传：{strict_sync_flow_result}",
            )
            self.assert_true(
                bool(strict_sync_flow_result and strict_sync_flow_result.get('firstSuccessNoticeSimple')),
                f"[{lang_name}] 浏览器连续同步-上传成功提示简洁且不显示版本号或数量",
                f"首次冲突上传后的提示仍包含版本号、数量或冗长细节：{strict_sync_flow_result}",
            )
            self.assert_true(
                bool(strict_sync_flow_result and strict_sync_flow_result.get('secondRemoteSyncedWithoutRepeatedDiscard')),
                f"[{lang_name}] 浏览器连续同步-无新本机编辑时只接收完整远端版本",
                f"第二轮无本机修改时仍发生上传，或先前新增词未包含在云端快照中：{strict_sync_flow_result}",
            )
            self.assert_true(
                bool(strict_sync_flow_result and strict_sync_flow_result.get('safeUploadAfterPull')),
                f"[{lang_name}] 浏览器真实同步门禁-无损合并后后续修改仍可上传下一版本",
                f"完成远端同步并重新修改后仍不能安全上传：{strict_sync_flow_result}",
            )

            directional_sync_result = driver.execute_async_script("""
                const done = arguments[0];
                const app = window.app;
                const originalWords = app.words;
                const originalDeleted = app.getDeletedRecords();
                const originalPending = app.getPendingCloudChanges();
                const originalBaseline = SafeStorage.getItem(app.CLOUD_BASE_REVISION_KEY);
                const originals = {
                  getValidCloudSession:app.getValidCloudSession,
                  fetchCloudRows:app.fetchCloudRows,
                  upsertCloudRows:app.upsertCloudRows,
                  upsertCloudMeta:app.upsertCloudMeta,
                  upsertRawCloudRows:app.upsertRawCloudRows,
                  saveCloudSyncUndoSnapshot:app.saveCloudSyncUndoSnapshot,
                  syncResourceLibraryWithSupabase:app.syncResourceLibraryWithSupabase,
                  showToast:app.showToast
                };
                const prefix = app.RESOURCE_LANGUAGE;
                const sharedId = prefix + '_direction_shared';
                const localOnlyId = prefix + '_direction_local_only';
                const localUnchangedId = prefix + '_direction_local_unchanged';
                const cloudOnlyId = prefix + '_direction_cloud_only';
                const cloudRows = [
                  {word_id:'__sync_meta__', updated_at:7000, deleted_at:null, payload:{schema:1, revision:7, updatedBy:'other-browser'}},
                  {word_id:sharedId, updated_at:7001, deleted_at:null, payload:{id:sharedId, word:'云端保留词', meaning:'云端最新释义', rating:5, mastered:true, tags:[]}},
                  {word_id:cloudOnlyId, updated_at:7002, deleted_at:null, payload:{id:cloudOnlyId, word:'云端独有词', meaning:'只存在于云端', rating:2, mastered:false, tags:[]}}
                ];
                (async () => {
                  let rowUploadCalls = 0;
                  let metaUploadCalls = 0;
                  let sessionCalls = 0;
                  let uploadedRows = [];
                  let uploadedRevision = null;
                  const toasts = [];
                  app.getValidCloudSession = async () => {
                    sessionCalls += 1;
                    return {access_token:'direction-token', user:{id:'00000000-0000-0000-0000-000000000000'}};
                  };
                  app.fetchCloudRows = async () => cloudRows;
                  app.upsertCloudRows = async (token, userId, rows, forceAll, authoritative) => {
                    rowUploadCalls += 1;
                    uploadedRows = app.buildCloudRows(userId, rows, forceAll, authoritative);
                    return uploadedRows;
                  };
                  app.upsertCloudMeta = async (token, userId, revision) => {
                    metaUploadCalls += 1;
                    uploadedRevision = revision;
                    return true;
                  };
                  app.showToast = message => toasts.push(String(message));

                  app.words = [
                    {id:sharedId, word:'本机旧词', meaning:'本机未上传修改', rating:1, mastered:false, tags:[], updatedAt:9001},
                    {id:localOnlyId, word:'本机独有词', meaning:'本机新加内容', rating:0, mastered:false, tags:[], updatedAt:9002}
                  ];
                  app.saveDeletedRecords({[prefix + '_local_deleted']:{id:prefix + '_local_deleted', word:'本机删除项', deletedAt:9003}});
                  app.savePendingCloudChanges({
                    [sharedId]:{changedAt:9001, source:'user', fields:['meaning']},
                    [localOnlyId]:{changedAt:9002, source:'user', fields:['word','meaning']}
                  });
                  await app.saveCloudBaselineRevision(2);
                  const downloadStart = toasts.length;
                  const downloadOk = await app.syncWithSupabase(true, {uploadLocal:false, downloadCloud:true});
                  const downloadToasts = toasts.slice(downloadStart);
                  const historyAfterDownload = await app.getCloudSyncUndoHistory();
                  const downloadSnapshot = historyAfterDownload[0];
                  const downloadOnlyReplacedLocal = downloadOk
                    && rowUploadCalls === 0 && metaUploadCalls === 0
                    && app.words.length === 2
                    && app.words.some(word => word.id === sharedId && word.meaning === '云端最新释义')
                    && app.words.some(word => word.id === cloudOnlyId)
                    && !app.words.some(word => word.id === localOnlyId)
                    && Object.keys(app.getPendingCloudChanges()).length === 0
                    && Object.keys(app.getDeletedRecords()).length === 0
                    && app.getCloudBaselineRevision() === 7
                    && downloadToasts.includes('✅ 同步完成');
                  const downloadSnapshotCapturedBothSides = !!downloadSnapshot
                    && downloadSnapshot.action === '同步云端内容'
                    && downloadSnapshot.local.words.some(word => word.id === localOnlyId)
                    && Object.keys(downloadSnapshot.local.pendingCloudChanges || {}).length === 2
                    && downloadSnapshot.cloud.revision === 7
                    && downloadSnapshot.cloud.rows.some(row => row.word_id === cloudOnlyId);

                  rowUploadCalls = 0;
                  metaUploadCalls = 0;
                  uploadedRows = [];
                  app.words = [
                    {id:sharedId, word:'本机上传词', meaning:'当前本地版本', rating:3, mastered:false, tags:[], updatedAt:9101},
                    {id:localOnlyId, word:'本机上传新增词', meaning:'本地版本中的新增词', rating:0, mastered:false, tags:[], updatedAt:9102},
                    {id:localUnchangedId, word:'本机未改词', meaning:'没有待上传标记也必须进入整库', rating:1, mastered:true, tags:[], updatedAt:8000}
                  ];
                  app.saveDeletedRecords({});
                  app.savePendingCloudChanges({
                    [sharedId]:{changedAt:9101, source:'user', fields:['meaning']},
                    [localOnlyId]:{changedAt:9102, source:'user', fields:['word','meaning']}
                  });
                  await app.saveCloudBaselineRevision(3);
                  const uploadStart = toasts.length;
                  const uploadOk = await app.syncWithSupabase(true, {uploadLocal:true, downloadCloud:false});
                  const uploadToasts = toasts.slice(uploadStart);
                  const historyAfterUpload = await app.getCloudSyncUndoHistory();
                  const uploadSnapshot = historyAfterUpload[0];
                  const cloudOnlyTombstone = uploadedRows.find(row => row.word_id === cloudOnlyId);
                  const uploadOnlyPublishedLocalVersion = uploadOk
                    && rowUploadCalls === 1 && metaUploadCalls === 1 && uploadedRevision === 8
                    && uploadedRows.some(row => row.word_id === sharedId && row.payload.meaning === '当前本地版本' && !row.deleted_at)
                    && uploadedRows.some(row => row.word_id === localOnlyId && !row.deleted_at)
                    && uploadedRows.some(row => row.word_id === localUnchangedId && !row.deleted_at)
                    && !!cloudOnlyTombstone && cloudOnlyTombstone.deleted_at > 0
                    && app.words.length === 3 && !app.words.some(word => word.id === cloudOnlyId)
                    && app.words.some(word => word.id === sharedId && word.meaning === '当前本地版本')
                    && Object.keys(app.getPendingCloudChanges()).length === 0
                    && app.getCloudBaselineRevision() === 8
                    && uploadToasts.includes('✅ 上传完成');
                  const uploadSnapshotCapturedBothSides = !!uploadSnapshot
                    && uploadSnapshot.action === '上传本地版本'
                    && uploadSnapshot.local.words.length === 3
                    && uploadSnapshot.local.words.some(word => word.id === localUnchangedId)
                    && uploadSnapshot.cloud.rows.some(row => row.word_id === cloudOnlyId)
                    && historyAfterUpload.length === 2;

                  app.words = [{id:prefix + '_after_wrong_sync', word:'误操作后的词', meaning:'应被恢复', tags:[], updatedAt:9999}];
                  app.saveDeletedRecords({});
                  app.savePendingCloudChanges({});
                  SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, '99');
                  app.pendingCloudSyncUndoSnapshotId = uploadSnapshot.id;
                  const localRestoreOk = await app.restoreCloudSyncSnapshot(false);
                  const localOnlyRestorePreservedCloudAndPending = localRestoreOk
                    && app.words.length === 3
                    && app.words.some(word => word.id === localUnchangedId)
                    && Object.keys(app.getPendingCloudChanges()).length === 2
                    && app.getCloudBaselineRevision() === 3;

                  let rawRestoreRows = [];
                  let restoredRevision = null;
                  const currentExtraId = prefix + '_cloud_added_after_snapshot';
                  app.fetchCloudRows = async () => [
                    {word_id:'__sync_meta__', updated_at:9500, deleted_at:null, payload:{schema:1, revision:8}},
                    ...cloudRows.filter(row => row.word_id !== '__sync_meta__'),
                    {word_id:currentExtraId, updated_at:9501, deleted_at:null, payload:{id:currentExtraId, word:'快照后云端新增', meaning:'恢复时应写墓碑', tags:[]}}
                  ];
                  app.upsertRawCloudRows = async (token, rows) => { rawRestoreRows = rows; return rows.length; };
                  app.upsertCloudMeta = async (token, userId, revision) => { restoredRevision = revision; return true; };
                  app.pendingCloudSyncUndoSnapshotId = uploadSnapshot.id;
                  const cloudRestoreOk = await app.restoreCloudSyncSnapshot(true);
                  const extraTombstone = rawRestoreRows.find(row => row.word_id === currentExtraId);
                  const cloudRestoreReplaysSnapshotWithNewRevision = cloudRestoreOk
                    && restoredRevision === 9
                    && rawRestoreRows.some(row => row.word_id === cloudOnlyId && !row.deleted_at)
                    && !!extraTombstone && extraTombstone.deleted_at > 0
                    && app.getCloudBaselineRevision() === 9
                    && (await app.getCloudSyncUndoHistory()).some(item => item.id === uploadSnapshot.id);

                  const historyBeforeResourceOnly = await app.getCloudSyncUndoHistory();
                  app.syncResourceLibraryWithSupabase = async () => true;
                  const resourceOnlyOk = await app.syncWithSupabase(false, {uploadLocal:false, downloadCloud:false, syncResources:true});
                  const historyAfterResourceOnly = await app.getCloudSyncUndoHistory();
                  const resourceOnlySkippedWordSnapshot = resourceOnlyOk
                    && historyAfterResourceOnly.map(item => item.id).join(',') === historyBeforeResourceOnly.map(item => item.id).join(',');

                  const priorLatestSnapshotId = historyAfterResourceOnly[0] && historyAfterResourceOnly[0].id;
                  await originals.saveCloudSyncUndoSnapshot.call(app, cloudRows, {uploadLocal:true, downloadCloud:false}, '00000000-0000-0000-0000-000000000000');
                  const historyAfterThirdSnapshot = await app.getCloudSyncUndoHistory();
                  const persistedHistoryAfterThirdSnapshot = await DurableStorage.getItem(app.getCloudSyncUndoHistoryKey());
                  const legacyOverflowHistory = historyAfterThirdSnapshot.length === 2 ? [
                    ...historyAfterThirdSnapshot,
                    {...historyAfterThirdSnapshot[1], id:historyAfterThirdSnapshot[1].id + '_legacy_1', createdAt:1},
                    {...historyAfterThirdSnapshot[1], id:historyAfterThirdSnapshot[1].id + '_legacy_2', createdAt:0}
                  ] : [];
                  await DurableStorage.setItem(app.getCloudSyncUndoHistoryKey(), legacyOverflowHistory);
                  const migratedLegacyHistory = await app.getCloudSyncUndoHistory();
                  const persistedMigratedLegacyHistory = await DurableStorage.getItem(app.getCloudSyncUndoHistoryKey());
                  const historyLimitKeptLatestTwo = historyAfterThirdSnapshot.length === 2
                    && Array.isArray(persistedHistoryAfterThirdSnapshot)
                    && persistedHistoryAfterThirdSnapshot.length === 2
                    && historyAfterThirdSnapshot[1].id === priorLatestSnapshotId
                    && !historyAfterThirdSnapshot.some(item => item.id === downloadSnapshot.id)
                    && migratedLegacyHistory.length === 2
                    && Array.isArray(persistedMigratedLegacyHistory)
                    && persistedMigratedLegacyHistory.length === 2
                    && migratedLegacyHistory.map(item => item.id).join(',') === historyAfterThirdSnapshot.map(item => item.id).join(',');

                  let snapshotGateUploadCalls = 0;
                  app.saveCloudSyncUndoSnapshot = async () => false;
                  app.fetchCloudRows = async () => cloudRows;
                  app.upsertCloudRows = async () => { snapshotGateUploadCalls += 1; return []; };
                  const snapshotGateStoppedSync = !(await app.syncWithSupabase(false, {uploadLocal:true, downloadCloud:false}))
                    && snapshotGateUploadCalls === 0;
                  app.saveCloudSyncUndoSnapshot = originals.saveCloudSyncUndoSnapshot;
                  app.syncResourceLibraryWithSupabase = originals.syncResourceLibraryWithSupabase;

                  const callsBeforeEmptySelection = sessionCalls;
                  const emptySelectionRejected = !(await app.syncWithSupabase(true, {uploadLocal:false, downloadCloud:false}))
                    && sessionCalls === callsBeforeEmptySelection
                    && toasts.includes('⚠️ 请至少选择一项云同步操作');
                  done({
                    downloadOnlyReplacedLocal,
                    downloadSnapshotCapturedBothSides,
                    uploadOnlyPublishedLocalVersion,
                    uploadSnapshotCapturedBothSides,
                    localOnlyRestorePreservedCloudAndPending,
                    cloudRestoreReplaysSnapshotWithNewRevision,
                    resourceOnlySkippedWordSnapshot,
                    historyLimitKeptLatestTwo,
                    snapshotGateStoppedSync,
                    emptySelectionRejected
                  });
                })().catch(error => done({error:String(error && error.message || error)})).finally(() => {
                  app.getValidCloudSession = originals.getValidCloudSession;
                  app.fetchCloudRows = originals.fetchCloudRows;
                  app.upsertCloudRows = originals.upsertCloudRows;
                  app.upsertCloudMeta = originals.upsertCloudMeta;
                  app.upsertRawCloudRows = originals.upsertRawCloudRows;
                  app.saveCloudSyncUndoSnapshot = originals.saveCloudSyncUndoSnapshot;
                  app.syncResourceLibraryWithSupabase = originals.syncResourceLibraryWithSupabase;
                  app.showToast = originals.showToast;
                  app.words = originalWords;
                  app.saveDeletedRecords(originalDeleted);
                  app.savePendingCloudChanges(originalPending);
                  if (originalBaseline === null) SafeStorage.removeItem(app.CLOUD_BASE_REVISION_KEY);
                  else SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, originalBaseline);
                  app._cloudSyncing = false;
                  app._cloudSyncPending = false;
                  app._cloudSyncPendingOptions = null;
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                });
            """)
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('downloadOnlyReplacedLocal')),
                f"[{lang_name}] 浏览器云同步-只同步云端时不上传并完整丢弃本处修改",
                f"下载覆盖仍发生上传、保留了本地独有内容或未清空待上传队列：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('downloadSnapshotCapturedBothSides')),
                f"[{lang_name}] 浏览器云同步撤销-下载覆盖前同时保存本地待办与云端整库",
                f"下载前复合快照缺少本地或云端一侧：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('uploadOnlyPublishedLocalVersion')),
                f"[{lang_name}] 浏览器云同步-只上传时以本地完整词库发布云端最新版本",
                f"仅上传没有上传本地全量、未删除云端独有词或没有更新本机云端基线：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('uploadSnapshotCapturedBothSides')),
                f"[{lang_name}] 浏览器云同步撤销-上传覆盖前保存双端状态且历史恰为两份",
                f"上传前快照缺字段、未包含云端独有词或没有保留两份：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('localOnlyRestorePreservedCloudAndPending')),
                f"[{lang_name}] 浏览器云同步撤销-只恢复本机词库、待上传字段、墓碑与原基线",
                f"仅本地恢复没有完整还原同步前状态：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('cloudRestoreReplaysSnapshotWithNewRevision')),
                f"[{lang_name}] 浏览器云同步撤销-恢复双端并为快照外云端词写墓碑和新 revision",
                f"双端恢复没有复原云端独有词、清理快照外词或递增 revision：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('resourceOnlySkippedWordSnapshot')),
                f"[{lang_name}] 浏览器云同步撤销-纯学习资料同步不污染词库历史",
                f"只同步资料仍创建了词库撤销快照：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('historyLimitKeptLatestTwo')),
                f"[{lang_name}] 浏览器云同步撤销-第三次快照及旧版超量历史均只持久化最近两份",
                f"历史没有淘汰最旧快照，或旧版 IndexedDB 历史没有裁剪到两份：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('snapshotGateStoppedSync')),
                f"[{lang_name}] 浏览器云同步撤销-安全快照写入失败时阻止词库上传",
                f"快照落盘失败后仍继续写云端：{directional_sync_result}",
            )
            self.assert_true(
                bool(directional_sync_result and directional_sync_result.get('emptySelectionRejected')),
                f"[{lang_name}] 浏览器云同步-两项均未选择时禁止执行",
                f"空选择仍连接了云端或执行了同步：{directional_sync_result}",
            )

            mobile_storage_fallback_result = driver.execute_async_script("""
                const done = arguments[0];
                const app = window.app;
                const originalWords = app.words;
                const originalDeleted = app.getDeletedRecords();
                const originalPending = app.getPendingCloudChanges();
                const originalBaseline = SafeStorage.getItem(app.CLOUD_BASE_REVISION_KEY);
                const originalLocalSnapshotMeta = SafeStorage.getItem(app.LOCAL_SNAPSHOT_META_KEY);
                const originalSetItem = Storage.prototype.setItem;
                const prefix = app.RESOURCE_LANGUAGE;
                const fallbackId = prefix + '_mobile_indexeddb_fallback';
                const staleId = prefix + '_mobile_stale_local';
                (async () => {
                  let result = null;
                  try {
                    const staleWords = [{id:staleId, word:'手机旧本地测试词', meaning:'模拟未扩容前的旧词库', tags:[], updatedAt:1}];
                    originalSetItem.call(localStorage, app.STORAGE_KEY, JSON.stringify(staleWords));
                    SafeStorage.removeItem(app.LOCAL_SNAPSHOT_META_KEY);
                    app.words = staleWords.concat([{id:fallbackId, word:'手机备用存储测试词', meaning:'验证 IndexedDB 持久化', tags:[], updatedAt:Date.now()}]);
                    app.saveDeletedRecords({});
                    app.savePendingCloudChanges({});
                    Storage.prototype.setItem = function(key, value) {
                      if (String(key) === String(app.STORAGE_KEY)) throw new DOMException('mobile quota simulation', 'QuotaExceededError');
                      return originalSetItem.call(this, key, value);
                    };
                    const persistedWithBlockedLocalStorage = await app.persistSyncedData();
                    const localStorageActuallyFellBack = SafeStorage.hasVolatileValue(app.STORAGE_KEY);
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const indexedDbContainsCloudWords = !!durableSnapshot
                      && Array.isArray(durableSnapshot.words)
                      && durableSnapshot.words.some(word => word.id === fallbackId);

                    const durableBaselineBeforeContamination = Number(durableSnapshot && durableSnapshot.cloudBaselineRevision || 0);
                    const contaminatedLocalBaseline = durableBaselineBeforeContamination + 50;
                    SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, String(contaminatedLocalBaseline));
                    delete SafeStorage.memoryStore[app.STORAGE_KEY];
                    app.words = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]');
                    app._hadDurableLocalWords = true;
                    app._startupLocalSnapshotSummary = app.getDurableSnapshotSummary({
                      words:app.words,
                      pendingCloudChanges:{},
                      deletedRecords:{},
                      cloudBaselineRevision:app.getCloudBaselineRevision(),
                      savedAt:0
                    });
                    const staleLocalWasPresent = app.words.length === 1 && app.words[0].id === staleId;
                    const restoredAfterReload = await app.restoreDurableSnapshot();
                    const reloadRecoveredCloudWords = restoredAfterReload
                      && app.words.some(word => word.id === fallbackId)
                      && app.words.some(word => word.id === staleId);
                    const committedBaseline = contaminatedLocalBaseline + 1;
                    const baselinePersistedBeforeSuccess = await app.saveCloudBaselineRevision(committedBaseline);
                    const committedSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const indexedDbBaselineMatchesWords = !!committedSnapshot
                      && Number(committedSnapshot.cloudBaselineRevision) === committedBaseline
                      && Array.isArray(committedSnapshot.words)
                      && committedSnapshot.words.some(word => word.id === fallbackId);
                    result = {
                      persistedWithBlockedLocalStorage,
                      localStorageActuallyFellBack,
                      indexedDbContainsCloudWords,
                      staleLocalWasPresent,
                      contaminatedLocalBaselineWasNewer:contaminatedLocalBaseline > durableBaselineBeforeContamination,
                      reloadRecoveredCloudWords,
                      baselinePersistedBeforeSuccess,
                      indexedDbBaselineMatchesWords
                    };
                  } finally {
                    Storage.prototype.setItem = originalSetItem;
                    app.words = originalWords;
                    app.saveDeletedRecords(originalDeleted);
                    app.savePendingCloudChanges(originalPending);
                    if (originalBaseline === null) SafeStorage.removeItem(app.CLOUD_BASE_REVISION_KEY);
                    else SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, originalBaseline);
                    if (originalLocalSnapshotMeta === null) SafeStorage.removeItem(app.LOCAL_SNAPSHOT_META_KEY);
                    else SafeStorage.setItem(app.LOCAL_SNAPSHOT_META_KEY, originalLocalSnapshotMeta);
                    app._hadDurableLocalWords = true;
                    await app.persistSyncedData();
                    app.renderWordList();
                    app.updateStats();
                  }
                  done(result);
                })().catch(error => {
                  Storage.prototype.setItem = originalSetItem;
                  done({error:String(error && error.message || error)});
                });
            """)
            self.assert_true(
                bool(mobile_storage_fallback_result
                     and mobile_storage_fallback_result.get('persistedWithBlockedLocalStorage')
                     and mobile_storage_fallback_result.get('localStorageActuallyFellBack')
                     and mobile_storage_fallback_result.get('indexedDbContainsCloudWords')
                     and mobile_storage_fallback_result.get('staleLocalWasPresent')
                     and mobile_storage_fallback_result.get('contaminatedLocalBaselineWasNewer')
                     and mobile_storage_fallback_result.get('reloadRecoveredCloudWords')
                     and mobile_storage_fallback_result.get('baselinePersistedBeforeSuccess')
                     and mobile_storage_fallback_result.get('indexedDbBaselineMatchesWords')),
                f"[{lang_name}] 浏览器手机存储回归-污染基线不阻断完整快照且成功前词库与基线一致落盘",
                f"手机端旧 localStorage、新基线与完整 IndexedDB 快照的一致性恢复失败：{mobile_storage_fallback_result}",
            )

            paginated_fetch_result = driver.execute_async_script("""
                const done = arguments[0];
                const app = window.app;
                const originalFetch = window.fetch;
                const originalWords = app.words;
                const originalDeleted = app.getDeletedRecords();
                const originalPending = app.getPendingCloudChanges();
                const originalBaseline = SafeStorage.getItem(app.CLOUD_BASE_REVISION_KEY);
                const originals = {
                  getValidCloudSession:app.getValidCloudSession,
                  upsertCloudRows:app.upsertCloudRows,
                  upsertCloudMeta:app.upsertCloudMeta
                };
                const prefix = app.RESOURCE_LANGUAGE;
                const cloudRows = [
                  {word_id:'__sync_meta__', updated_at:5000, deleted_at:null, payload:{schema:1, revision:8, updatedBy:'pagination-test'}},
                  ...Array.from({length:1053}, (_, index) => ({
                    word_id:`${prefix}_page_${String(index).padStart(4, '0')}`,
                    updated_at:1000 + index,
                    deleted_at:null,
                    payload:{id:`${prefix}_page_${String(index).padStart(4, '0')}`, word:`分页词条${index}`, meaning:`释义${index}`, rating:index % 6, mastered:index % 2 === 0, tags:[]}
                  })),
                  ...Array.from({length:7}, (_, index) => ({
                    word_id:`${prefix}_deleted_${index}`,
                    updated_at:4000 + index,
                    deleted_at:4000 + index,
                    payload:{id:`${prefix}_deleted_${index}`, word:`已删除${index}`}
                  }))
                ].sort((a, b) => String(a.word_id).localeCompare(String(b.word_id)));
                const requestedOffsets = [];
                window.fetch = async url => {
                  const parsed = new URL(String(url));
                  const offset = Number(parsed.searchParams.get('offset') || 0);
                  const limit = Number(parsed.searchParams.get('limit') || 500);
                  requestedOffsets.push(offset);
                  const page = cloudRows.slice(offset, offset + limit);
                  return {ok:true, status:200, json:async () => page};
                };
                (async () => {
                  const fetched = await app.fetchCloudRows('pagination-test-token');
                  const split = app.splitCloudRows(fetched);
                  const firstFetchOffsets = requestedOffsets.join(',');
                  const activeRows = split.dataRows.filter(row => Number(row.deleted_at || 0) <= 0);
                  app.words = activeRows.slice(0, 992).map(row => ({...row.payload}));
                  const localOnlyId = `${prefix}_local_only_preserve`;
                  app.words.push({id:localOnlyId, word:'삐걱거리다', meaning:'本机新增且必须保留', rating:0, mastered:false, tags:[], createdAt:9998, updatedAt:9998});
                  app.saveDeletedRecords({});
                  app.savePendingCloudChanges({
                    [`${prefix}_page_0000`]:{changedAt:9999, source:'system', fields:[]},
                    [localOnlyId]:{changedAt:9998, source:'user', fields:['word','meaning']}
                  });
                  await app.saveCloudBaselineRevision(8);
                  const missingBeforeRepair = app.countUnexplainedMissingCloudWords(split.dataRows);
                  let rowUploadCalls = 0;
                  let metaUploadCalls = 0;
                  let uploadedRevision = null;
                  let uploadedRows = [];
                  app.getValidCloudSession = async () => ({access_token:'pagination-test-token', user:{id:'00000000-0000-0000-0000-000000000000'}});
                  app.upsertCloudRows = async (token, userId, rows, forceAll) => {
                    rowUploadCalls += 1;
                    uploadedRows = app.buildCloudRows(userId, rows, forceAll);
                    return uploadedRows;
                  };
                  app.upsertCloudMeta = async (token, userId, revision) => {
                    metaUploadCalls += 1;
                    uploadedRevision = revision;
                    return {revision};
                  };
                  requestedOffsets.length = 0;
                  const repaired = await app.syncWithSupabase(false);
                  const deletedCount = Object.keys(app.getDeletedRecords()).length;
                  done({
                    fetchedCount:fetched.length,
                    firstFetchOffsets,
                    repairFetchOffsets:requestedOffsets.join(','),
                    hasMeta:!!split.metaRow,
                    missingBeforeRepair,
                    repaired,
                    rowUploadCalls,
                    metaUploadCalls,
                    uploadedRevision,
                    localOnlySurvived:app.words.some(word => word.id === localOnlyId && word.word === '삐걱거리다'),
                    localOnlyUploaded:uploadedRows.some(row => row.word_id === localOnlyId && row.payload?.word === '삐걱거리다'),
                    deletedCount,
                    finalWordCount:app.words.length,
                    pendingAfterRepair:Object.keys(app.getPendingCloudChanges()).length
                  });
                })().catch(error => done({error:String(error && error.message || error)})).finally(() => {
                  window.fetch = originalFetch;
                  app.getValidCloudSession = originals.getValidCloudSession;
                  app.upsertCloudRows = originals.upsertCloudRows;
                  app.upsertCloudMeta = originals.upsertCloudMeta;
                  app.words = originalWords;
                  app.saveDeletedRecords(originalDeleted);
                  app.savePendingCloudChanges(originalPending);
                  if (originalBaseline === null) SafeStorage.removeItem(app.CLOUD_BASE_REVISION_KEY);
                  else SafeStorage.setItem(app.CLOUD_BASE_REVISION_KEY, originalBaseline);
                  app._cloudSyncing = false;
                  app._cloudSyncPending = false;
                  app.persistSyncedData();
                  app.renderWordList();
                  app.updateStats();
                });
            """)
            self.assert_true(
                bool(paginated_fetch_result and paginated_fetch_result.get('fetchedCount') == 1061 and paginated_fetch_result.get('firstFetchOffsets') == '0,500,1000' and paginated_fetch_result.get('repairFetchOffsets') == '0,500,1000' and paginated_fetch_result.get('hasMeta')),
                f"[{lang_name}] 浏览器云端分页-1061 行分三批完整读取且包含版本元数据",
                f"超过 1000 行后仍发生截断或分页偏移错误：{paginated_fetch_result}",
            )
            self.assert_true(
                bool(paginated_fetch_result and paginated_fetch_result.get('missingBeforeRepair') == 61 and paginated_fetch_result.get('repaired') and paginated_fetch_result.get('rowUploadCalls') == 1 and paginated_fetch_result.get('metaUploadCalls') == 1 and paginated_fetch_result.get('uploadedRevision') == 9 and paginated_fetch_result.get('localOnlySurvived') and paginated_fetch_result.get('localOnlyUploaded') and paginated_fetch_result.get('finalWordCount') == 1054 and paginated_fetch_result.get('deletedCount') == 7 and paginated_fetch_result.get('pendingAfterRepair') == 0),
                f"[{lang_name}] 浏览器残缺快照修复-补齐 61 个云端词且保留上传本机 삐걱거리다",
                f"版本相同但本机缺词时仍覆盖本地新增词，或没有完成无损补全与补传：{paginated_fetch_result}",
            )

            empty_navigation_result = driver.execute_script("""
                const app = window.app;
                const originalSearch = app.searchQuery;
                app.searchQuery = '__codex_empty_result_navigation_test__';
                app.currentPage = 1;
                app.renderWordList();
                const paginationWhenEmpty = document.getElementById('paginationBar');
                const topBtn = document.getElementById('scrollToTopBtn');
                const bottomBtn = document.getElementById('scrollToBottomBtn');
                const emptyState = {
                  noCards: !document.querySelector('#wordList .word-card'),
                  paginationHidden: !paginationWhenEmpty || getComputedStyle(paginationWhenEmpty).display === 'none',
                  topHidden: !!topBtn && getComputedStyle(topBtn).display === 'none',
                  bottomHidden: !!bottomBtn && getComputedStyle(bottomBtn).display === 'none'
                };
                app.searchQuery = originalSearch;
                app.currentPage = 1;
                app.renderWordList();
                const paginationRestored = document.getElementById('paginationBar');
                const restoredState = {
                  hasCards: !!document.querySelector('#wordList .word-card'),
                  paginationVisible: !!paginationRestored && getComputedStyle(paginationRestored).display === 'flex',
                  topVisible: getComputedStyle(topBtn).display === 'flex',
                  bottomVisible: getComputedStyle(bottomBtn).display === 'flex'
                };
                return {emptyState, restoredState};
            """)
            empty_state = empty_navigation_result.get('emptyState', {}) if empty_navigation_result else {}
            restored_state = empty_navigation_result.get('restoredState', {}) if empty_navigation_result else {}
            self.assert_true(
                all(empty_state.get(key) for key in ('noCards', 'paginationHidden', 'topHidden', 'bottomHidden')),
                f"[{lang_name}] 浏览器空结果-分页栏和置顶/置底按钮全部隐藏",
                "筛选结果为 0 时仍有分页栏、置顶按钮或置底按钮可见",
            )
            self.assert_true(
                all(restored_state.get(key) for key in ('hasCards', 'paginationVisible', 'topVisible', 'bottomVisible')),
                f"[{lang_name}] 浏览器结果恢复-分页栏和置顶/置底按钮重新显示",
                "清除空结果条件后导航控件没有随卡片一起恢复",
            )

            fixed_list_layout = driver.execute_script("""
                const list = document.getElementById('wordList');
                const pagination = document.getElementById('paginationBar');
                const bottomNav = document.querySelector('.bottom-nav');
                const tabList = document.getElementById('tab-list');
                if (!list || !pagination || !bottomNav || !tabList) return null;
                list.scrollTop = 0;
                const before = {
                  paginationTop: pagination.getBoundingClientRect().top,
                  navTop: bottomNav.getBoundingClientRect().top
                };
                list.scrollTop = list.scrollHeight;
                const listRect = list.getBoundingClientRect();
                const pageRect = pagination.getBoundingClientRect();
                const navRect = bottomNav.getBoundingClientRect();
                const after = {paginationTop: pageRect.top, navTop: navRect.top};
                return {
                  paginationOutsideList: pagination.parentElement === tabList && pagination.previousElementSibling === list,
                  listActuallyScrollable: list.scrollHeight > list.clientHeight && list.scrollTop > 0,
                  paginationDoesNotScroll: Math.abs(before.paginationTop - after.paginationTop) < 1,
                  bottomNavDoesNotScroll: Math.abs(before.navTop - after.navTop) < 1,
                  scrollbarEndsAtPagination: listRect.bottom <= pageRect.top + 3,
                  paginationAboveTabs: pageRect.bottom <= navRect.top + 3,
                  paginationCompact: pageRect.height <= 38,
                  bottomNavCompact: navRect.height <= 46
                };
            """)
            self.assert_true(
                bool(fixed_list_layout and fixed_list_layout.get('paginationOutsideList')),
                f"[{lang_name}] 浏览器布局-分页栏是 #wordList 外部相邻固定栏",
                "#paginationBar 仍嵌套在可滚动 #wordList 内，滑动时会被带走",
            )
            self.assert_true(
                bool(fixed_list_layout and fixed_list_layout.get('listActuallyScrollable') and fixed_list_layout.get('paginationDoesNotScroll') and fixed_list_layout.get('bottomNavDoesNotScroll')),
                f"[{lang_name}] 浏览器滚动-仅单词列表滚动，分页栏和底部 Tab 均保持固定",
                "滚动 #wordList 时分页栏或底部 Tab 发生位移，或列表未形成独立滚动区",
            )
            self.assert_true(
                bool(fixed_list_layout and fixed_list_layout.get('scrollbarEndsAtPagination') and fixed_list_layout.get('paginationAboveTabs')),
                f"[{lang_name}] 浏览器边界-滚动条止于分页栏上沿且分页栏不遮挡底部 Tab",
                "#wordList 滚动区域、分页栏和底部 Tab 的垂直边界重叠或错位",
            )
            self.assert_true(
                bool(fixed_list_layout and fixed_list_layout.get('paginationCompact') and fixed_list_layout.get('bottomNavCompact')),
                f"[{lang_name}] 浏览器尺寸-分页栏不高于 38px、底部 Tab 不高于 46px",
                "分页栏或底部 Tab 仍然过高，挤占单词列表空间",
            )

            review_order_runtime = driver.execute_script("""
                const app = window.app;
                const select = document.getElementById('reviewRatingSortSelect');
                if (!app || !select) return null;
                const originalState = {
                  words: app.words,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex,
                  reviewRatingSort: app.reviewRatingSort
                };
                const makeWord = (id, createdAt, rating) => ({
                  id, word: id, reading: '', meaning: id, partOfSpeech: '名词',
                  examples: [], tags: [], mastered: false, createdAt, rating
                });
                app.words = [
                  makeWord('middle-four', 300, 4),
                  makeWord('oldest-five', 100, 5),
                  makeWord('newest-one', 400, 1),
                  makeWord('older-two', 200, 2)
                ];
                const idsFor = value => {
                  app.onReviewRatingSortChange(value);
                  return app.reviewList.map(word => word.id).join(',');
                };
                const result = {
                  exactlyFourOptions: select.options.length === 4,
                  exactLabels: Array.from(select.options).map(option => option.textContent.trim()).join('|')
                    === '从近到远|从远到近|五星到一星|一星到五星',
                  noSimilarityOption: !Array.from(select.options).some(option => option.textContent.includes('相近表达')),
                  nearToFar: idsFor('createdDesc') === 'newest-one,middle-four,older-two,oldest-five',
                  farToNear: idsFor('createdAsc') === 'oldest-five,older-two,middle-four,newest-one',
                  fiveToOne: idsFor('desc') === 'oldest-five,middle-four,older-two,newest-one',
                  oneToFive: idsFor('asc') === 'newest-one,older-two,middle-four,oldest-five',
                  invalidFallsBackToNear: idsFor('unexpected') === 'newest-one,middle-four,older-two,oldest-five'
                    && app.reviewRatingSort === 'createdDesc'
                };
                app.words = originalState.words;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.reviewRatingSort = originalState.reviewRatingSort;
                select.value = originalState.reviewRatingSort;
                app.renderCurrentCard();
                return result;
            """)
            self.assert_true(
                bool(review_order_runtime and all(review_order_runtime.values())),
                f"[{lang_name}] 浏览器复习出卡顺序-严格四项且四种排序真实生效",
                f"复习出卡选项或排序运行结果异常: {review_order_runtime}",
            )

            review_training_runtime = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  if (!app) { done(null); return; }
                  const original = {
                    words:app.words, reviewList:app.reviewList, currentReviewIndex:app.currentReviewIndex,
                    reviewSessionKind:app.reviewSessionKind, reviewQuestionMode:app.reviewQuestionMode,
                    retryCounts:app.reviewRetryCounts, retryTotal:app.reviewRetryTotal,
                    storage:localStorage.getItem(app.STORAGE_KEY),
                    pending:localStorage.getItem(app.PENDING_CLOUD_KEY)
                  };
                  const now = Date.now();
                  const makeWord = (id, options = {}) => ({
                    id, word:options.word || id, reading:'', meaning:options.meaning || `释义-${id}`,
                    partOfSpeech:options.partOfSpeech || '名词', tags:options.tags || [],
                    mastered:options.mastered === true, rating:options.rating || 0,
                    createdAt:options.createdAt || now, examples:options.examples || [],
                    ...(options.srs ? {srs:options.srs} : {})
                  });
                  try {
                    const dueOld = makeWord('due-old', {srs:{nextReviewAt:now-2000,lastReviewedAt:now-10000}});
                    const dueNew = makeWord('due-new', {srs:{nextReviewAt:now-1000,lastReviewedAt:now-9000}});
                    const future = makeWord('future', {srs:{nextReviewAt:now+86400000,lastReviewedAt:now-5000}});
                    const newWords = Array.from({length:12}, (_, index) => makeWord(`new-${index}`, {createdAt:now-index}));
                    const masteredNew = makeWord('mastered-new', {mastered:true});
                    app.words = [dueNew, future, ...newWords, masteredNew, dueOld];
                    const today = app.getTodayReviewWords(now);

                    const customA = makeWord('custom-a', {tags:['重点'], partOfSpeech:'动词', rating:3});
                    const customB = makeWord('custom-b', {tags:['重点'], partOfSpeech:'名词', rating:3});
                    const customC = makeWord('custom-c', {tags:['其他'], partOfSpeech:'动词', rating:3});
                    app.words = [customA, customB, customC];
                    document.getElementById('reviewScopeSelect').value = 'all';
                    app.refreshReviewSetupOptions();
                    document.getElementById('reviewTagSelect').value = '重点';
                    document.getElementById('reviewPartOfSpeechSelect').value = '动词';
                    document.getElementById('reviewRatingSelect').value = '3';
                    document.getElementById('reviewCountSelect').value = '10';
                    const custom = app.getCustomReviewWords();

                    const cloze = makeWord('cloze', {word:'目标词', examples:[{example:'这里有目标词可以填写。',trans:'这里有目标词。'}]});
                    const fallback = makeWord('fallback', {word:'原形', examples:[{example:'这里只出现了活用形。',trans:'测试。'}]});
                    app.reviewQuestionMode = 'example-cloze';
                    app.reviewList = [cloze];
                    app.currentReviewIndex = 0;
                    app.renderCurrentCard();
                    const clozeMode = app.reviewCurrentQuestionMode;
                    const clozePrompt = document.getElementById('cardFrontWord')?.textContent || '';
                    const fallbackMode = app.resolveReviewQuestionMode(fallback);

                    const retryWords = Array.from({length:5}, (_, index) => makeWord(`retry-${index}`));
                    app.reviewList = [...retryWords];
                    app.currentReviewIndex = 0;
                    app.reviewRetryCounts = new Map();
                    app.reviewRetryTotal = 0;
                    const retryOne = app.scheduleReviewRetry(retryWords[0]);
                    const retryTwo = app.scheduleReviewRetry(retryWords[0]);
                    const retryThree = app.scheduleReviewRetry(retryWords[0]);
                    const retryAtExpectedPosition = app.reviewList[4]?.id === retryWords[0].id;
                    const retryPositionAndLimit = retryOne && retryTwo && !retryThree
                      && retryAtExpectedPosition && app.reviewRetryTotal === 2;

                    const againStatus = makeWord('grade-again', {mastered:true});
                    const hardStatus = makeWord('grade-hard', {mastered:true});
                    const goodLearningStatus = makeWord('grade-good-learning');
                    const goodMasteredStatus = makeWord('grade-good-mastered', {mastered:true});
                    const easyStatus = makeWord('grade-easy');
                    app.updateWordSrs(againStatus, 'again', now);
                    app.updateWordSrs(hardStatus, 'hard', now);
                    app.updateWordSrs(goodLearningStatus, 'good', now);
                    app.updateWordSrs(goodMasteredStatus, 'good', now);
                    app.updateWordSrs(easyStatus, 'easy', now);
                    const gradeStateMapping = !againStatus.mastered && !hardStatus.mastered
                      && !goodLearningStatus.mastered && goodMasteredStatus.mastered
                      && easyStatus.mastered && easyStatus.srs.correctStreak === 1
                      && easyStatus.fieldUpdatedAt.mastered === now;

                    const persistedWord = makeWord('persist-srs');
                    app.words = [persistedWord];
                    app.reviewList = [persistedWord];
                    app.currentReviewIndex = 0;
                    app.reviewRetryCounts = new Map();
                    app.reviewRetryTotal = 0;
                    if (app.refreshWordFingerprints) app.refreshWordFingerprints();
                    const persisted = await app.persistReviewGrade('again', true);
                    const stored = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]')[0];
                    const pending = app.getPendingCloudChanges();
                    const pendingMeta = app.getPendingCloudMeta(pending['persist-srs']);

                    done({
                      todayDueFirst:today.slice(0,2).map(word => word.id).join(',') === 'due-old,due-new',
                      todayIncludesAllDueAndTenNew:today.length === 12 && today.filter(word => word.id.startsWith('new-')).length === 10,
                      todayExcludesFutureAndMastered:!today.some(word => word.id === 'future' || word.id === 'mastered-new'),
                      customCombinedFilter:custom.length === 1 && custom[0].id === 'custom-a',
                      clozeExactOnly:clozeMode === 'example-cloze' && clozePrompt.includes('＿＿＿') && !clozePrompt.includes('目标词'),
                      clozeFallback:fallbackMode === 'meaning-input',
                      retryPositionAndLimit,
                      gradeStateMapping,
                      srsPersisted:persisted && stored?.srs?.lastResult === 'again' && stored.srs.nextReviewAt > now,
                      srsCloudPending:pendingMeta.changedAt > 0 && pendingMeta.fields.includes('srs'),
                      normalizedAnswer:app.normalizeReviewAnswer('  ＡＢＣ  ') === 'abc'
                    });
                  } catch (error) {
                    done({error:String(error && error.message || error)});
                  } finally {
                    app.words = original.words;
                    app.reviewList = original.reviewList;
                    app.currentReviewIndex = original.currentReviewIndex;
                    app.reviewSessionKind = original.reviewSessionKind;
                    app.reviewQuestionMode = original.reviewQuestionMode;
                    app.reviewRetryCounts = original.retryCounts;
                    app.reviewRetryTotal = original.retryTotal;
                    if (original.storage === null) localStorage.removeItem(app.STORAGE_KEY);
                    else localStorage.setItem(app.STORAGE_KEY, original.storage);
                    if (original.pending === null) localStorage.removeItem(app.PENDING_CLOUD_KEY);
                    else localStorage.setItem(app.PENDING_CLOUD_KEY, original.pending);
                    if (app.refreshWordFingerprints) app.refreshWordFingerprints();
                    app.renderCurrentCard();
                  }
                })();
            """)
            self.assert_true(
                bool(review_training_runtime and not review_training_runtime.get('error') and all(review_training_runtime.values())),
                f"[{lang_name}] 浏览器复习训练-今日队列、组合筛选、填空回退、四级状态映射、错词回炉与 SRS 持久化",
                f"新复习训练运行结果异常: {review_training_runtime}",
            )

            browser_logs = driver.get_log('browser')
            fatal_markers = ('Uncaught', 'SyntaxError', 'ReferenceError', 'TypeError', 'VocabApp init error')
            fatal_logs = [
                entry.get('message', '') for entry in browser_logs
                if any(marker in entry.get('message', '') for marker in fatal_markers)
            ]
            self.assert_true(
                not fatal_logs,
                f"[{lang_name}] 浏览器运行期-JavaScript 无致命初始化/语法错误",
                fatal_logs[0][:500] if fatal_logs else "发现 JavaScript 致命错误",
            )

            before_theme = driver.find_element(By.TAG_NAME, 'body').get_attribute('class')
            driver.find_element(By.ID, 'themeToggleBtn').click()
            time.sleep(0.2)
            after_theme = driver.find_element(By.TAG_NAME, 'body').get_attribute('class')
            self.assert_true(
                before_theme != after_theme,
                f"[{lang_name}] 浏览器真实点击-主题切换按钮立即生效",
                "点击 #themeToggleBtn 后 body 主题 class 未变化",
            )

            driver.find_element(By.ID, 'quickAddBtn').click()
            time.sleep(0.2)
            word_modal_active = 'active' in driver.find_element(By.ID, 'wordModal').get_attribute('class').split()
            self.assert_true(
                word_modal_active,
                f"[{lang_name}] 浏览器真实点击-加词按钮打开编辑弹窗",
                "点击 #quickAddBtn 后 #wordModal 未进入 active 状态",
            )
            word_modal_scroll_reset = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                const app = window.app;
                const modal = document.getElementById('wordModal');
                const sheet = modal?.querySelector('.modal-sheet');
                const targetWord = app?.words?.find(word => word && word.id);
                if (!app || !modal || !sheet || !targetWord) { done(null); return; }
                const afterDoubleFrame = callback => requestAnimationFrame(() => requestAnimationFrame(callback));
                sheet.scrollTop = sheet.scrollHeight;
                const newModalReachedBottom = sheet.scrollTop > 0;
                app.closeWordModal();
                app.openWordModal(targetWord);
                afterDoubleFrame(() => {
                  const editModalAtTop = sheet.scrollTop === 0;
                  sheet.scrollTop = sheet.scrollHeight;
                  const editModalReachedBottom = sheet.scrollTop > 0;
                  app.closeWordModal();
                  app.openWordModal();
                  afterDoubleFrame(() => done({
                    newModalReachedBottom,
                    editModalAtTop,
                    editModalReachedBottom,
                    reopenedNewModalAtTop: sheet.scrollTop === 0,
                    leftEdgeReset: sheet.scrollLeft === 0,
                    stillOpen: modal.classList.contains('active')
                  }));
                });
            """)
            self.assert_true(
                bool(word_modal_scroll_reset and all(word_modal_scroll_reset.values())),
                f"[{lang_name}] 浏览器新增/编辑弹窗-滚到底部后重复打开均自动回到顶部",
                f"新增或编辑弹窗复用旧滚动位置: {word_modal_scroll_reset}",
            )
            new_word_part_of_speech_scroll_reset = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                const app = window.app;
                const optionsList = document.getElementById('partOfSpeechOptions');
                const input = document.getElementById('inputPartOfSpeech');
                const wordIdInput = document.getElementById('wordId');
                if (!app || !optionsList || !input || !wordIdInput) { done(null); return; }
                const originalWords = app.words;
                const finish = result => {
                  app.words = originalWords;
                  app.closePartOfSpeechOptions();
                  app.renderPartOfSpeechOptions();
                  done(result);
                };
                app.words = Array.from({length:18}, (_, index) => ({
                  id: `pos_scroll_probe_${index}`,
                  word: `probe_${index}`,
                  meaning: '测试',
                  partOfSpeech: `测试词性${String(index + 1).padStart(2, '0')}`,
                  tags: [],
                  mastered: false,
                  rating: 0,
                  examples: []
                }));
                app.openWordModal();
                app.openPartOfSpeechOptions(true);
                requestAnimationFrame(() => requestAnimationFrame(() => {
                  optionsList.scrollTop = optionsList.scrollHeight;
                  const listCanScroll = optionsList.scrollHeight > optionsList.clientHeight
                    && optionsList.scrollTop > 0;
                  app.closePartOfSpeechOptions();
                  input.click();
                  const resetImmediately = optionsList.scrollTop === 0 && optionsList.scrollLeft === 0;
                  requestAnimationFrame(() => requestAnimationFrame(() => finish({
                    newMode: wordIdInput.value === '',
                    listCanScroll,
                    reopened: optionsList.hidden === false,
                    resetImmediately,
                    remainsAtTopAfterLayout: optionsList.scrollTop === 0 && optionsList.scrollLeft === 0
                  })));
                }));
            """)
            self.assert_true(
                bool(new_word_part_of_speech_scroll_reset and all(new_word_part_of_speech_scroll_reset.values())),
                f"[{lang_name}] 浏览器新增弹窗-词性下拉滚到底后再次展开自动回到顶部",
                f"新增词性候选列表仍复用旧滚动位置: {new_word_part_of_speech_scroll_reset}",
            )
            blank_example_pair_editor = driver.execute_script("""
                const rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                return {
                  startsEmpty: rows.length === 0,
                  columnHeadersVisible: document.querySelector('#examplePairsEditor .example-pair-columns')?.offsetParent !== null,
                  addButtonVisible: document.getElementById('addExamplePairBtn')?.offsetParent !== null,
                };
            """)
            self.assert_true(
                bool(blank_example_pair_editor and all(blank_example_pair_editor.values())),
                f"[{lang_name}] 浏览器新增弹窗-例句区默认零行且可按需自由添加",
                f"新增弹窗例句双栏结构异常: {blank_example_pair_editor}",
            )
            required_field_visuals = driver.execute_script("""
                const expectedRequiredIds = new Set(arguments[0] || []);
                const isWork = Boolean(arguments[1]);
                const secondaryInputId = String(arguments[2] || '');
                const app = window.app;
                const form = document.getElementById('wordForm');
                const editorIds = ['inputWord', 'inputReading', 'inputPronunciationNote', 'inputMeaning', 'inputUserNote', 'inputPartOfSpeech'];
                if (secondaryInputId) editorIds.push(secondaryInputId);
                const editorInputs = editorIds.map(id => document.getElementById(id));
                const reading = document.getElementById('inputReading');
                const pronunciationNote = document.getElementById('inputPronunciationNote');
                if (!app || !form || editorInputs.some(input => !input)) return null;
                const requiredStylesVisible = editorInputs.every(input => {
                  const group = input.closest('.form-group');
                  const badge = group?.querySelector('.required-badge');
                  const shouldBeRequired = expectedRequiredIds.has(input.id);
                  return shouldBeRequired
                    ? group?.classList.contains('required-field')
                      && input.required
                      && badge?.textContent.trim() === '必填'
                      && getComputedStyle(input).borderTopStyle === 'dashed'
                    : !input.required
                      && !group?.classList.contains('required-field')
                      && !badge
                      && getComputedStyle(input).borderTopStyle !== 'dashed';
                });
                const markerCountsMatch = document.querySelectorAll('#wordForm .form-group.required-field').length === expectedRequiredIds.size
                  && document.querySelectorAll('#wordForm .required-badge').length === expectedRequiredIds.size
                  && document.querySelectorAll('#wordForm [required]').length === expectedRequiredIds.size;
                const formerRequiredLabelsMatch = ['inputWord', 'inputMeaning', 'inputPartOfSpeech'].every(id => {
                  const input = document.getElementById(id);
                  const label = input?.closest('.form-group')?.querySelector(`label[for="${id}"]`);
                  const shouldBeRequired = expectedRequiredIds.has(id);
                  return Boolean(label)
                    && (label.textContent.includes('*') === shouldBeRequired)
                    && (Boolean(label.querySelector('.required-badge')) === shouldBeRequired);
                });
                const nativeValidationPolicy = form.noValidate === isWork;
                const pronunciationNoteSingleLineAndEqualHeight = pronunciationNote.tagName === 'INPUT'
                  && pronunciationNote.type === 'text'
                  && Math.abs(pronunciationNote.getBoundingClientRect().height - reading.getBoundingClientRect().height) <= 1;
                const focusTarget = document.getElementById('inputWord');
                focusTarget.focus();
                const focusUsesSolidAccent = isWork || getComputedStyle(focusTarget).borderTopStyle === 'solid';
                const row = app.addExamplePairRow(null, false);
                const exampleInputs = Array.from(row?.querySelectorAll('.example-pair-input') || []);
                const manualExampleRequiredPolicy = exampleInputs.length === 2
                  && exampleInputs.every(input => input.required === !isWork);
                row?.remove();
                app.renumberExamplePairRows();
                reading.focus();
                return {
                  requiredStylesVisible,
                  markerCountsMatch,
                  formerRequiredLabelsMatch,
                  nativeValidationPolicy,
                  pronunciationNoteSingleLineAndEqualHeight,
                  focusUsesSolidAccent,
                  manualExampleRequiredPolicy,
                };
            """, self.get_required_word_field_ids(filepath), lang_code == 'work', secondary_input_id or '')
            self.assert_true(
                bool(required_field_visuals and all(required_field_visuals.values())),
                f"[{lang_name}] 浏览器新增编辑弹窗-profile 必填策略、例句策略与发音备注样式一致",
                f"发音备注高度、profile required/novalidate、必填胶囊/边框或动态例句 required 策略异常: {required_field_visuals}",
            )
            if lang_code == 'work':
                work_editor_contract = self.get_contract_language_profile(filepath).get('wordEditor') or {}
                work_optional_entry_lifecycle = driver.execute_async_script("""
                    const blankDisplayText = String(arguments[0] || '');
                    const done = arguments[arguments.length - 1];
                    (async () => {
                      const app = window.app;
                      const form = document.getElementById('wordForm');
                      if (!app || !form) {
                        done(null);
                        return;
                      }
                      if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                      const originalWords = JSON.parse(JSON.stringify(app.words || []));
                      const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                      const originalStorage = SafeStorage.getPersistentItem(app.STORAGE_KEY);
                      const originalState = {
                        currentFilter: app.currentFilter,
                        subFilter: app.subFilter,
                        searchQuery: app.searchQuery,
                        currentPage: app.currentPage,
                        ratingSort: app.ratingSort,
                        selectedTags: Array.from(app.selectedTags || []),
                        selectedPartOfSpeech: Array.from(app.selectedPartOfSpeech || []),
                        reviewList: Array.isArray(app.reviewList) ? [...app.reviewList] : [],
                        currentReviewIndex: app.currentReviewIndex,
                        reviewQuestionMode: app.reviewQuestionMode,
                        reviewCurrentQuestionMode: app.reviewCurrentQuestionMode,
                        reviewAnswerChecked: app.reviewAnswerChecked,
                      };
                      const originalIds = new Set(originalWords.map(word => String(word.id)));
                      const clearDraft = () => {
                        ['inputWord', 'inputReading', 'inputPronunciationNote', 'inputMeaning', 'inputEnMeaning', 'inputUserNote', 'inputPartOfSpeech']
                          .forEach(id => {
                            const input = document.getElementById(id);
                            if (input) input.value = '';
                          });
                        document.querySelectorAll('#examplePairsEditor .example-pair-row').forEach(row => row.remove());
                        app.renumberExamplePairRows();
                        app.editingModalTags = [];
                        app.editingModalRating = 0;
                        app.editingModalMastered = false;
                        app.editingModalSimilarWordIds = [];
                        app.renderModalTags();
                        app.renderModalDraftRating();
                        app.renderModalDraftMastered();
                        app.renderModalSelectedSimilarWords();
                      };
                      const allContentFieldsBlank = word => Boolean(word)
                        && ['word', 'reading', 'pronunciationNote', 'meaning', 'enMeaning', 'partOfSpeech', 'userNote', 'example', 'exampleTrans']
                          .every(field => word[field] === '')
                        && Array.isArray(word.examples) && word.examples.length === 0
                        && Array.isArray(word.tags) && word.tags.length === 0
                        && Array.isArray(word.manualSimilarWordIds) && word.manualSimilarWordIds.length === 0
                        && Array.isArray(word.autoSimilarWordIds) && word.autoSimilarWordIds.length === 0
                        && word.mastered === false
                        && Number(word.rating || 0) === 0;
                      let result = null;
                      try {
                        app.currentFilter = 'all';
                        app.subFilter = 'all';
                        app.searchQuery = '';
                        app.currentPage = 1;
                        app.ratingSort = 'createdDesc';
                        app.selectedTags = new Set();
                        app.selectedPartOfSpeech = new Set();

                        app.openWordModal();
                        clearDraft();
                        const firstBlankSaved = await app.commitWordModalDraftAndSave();
                        if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                        let firstBlank = app.words.find(word => !originalIds.has(String(word.id)));
                        const firstBlankShape = firstBlankSaved === true
                          && Boolean(firstBlank?.id)
                          && allContentFieldsBlank(firstBlank);
                        const firstBlankId = String(firstBlank?.id || '');

                        app.openWordModal(firstBlank);
                        const pronunciationNoteInput = document.getElementById('inputPronunciationNote');
                        if (pronunciationNoteInput) {
                          pronunciationNoteInput.value = '仅用于空词性回归的发音备注';
                          pronunciationNoteInput.dispatchEvent(new Event('input', {bubbles:true}));
                        }
                        app.editingModalTags = [...new Set([...(app.editingModalTags || []), '手工Tag', '发音'])];
                        app.renderModalTags();
                        const sourceOnlyRow = app.addExamplePairRow(null, false);
                        const translationOnlyRow = app.addExamplePairRow(null, false);
                        const sourceOnlyInput = sourceOnlyRow?.querySelector('.example-source-input');
                        const sourceOnlyTranslation = sourceOnlyRow?.querySelector('.example-translation-input');
                        const translationOnlySource = translationOnlyRow?.querySelector('.example-source-input');
                        const translationOnlyInput = translationOnlyRow?.querySelector('.example-translation-input');
                        if (sourceOnlyInput) sourceOnlyInput.value = '仅保留韩语原句';
                        if (sourceOnlyTranslation) sourceOnlyTranslation.value = '';
                        if (translationOnlySource) translationOnlySource.value = '';
                        if (translationOnlyInput) translationOnlyInput.value = '仅保留中文译文';
                        const sparseEditSaved = await app.commitWordModalDraftAndSave();
                        if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                        const sparseSavedWord = app.words.find(word => String(word.id) === firstBlankId);
                        const sparsePairsBeforeReload = app.getParsedExamples(sparseSavedWord);
                        const emptyPartOfSpeechNotPromoted = sparseSavedWord?.partOfSpeech === ''
                          && sparseSavedWord?.tags?.includes('手工Tag')
                          && sparseSavedWord?.tags?.includes('发音');
                        const singleSidedExamplesSaved = sparseEditSaved === true
                          && sparsePairsBeforeReload.length === 2
                          && sparsePairsBeforeReload[0]?.example === '仅保留韩语原句'
                          && sparsePairsBeforeReload[0]?.trans === ''
                          && sparsePairsBeforeReload[1]?.example === ''
                          && sparsePairsBeforeReload[1]?.trans === '仅保留中文译文'
                          && sparseSavedWord?.example === '仅保留韩语原句\\n'
                          && sparseSavedWord?.exampleTrans === '\\n仅保留中文译文';

                        app.words = [];
                        app.loadData();
                        firstBlank = app.words.find(word => String(word.id) === firstBlankId);
                        const sparsePairsAfterReload = app.getParsedExamples(firstBlank);
                        const singleSidedExamplesReloaded = sparsePairsAfterReload.length === 2
                          && sparsePairsAfterReload[0]?.example === '仅保留韩语原句'
                          && sparsePairsAfterReload[0]?.trans === ''
                          && sparsePairsAfterReload[1]?.example === ''
                          && sparsePairsAfterReload[1]?.trans === '仅保留中文译文'
                          && firstBlank?.example === '仅保留韩语原句\\n'
                          && firstBlank?.exampleTrans === '\\n仅保留中文译文';

                        const countBeforeClearEdit = app.words.length;
                        app.openWordModal(firstBlank);
                        clearDraft();
                        const clearEditSaved = await app.commitWordModalDraftAndSave();
                        if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                        firstBlank = app.words.find(word => String(word.id) === firstBlankId);
                        const clearEditKeptIdentity = clearEditSaved === true
                          && app.words.length === countBeforeClearEdit
                          && allContentFieldsBlank(firstBlank);
                        const clearPendingFields = new Set(app.getPendingCloudChanges()?.[firstBlankId]?.fields || []);
                        const emptyUpdatesTracked = ['word', 'reading', 'pronunciationNote', 'meaning', 'enMeaning', 'partOfSpeech', 'userNote', 'examples', 'tags']
                          .every(field => clearPendingFields.has(field));

                        app.openWordModal();
                        clearDraft();
                        const secondBlankSaved = await app.commitWordModalDraftAndSave();
                        if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                        const newBlankWords = app.words.filter(word => !originalIds.has(String(word.id)) && allContentFieldsBlank(word));
                        const newBlankIds = newBlankWords.map(word => String(word.id));
                        const multipleBlankEntriesPreserved = secondBlankSaved === true
                          && newBlankIds.length === 2
                          && new Set(newBlankIds).size === 2
                          && newBlankIds.includes(firstBlankId);

                        const storedWords = JSON.parse(SafeStorage.getPersistentItem(app.STORAGE_KEY) || '[]');
                        const storedBlankIds = storedWords
                          .filter(word => newBlankIds.includes(String(word.id)) && allContentFieldsBlank(word))
                          .map(word => String(word.id));
                        const localStoragePersisted = storedBlankIds.length === 2;
                        const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                        const durableBlankIds = (durableSnapshot?.words || [])
                          .filter(word => newBlankIds.includes(String(word.id)) && allContentFieldsBlank(word))
                          .map(word => String(word.id));
                        const indexedDbPersisted = durableBlankIds.length === 2;

                        app.currentFilter = 'all';
                        app.subFilter = 'all';
                        app.searchQuery = '';
                        app.currentPage = 1;
                        app.ratingSort = 'createdDesc';
                        app.selectedTags = new Set();
                        app.selectedPartOfSpeech = new Set();
                        app.renderWordList();
                        const blankCard = Array.from(document.querySelectorAll('#wordList .word-card'))
                          .find(card => String(card.dataset.id) === firstBlankId);
                        const blankCardRendered = blankCard?.querySelector('.word-text')?.textContent.trim() === blankDisplayText
                          && !blankCard.textContent.includes('undefined');
                        app.showDetailModal(firstBlankId);
                        const blankDetailRendered = document.getElementById('detailModal')?.classList.contains('active') === true
                          && document.getElementById('detailWord')?.textContent.trim() === blankDisplayText
                          && !document.getElementById('detailModal')?.textContent.includes('undefined');
                        app.searchQuery = blankDisplayText.toLowerCase();
                        const uiFallbackExcludedFromSearch = !app.getSearchFilteredWords().some(word => String(word.id) === firstBlankId);
                        app.searchQuery = '';

                        app.reviewList = [firstBlank];
                        app.currentReviewIndex = 0;
                        app.reviewQuestionMode = 'meaning-input';
                        let reviewRenderError = '';
                        try {
                          app.renderCurrentCard();
                        } catch (error) {
                          reviewRenderError = String(error?.message || error);
                        }
                        const blankReviewRendered = !reviewRenderError
                          && app.reviewCurrentQuestionMode === 'recognition'
                          && document.getElementById('cardFrontWord')?.textContent.trim() === blankDisplayText;
                        const uiFallbackNeverPersisted = app.words.find(word => String(word.id) === firstBlankId)?.word === ''
                          && storedWords.find(word => String(word.id) === firstBlankId)?.word === ''
                          && !storedWords.some(word => word.word === blankDisplayText);

                        result = {
                          firstBlankShape,
                          emptyPartOfSpeechNotPromoted,
                          singleSidedExamplesSaved,
                          singleSidedExamplesReloaded,
                          clearEditKeptIdentity,
                          emptyUpdatesTracked,
                          multipleBlankEntriesPreserved,
                          localStoragePersisted,
                          indexedDbPersisted,
                          blankCardRendered,
                          blankDetailRendered,
                          uiFallbackExcludedFromSearch,
                          blankReviewRendered,
                          uiFallbackNeverPersisted,
                        };
                      } finally {
                        if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                        app.words = originalWords;
                        app.savePendingCloudChanges(originalPending);
                        if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                        else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                        app.currentFilter = originalState.currentFilter;
                        app.subFilter = originalState.subFilter;
                        app.searchQuery = originalState.searchQuery;
                        app.currentPage = originalState.currentPage;
                        app.ratingSort = originalState.ratingSort;
                        app.selectedTags = new Set(originalState.selectedTags);
                        app.selectedPartOfSpeech = new Set(originalState.selectedPartOfSpeech);
                        app.reviewList = originalState.reviewList;
                        app.currentReviewIndex = originalState.currentReviewIndex;
                        app.reviewQuestionMode = originalState.reviewQuestionMode;
                        app.reviewCurrentQuestionMode = originalState.reviewCurrentQuestionMode;
                        app.reviewAnswerChecked = originalState.reviewAnswerChecked;
                        app.refreshWordFingerprints();
                        await app.persistDurableSnapshot();
                        app.closeWordModal();
                        app.closeDetailModal();
                        app.renderWordList();
                        app.updateStats();
                        app.openWordModal();
                      }
                      done(result);
                    })().catch(error => done({error:String(error?.message || error), stack:String(error?.stack || '')}));
                """, work_editor_contract.get('blankDisplayText'))
                self.assert_true(
                    bool(
                        work_optional_entry_lifecycle
                        and not work_optional_entry_lifecycle.get('error')
                        and all(work_optional_entry_lifecycle.values())
                    ),
                    "[工作术语] 浏览器全字段可空-双空白稳定身份、清空编辑、单侧例句、耐久存储与三视图完整",
                    f"WORK 全字段可空生命周期异常: {work_optional_entry_lifecycle}",
                )
            else:
                required_blank_rejection = driver.execute_async_script("""
                    const done = arguments[arguments.length - 1];
                    (async () => {
                      const app = window.app;
                      const modal = document.getElementById('wordModal');
                      if (!app || !modal) {
                        done(null);
                        return;
                      }
                      if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                      const originalWords = JSON.parse(JSON.stringify(app.words || []));
                      const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                      const originalStorage = SafeStorage.getPersistentItem(app.STORAGE_KEY);
                      let result = null;
                      try {
                        app.openWordModal();
                        ['inputWord', 'inputReading', 'inputPronunciationNote', 'inputMeaning', 'inputKrMeaning', 'inputUserNote', 'inputPartOfSpeech']
                          .forEach(id => {
                            const input = document.getElementById(id);
                            if (input) input.value = '';
                          });
                        document.querySelectorAll('#examplePairsEditor .example-pair-row').forEach(row => row.remove());
                        app.renumberExamplePairRows();
                        app.editingModalTags = [];
                        app.editingModalRating = 0;
                        app.editingModalMastered = false;
                        app.editingModalSimilarWordIds = [];
                        const beforeCount = app.words.length;
                        const beforeStorage = SafeStorage.getPersistentItem(app.STORAGE_KEY);
                        const saved = await app.commitWordModalDraftAndSave();
                        result = {
                          rejected: saved === false,
                          countUnchanged: app.words.length === beforeCount,
                          storageUnchanged: SafeStorage.getPersistentItem(app.STORAGE_KEY) === beforeStorage,
                          modalKeptOpen: modal.classList.contains('active'),
                          requiredToastShown: document.getElementById('toast')?.textContent.includes('请填写') === true,
                        };
                      } finally {
                        app.words = originalWords;
                        app.savePendingCloudChanges(originalPending);
                        if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                        else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                        app.refreshWordFingerprints();
                        await app.persistDurableSnapshot();
                        app.closeWordModal();
                        app.renderWordList();
                        app.updateStats();
                        app.openWordModal();
                      }
                      done(result);
                    })().catch(error => done({error:String(error?.message || error)}));
                """)
                self.assert_true(
                    bool(
                        required_blank_rejection
                        and not required_blank_rejection.get('error')
                        and all(required_blank_rejection.values())
                    ),
                    f"[{lang_name}] 浏览器必填回归-完全空白新增仍被拒绝且不污染存储",
                    f"KR/JP/EN 三必填保存拦截失效: {required_blank_rejection}",
                )
            pronunciation_tag_live_preview = driver.execute_script("""
                const app = window.app;
                const input = document.getElementById('inputPronunciationNote');
                const container = document.getElementById('modalTagsContainer');
                const modal = document.getElementById('wordModal');
                if (!app || !input || !container || !modal) return null;
                const originalDraftTags = Array.isArray(app.editingModalTags) ? [...app.editingModalTags] : [];
                const originalInputValue = input.value;
                const wordsBefore = JSON.stringify(app.words);
                const storageBefore = localStorage.getItem(app.STORAGE_KEY);
                app.editingModalTags = originalDraftTags.filter(tag => tag !== '发音');
                input.value = '';
                app.renderModalTags();
                const absentBeforeInput = !app.editingModalTags.includes('发音')
                  && !Array.from(container.querySelectorAll('.tag-badge')).some(tag => tag.textContent.includes('发音'));
                input.value = '实时发音备注标签测试';
                input.dispatchEvent(new Event('input', { bubbles: true }));
                const draftUpdatedImmediately = app.editingModalTags.includes('发音');
                const tagVisibleImmediately = Array.from(container.querySelectorAll('.tag-badge'))
                  .some(tag => tag.textContent.includes('发音'));
                const noPrematurePersistence = JSON.stringify(app.words) === wordsBefore
                  && localStorage.getItem(app.STORAGE_KEY) === storageBefore;
                const inputHandlerBound = typeof input.oninput === 'function';
                const modalStayedOpen = modal.classList.contains('active');
                input.value = originalInputValue;
                app.editingModalTags = originalDraftTags;
                app.renderModalTags();
                return {
                  absentBeforeInput,
                  draftUpdatedImmediately,
                  tagVisibleImmediately,
                  noPrematurePersistence,
                  inputHandlerBound,
                  modalStayedOpen,
                };
            """)
            self.assert_true(
                bool(pronunciation_tag_live_preview and all(pronunciation_tag_live_preview.values())),
                f"[{lang_name}] 浏览器编辑弹窗-输入发音备注立即显示发音 Tag 且保存前不落库",
                f"发音备注与标签草稿未即时联动或提前持久化: {pronunciation_tag_live_preview}",
            )
            dynamic_example_pair_editor = driver.execute_script("""
                const app = window.app;
                const addButton = document.getElementById('addExamplePairBtn');
                if (!app || !addButton) return null;
                for (let index = 0; index < 9; index++) addButton.click();
                let rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const addedWithoutFixedMaximum = rows.length === 9;
                const sequentialLabels = rows.every((row, index) =>
                  row.dataset.exampleIndex === String(index)
                  && row.querySelector('.example-source-input')?.getAttribute('aria-label')?.endsWith(String(index + 1))
                  && row.querySelector('.example-translation-input')?.getAttribute('aria-label')?.endsWith(String(index + 1))
                );
                const everyRowRemovable = rows.every(row => row.querySelector('.example-pair-remove-btn')?.disabled === false);
                while (rows.length > 0) {
                  const removeButton = rows[rows.length - 1].querySelector('.example-pair-remove-btn');
                  if (!removeButton || !app.removeExamplePairRow(removeButton)) break;
                  rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                }
                const removedFreelyToZero = rows.length === 0;
                return {addedWithoutFixedMaximum, sequentialLabels, everyRowRemovable, removedFreelyToZero};
            """)
            self.assert_true(
                bool(dynamic_example_pair_editor and all(dynamic_example_pair_editor.values())),
                f"[{lang_name}] 浏览器新增弹窗-＋可连续追加且每条例句均可删除至零条",
                f"动态例句添加、重编号或自由删除异常: {dynamic_example_pair_editor}",
            )
            wrapped_example_pair_editor = driver.execute_script("""
                const app = window.app;
                if (!app) return null;
                const row = app.addExamplePairRow();
                const source = row?.querySelector('.example-source-input');
                const translation = row?.querySelector('.example-translation-input');
                if (!source || !translation) return null;
                source.value = 'これは編集欄の幅を大きく超える長い例文で、後半まで横スクロールせずにすべて読めることを確認するための文章です。'.repeat(3);
                translation.value = '这是一条明显超过编辑栏宽度的长译文，用来确认不用横向滚动也能直接读到句子最后的全部内容。'.repeat(3);
                source.dispatchEvent(new Event('input', { bubbles: true }));
                translation.dispatchEvent(new Event('input', { bubbles: true }));
                const sourceStyle = getComputedStyle(source);
                const translationStyle = getComputedStyle(translation);
                const result = {
                  usesTextareas: source.tagName === 'TEXTAREA' && translation.tagName === 'TEXTAREA',
                  bothExpanded: source.offsetHeight > 38 && translation.offsetHeight > 38,
                  fullContentVisible: source.scrollHeight <= source.clientHeight + 1 && translation.scrollHeight <= translation.clientHeight + 1,
                  wrapsWithoutScrollbars: sourceStyle.overflowY === 'hidden' && translationStyle.overflowY === 'hidden'
                    && sourceStyle.whiteSpace === 'pre-wrap' && translationStyle.whiteSpace === 'pre-wrap',
                };
                app.removeExamplePairRow(row.querySelector('.example-pair-remove-btn'));
                return result;
            """)
            self.assert_true(
                bool(wrapped_example_pair_editor and all(wrapped_example_pair_editor.values())),
                f"[{lang_name}] 浏览器编辑弹窗-长例句与译文实际自动换行增高且全文可见",
                f"长句编辑框仍有横向查看或内容裁切问题: {wrapped_example_pair_editor}",
            )
            protected_modal_draft = driver.execute_script("""
                const app = window.app;
                const modal = document.getElementById('wordModal');
                const draftWord = `弹窗防误关草稿_${Date.now()}`;
                const wordInput = document.getElementById('inputWord');
                const meaningInput = document.getElementById('inputMeaning');
                if (!app || !modal || !wordInput || !meaningInput) return null;
                wordInput.value = draftWord;
                meaningInput.value = 'n. 防误关测试释义';
                document.querySelectorAll('#examplePairsEditor .example-pair-row').forEach((row, index) => {
                  row.querySelector('.example-source-input').value = `防误关原句 ${index + 1}`;
                  row.querySelector('.example-translation-input').value = `防误关译文 ${index + 1}`;
                });
                modal.dispatchEvent(new MouseEvent('click', { bubbles: true }));
                return {
                  draftWord,
                  backdropIgnored: modal.classList.contains('active') && wordInput.value === draftWord,
                };
            """)
            draft_word_input = driver.find_element(By.ID, 'inputWord')
            draft_word_input.send_keys(Keys.ENTER)
            time.sleep(0.1)
            enter_state = driver.execute_script("""
                const modal = document.getElementById('wordModal');
                const draftWord = arguments[0];
                return {
                  stayedOpen: modal?.classList.contains('active') === true,
                  draftPreserved: document.getElementById('inputWord')?.value === draftWord,
                  notSaved: !window.app.words.some(word => word.word === draftWord),
                };
            """, protected_modal_draft.get('draftWord') if protected_modal_draft else '')
            draft_word_input.send_keys(Keys.ESCAPE)
            driver.execute_script("document.getElementById('wordForm')?.requestSubmit();")
            submit_escape_state = driver.execute_script("""
                const modal = document.getElementById('wordModal');
                const draftWord = arguments[0];
                return {
                  stayedOpen: modal?.classList.contains('active') === true,
                  draftPreserved: document.getElementById('inputWord')?.value === draftWord,
                  notSaved: !window.app.words.some(word => word.word === draftWord),
                };
            """, protected_modal_draft.get('draftWord') if protected_modal_draft else '')
            driver.find_element(By.ID, 'closeModalBtn').click()
            close_and_reopen_state = driver.execute_script("""
                const modal = document.getElementById('wordModal');
                const closedByX = modal?.classList.contains('active') === false;
                document.getElementById('quickAddBtn')?.click();
                return {
                  closedByX,
                  reopenedBlank: modal?.classList.contains('active') === true
                    && document.getElementById('inputWord')?.value === '',
                };
            """)
            protected_modal_ok = bool(
                protected_modal_draft
                and protected_modal_draft.get('backdropIgnored')
                and enter_state
                and all(enter_state.values())
                and submit_escape_state
                and all(submit_escape_state.values())
                and close_and_reopen_state
                and all(close_and_reopen_state.values())
            )
            self.assert_true(
                protected_modal_ok,
                f"[{lang_name}] 浏览器新增弹窗-遮罩/Enter/Esc/非点击提交均不关闭且×可显式关闭",
                f"新增弹窗草稿防误关失败: backdrop={protected_modal_draft}, enter={enter_state}, submit_escape={submit_escape_state}, close={close_and_reopen_state}",
            )
            first_pointer_save = driver.execute_async_script("""
                const secondaryInputId = arguments[0] || '';
                const secondaryField = arguments[1] || '';
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const modal = document.getElementById('wordModal');
                  const saveButton = document.getElementById('saveWordBtn');
                  const wordInput = document.getElementById('inputWord');
                  const readingInput = document.getElementById('inputReading');
                  const pronunciationNoteInput = document.getElementById('inputPronunciationNote');
                  const partOfSpeechInput = document.getElementById('inputPartOfSpeech');
                  const meaningInput = document.getElementById('inputMeaning');
                  const secondaryInput = secondaryInputId ? document.getElementById(secondaryInputId) : null;
                  const userNoteInput = document.getElementById('inputUserNote');
                  if (!document.querySelector('#examplePairsEditor .example-pair-row')) app?.addExamplePairRow(null, false);
                  const exampleSourceInput = document.querySelector('#examplePairsEditor .example-source-input');
                  const exampleTranslationInput = document.querySelector('#examplePairsEditor .example-translation-input');
                  if (!app || !modal || !saveButton || !wordInput || !readingInput || !pronunciationNoteInput
                      || !partOfSpeechInput || !meaningInput || !userNoteInput || !exampleSourceInput || !exampleTranslationInput) {
                    done(null);
                    return;
                  }

                  const wordsSnapshot = JSON.stringify(app.words);
                  const storageSnapshot = localStorage.getItem(app.STORAGE_KEY);
                  const pendingKey = app.PENDING_CLOUD_KEY;
                  const pendingSnapshot = pendingKey ? localStorage.getItem(pendingKey) : null;
                  const testWord = `首次按下直接保存_${Date.now()}`;
                  const values = {
                    reading: '[first-save-reading]',
                    pronunciationNote: '第一次保存发音备注',
                    partOfSpeech: '测试词性、第二词性',
                    meaning: '第一次按下保存时的最新释义',
                    secondaryMeaning: 'First pointer secondary meaning',
                    userNote: '说明输入框仍聚焦时的最新内容',
                    example: '第一次点击就保存的例句。',
                    trans: '第一次点击即保存的例句翻译。',
                  };
                  wordInput.value = testWord;
                  readingInput.value = values.reading;
                  pronunciationNoteInput.value = values.pronunciationNote;
                  partOfSpeechInput.value = values.partOfSpeech;
                  meaningInput.value = values.meaning;
                  if (secondaryInput) secondaryInput.value = values.secondaryMeaning;
                  userNoteInput.value = values.userNote;
                  exampleSourceInput.value = values.example;
                  exampleTranslationInput.value = values.trans;
                  userNoteInput.focus();
                  const focusedBeforeSave = document.activeElement === userNoteInput;

                  const dispatchAccepted = saveButton.dispatchEvent(new PointerEvent('pointerdown', {
                    bubbles: true,
                    cancelable: true,
                    pointerId: 1,
                    pointerType: 'touch',
                    isPrimary: true,
                    button: 0,
                  }));
                  for (let attempt = 0; attempt < 100 && app._wordModalSaveInFlight; attempt += 1) {
                    await new Promise(resolve => setTimeout(resolve, 20));
                  }
                  const matches = app.words.filter(word => word.word === testWord);
                  const savedWord = matches[0];
                  const storedWords = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]');
                  const storedWord = storedWords.find(word => word.word === testWord);
                  app.renderWordList();
                  const savedCard = savedWord ? document.querySelector(`[data-id="${savedWord.id}"]`) : null;
                  const savedPartOfSpeechBadges = Array.from(savedCard?.querySelectorAll('.part-of-speech-label') || []).map(label => label.textContent.trim());
                  if (savedWord) app.openWordModal(savedWord);
                  const editModalRefilledAllPartOfSpeech = partOfSpeechInput.value === values.partOfSpeech;
                  app.closeWordModal();
                  const allFieldsSaved = Boolean(savedWord && storedWord)
                    && savedWord.reading === values.reading
                    && savedWord.pronunciationNote === values.pronunciationNote
                    && savedWord.partOfSpeech === values.partOfSpeech
                    && savedWord.meaning === values.meaning
                    && savedWord.userNote === values.userNote
                    && savedWord.examples?.[0]?.example === values.example
                    && savedWord.examples?.[0]?.trans === values.trans
                    && storedWord.userNote === values.userNote
                    && storedWord.partOfSpeech === values.partOfSpeech
                    && storedWord.examples?.[0]?.example === values.example
                    && (!secondaryInput || (savedWord?.[secondaryField] === values.secondaryMeaning && storedWord?.[secondaryField] === values.secondaryMeaning));
                  const result = {
                    focusedBeforeSave,
                    pointerHandled: dispatchAccepted === false,
                    savedOnPointerDownWithoutClick: matches.length === 1,
                    allFieldsSaved,
                    multiPartOfSpeechRendered: savedPartOfSpeechBadges.join('|') === '测试词性|第二词性',
                    editModalRefilledAllPartOfSpeech,
                    persistedAfterInputCommit: Boolean(storedWord),
                    modalClosed: modal.classList.contains('active') === false,
                  };

                  app.words = JSON.parse(wordsSnapshot);
                  if (storageSnapshot === null) localStorage.removeItem(app.STORAGE_KEY);
                  else localStorage.setItem(app.STORAGE_KEY, storageSnapshot);
                  if (pendingKey) {
                    if (pendingSnapshot === null) localStorage.removeItem(pendingKey);
                    else localStorage.setItem(pendingKey, pendingSnapshot);
                  }
                  app.renderWordList();
                  app.openWordModal();
                  done(result);
                })().catch(error => done({ error: String(error?.message || error) }));
            """, secondary_input_id or "", secondary_field or "")
            self.assert_true(
                bool(first_pointer_save and all(first_pointer_save.values())),
                f"[{lang_name}] 浏览器新增弹窗-说明保持焦点时第一次 pointerdown 保存全部输入框最新值",
                f"第一次保存交互仍被失焦或输入法组合吞掉、没有保存完整草稿或发生重复保存: {first_pointer_save}",
            )
            mobile_word_save_fallback = driver.execute_async_script("""
                const secondaryInputId = arguments[0] || '';
                const secondaryField = arguments[1] || '';
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const modal = document.getElementById('wordModal');
                  const saveButton = document.getElementById('saveWordBtn');
                  const wordInput = document.getElementById('inputWord');
                  const partOfSpeechInput = document.getElementById('inputPartOfSpeech');
                  const meaningInput = document.getElementById('inputMeaning');
                  const secondaryInput = secondaryInputId ? document.getElementById(secondaryInputId) : null;
                  if (!app || !modal || !saveButton || !wordInput || !partOfSpeechInput || !meaningInput) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const originalWords = JSON.parse(JSON.stringify(app.words));
                  const originalStorage = localStorage.getItem(app.STORAGE_KEY);
                  const originalPending = app.getPendingCloudChanges();
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  const testWord = `手机IndexedDB备用保存_${Date.now()}`;
                  const meaningValue = '手机本地主存储受限时的最新释义';
                  const secondaryMeaningValue = 'IndexedDB fallback secondary meaning';
                  let result = null;
                  try {
                    app.openWordModal();
                    wordInput.value = testWord;
                    partOfSpeechInput.value = '测试词性';
                    meaningInput.value = meaningValue;
                    if (secondaryInput) secondaryInput.value = secondaryMeaningValue;
                    storagePrototype.setItem = function(key, value) {
                      if (key === app.STORAGE_KEY || key === app.PENDING_CLOUD_KEY) {
                        throw new DOMException('模拟手机 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };
                    const firstSave = app.commitWordModalDraftAndSave();
                    const buttonLockedDuringFallback = saveButton.disabled === true
                      && saveButton.getAttribute('aria-busy') === 'true'
                      && app._wordModalSaveInFlight === true;
                    const secondSaveIgnored = await app.commitWordModalDraftAndSave() === false;
                    const saveSucceeded = await firstSave === true;
                    const matchingWords = app.words.filter(word => word.word === testWord);
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const durableWord = durableSnapshot?.words?.find(word => word.word === testWord);
                    result = {
                      buttonLockedDuringFallback,
                      secondSaveIgnored,
                      saveSucceeded,
                      savedExactlyOnce: matchingWords.length === 1,
                      latestFieldsSaved: secondaryInput
                        ? matchingWords[0]?.[secondaryField] === secondaryMeaningValue && durableWord?.[secondaryField] === secondaryMeaningValue
                        : matchingWords[0]?.meaning === meaningValue && durableWord?.meaning === meaningValue,
                      indexedDbConfirmed: Boolean(durableWord),
                      localStorageActuallyRejected: SafeStorage.hasVolatileValue(app.STORAGE_KEY),
                      modalClosedAfterFallback: modal.classList.contains('active') === false,
                      buttonUnlockedAfterFallback: saveButton.disabled === false && !saveButton.hasAttribute('aria-busy'),
                      noFalseFailureToast: !document.getElementById('toast')?.textContent.includes('保存失败'),
                    };
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    app.words = originalWords;
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.renderWordList();
                    app.openWordModal();
                  }
                  done(result);
                })().catch(error => done({error: String(error && error.message || error)}));
            """, secondary_input_id or "", secondary_field or "")
            self.assert_true(
                bool(
                    mobile_word_save_fallback
                    and not mobile_word_save_fallback.get('error')
                    and all(mobile_word_save_fallback.values())
                ),
                f"[{lang_name}] 浏览器手机存储-主存储失败后等待 IndexedDB 保存且防重复提交",
                f"手机 localStorage 受限时仍误报失败、未等待 IndexedDB 或重复创建词条: {mobile_word_save_fallback}",
            )
            manual_add_tag_editor = driver.execute_script("""
                const app = window.app;
                const group = document.getElementById('addWordTagsGroup');
                const container = document.getElementById('modalTagsContainer');
                const groupVisible = group && getComputedStyle(group).display !== 'none';
                const startsEmpty = !!container && container.querySelectorAll('.tag-badge').length === 0 && app.editingModalTags.length === 0;
                container?.querySelector('.add-tag-btn')?.click();
                let input = container?.querySelector('.inline-tag-input');
                if (input) {
                  input.value = '手动Tag';
                  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
                }
                const added = app.editingModalTags.length === 1 && app.editingModalTags[0] === '手动Tag';
                const customBadge = container?.querySelector('.tag-badge.custom-tag');
                const referenceBadge = document.createElement('span');
                referenceBadge.className = 'tag-badge';
                referenceBadge.textContent = '#参考标签';
                container?.appendChild(referenceBadge);
                const customStyle = customBadge ? getComputedStyle(customBadge) : null;
                const referenceStyle = getComputedStyle(referenceBadge);
                const uniformGray = !!customStyle
                  && customStyle.backgroundColor === referenceStyle.backgroundColor
                  && customStyle.color === referenceStyle.color
                  && customStyle.borderTopWidth === referenceStyle.borderTopWidth
                  && customStyle.boxShadow === referenceStyle.boxShadow;
                referenceBadge.remove();
                container?.querySelector('.modal-editable-tag')?.click();
                input = container?.querySelector('.inline-tag-input');
                const editPrefilled = input?.value === '手动Tag';
                if (input) {
                  input.value = '自定义新词Tag';
                  input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
                }
                const edited = app.editingModalTags.length === 1 && app.editingModalTags[0] === '自定义新词Tag';
                container?.querySelector('.remove-tag-x')?.click();
                const deleted = app.editingModalTags.length === 0 && container?.querySelectorAll('.tag-badge').length === 0;
                return { groupVisible, startsEmpty, added, uniformGray, editPrefilled, edited, deleted };
            """)
            self.assert_true(
                bool(manual_add_tag_editor and all(manual_add_tag_editor.values())),
                f"[{lang_name}] 浏览器新增弹窗-Tag 灰色统一并支持输入、改名与删除",
                f"新增弹窗 Tag 灰色统一或手动编辑全流程失败: {manual_add_tag_editor}",
            )
            manual_add_rating_similar = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                const app = window.app;
                const ratingGroup = document.getElementById('addWordRatingGroup');
                const masteredGroup = document.getElementById('addWordMasteredGroup');
                const masteredButton = document.getElementById('modalDraftMasteredBtn');
                const similarGroup = document.getElementById('addWordSimilarGroup');
                const ratingWidget = document.querySelector('#modalDraftRating .modal-draft-star-rating');
                const searchInput = document.getElementById('modalSimilarSearchInput');
                const results = document.getElementById('modalSimilarSearchResults');
                const selectedList = document.getElementById('modalSelectedSimilarWords');
                const target = app.words[0];
                if (!ratingGroup || !masteredGroup || !masteredButton || !similarGroup || !ratingWidget || !searchInput || !results || !selectedList || !target) {
                  done(null);
                  return;
                }
                const originalTarget = JSON.parse(JSON.stringify(target));
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  ratingSort: app.ratingSort
                };
                const groupsVisible = getComputedStyle(ratingGroup).display !== 'none'
                  && getComputedStyle(masteredGroup).display !== 'none'
                  && getComputedStyle(similarGroup).display !== 'none';
                const startsEmpty = app.editingModalRating === 0
                  && app.editingModalMastered === false
                  && app.editingModalSimilarWordIds.length === 0
                  && document.getElementById('inputPronunciationNote')?.value === ''
                  && ratingWidget.querySelectorAll('.rating-star.filled').length === 0
                  && masteredButton.textContent.trim() === '🔄 学习中'
                  && masteredButton.getAttribute('aria-pressed') === 'false';

                const ratingRect = ratingWidget.getBoundingClientRect();
                ratingWidget.dispatchEvent(new MouseEvent('click', {
                  bubbles: true,
                  clientX: ratingRect.left + ratingRect.width * 0.72,
                  clientY: ratingRect.top + ratingRect.height / 2
                }));
                const ratingSet = app.editingModalRating === 4
                  && document.querySelectorAll('#modalDraftRating .rating-star.filled').length === 4
                  && document.querySelector('#modalDraftRating .modal-draft-star-rating')?.getAttribute('aria-valuenow') === '4';
                masteredButton.click();
                const masteredSet = app.editingModalMastered === true
                  && masteredButton.textContent.trim() === '✅ 已掌握'
                  && masteredButton.getAttribute('aria-pressed') === 'true'
                  && masteredButton.classList.contains('status-mastered');

                const findTargetResult = () => Array.from(results.querySelectorAll('.similar-word-search-result')).find(button =>
                  button.querySelector('strong')?.textContent === target.word
                );
                searchInput.value = target.word;
                searchInput.dispatchEvent(new Event('input', { bubbles: true }));
                const firstResult = findTargetResult();
                const searchFound = !!firstResult;
                firstResult?.click();
                const selected = app.editingModalSimilarWordIds.map(String).includes(String(target.id));
                const selectedChip = selectedList.querySelector(`[data-similar-word-id="${target.id}"]`);
                const selectedRendered = !!selectedChip && selectedChip.querySelector('.modal-draft-selected-word-title')?.textContent.includes(target.word);
                selectedChip?.querySelector('.similar-word-remove-btn')?.click();
                const removed = !app.editingModalSimilarWordIds.map(String).includes(String(target.id))
                  && !selectedList.querySelector(`[data-similar-word-id="${target.id}"]`);
                const secondResult = findTargetResult();
                secondResult?.click();
                const readded = app.editingModalSimilarWordIds.map(String).includes(String(target.id));

                const testWord = `新增弹窗星级相近词测试_${Date.now()}`;
                document.getElementById('inputWord').value = testWord;
                document.getElementById('inputPartOfSpeech').value = '自定义测试词性';
                const readingInput = document.getElementById('inputReading');
                readingInput.value = 'test-reading';
                readingInput.dispatchEvent(new Event('blur', { bubbles: true }));
                const readingAutoBracketed = readingInput.value === '[test-reading]';
                const duplicateBracketsRemoved = app.normalizeBracketedReading('[[test-reading]]') === '[test-reading]';
                const pitchNumbersRemoved = ['[test-reading①]', '[test-reading]②', '⓪test-reading⑳']
                  .every(value => app.normalizeBracketedReading(value) === '[test-reading]');
                document.getElementById('inputMeaning').value = 'n. 新增弹窗测试释义';
                document.getElementById('inputPronunciationNote').value = '新增弹窗发音备注测试';
                const krMeaningInput = document.getElementById('inputKrMeaning');
                if (krMeaningInput) krMeaningInput.value = '추가 창 테스트 뜻';
                document.querySelectorAll('#examplePairsEditor .example-pair-row').forEach((row, index) => {
                  row.querySelector('.example-source-input').value = `新增测试原句 ${index + 1}`;
                  row.querySelector('.example-translation-input').value = `新增测试译文 ${index + 1}`;
                });
                const saveSucceeded = await app.commitWordModalDraftAndSave();
                const newWord = app.words.find(word => word.word === testWord);
                const savedRating = newWord?.rating === 4;
                const savedMastered = newWord?.mastered === true;
                const savedReading = newWord?.reading === '[test-reading]';
                const savedPronunciationNote = newWord?.pronunciationNote === '新增弹窗发音备注测试'
                  && newWord?.tags?.includes('发音');
                const savedPartOfSpeech = newWord?.partOfSpeech === '自定义测试词性' && !newWord?.tags?.includes('自定义测试词性');
                const savedManualRelation = Array.isArray(newWord?.manualSimilarWordIds)
                  && newWord.manualSimilarWordIds.map(String).includes(String(target.id));
                const automaticSnapshotEmpty = Array.isArray(newWord?.autoSimilarWordIds) && newWord.autoSimilarWordIds.length === 0;
                const reverseRelation = Array.isArray(target.manualSimilarWordIds)
                  && target.manualSimilarWordIds.map(String).includes(String(newWord?.id));
                const mutualRecommendation = !!newWord
                  && app.getSimilarWords(newWord, 3).some(word => String(word.id) === String(target.id))
                  && app.getSimilarWords(target, 3).some(word => String(word.id) === String(newWord.id));
                const storedNewWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(newWord?.id));
                const persisted = storedNewWord?.rating === 4
                  && storedNewWord?.mastered === true
                  && storedNewWord?.reading === '[test-reading]'
                  && storedNewWord?.pronunciationNote === '新增弹窗发音备注测试'
                  && storedNewWord?.tags?.includes('发音')
                  && storedNewWord?.partOfSpeech === '自定义测试词性'
                  && !storedNewWord?.tags?.includes('自定义测试词性')
                  && storedNewWord.manualSimilarWordIds?.map(String).includes(String(target.id));
                const modalClosed = document.getElementById('wordModal')?.classList.contains('active') === false;

                if (newWord) app.words = app.words.filter(word => String(word.id) !== String(newWord.id));
                const targetIndex = app.words.findIndex(word => String(word.id) === String(originalTarget.id));
                if (targetIndex >= 0) app.words[targetIndex] = originalTarget;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.ratingSort = originalState.ratingSort;
                app.saveData();
                app.renderWordList();
                app.closeWordModal();
                done({
                  groupsVisible, startsEmpty, ratingSet, masteredSet, searchFound, selected,
                  selectedRendered, removed, readded, savedRating, savedManualRelation,
                  savedMastered, readingAutoBracketed, duplicateBracketsRemoved, pitchNumbersRemoved, savedReading,
                  savedPronunciationNote, savedPartOfSpeech, automaticSnapshotEmpty, reverseRelation, mutualRecommendation, persisted, modalClosed,
                  saveSucceeded
                });
                })().catch(error => done({error:String(error?.message || error)}));
            """)
            self.assert_true(
                bool(manual_add_rating_similar and all(manual_add_rating_similar.values())),
                f"[{lang_name}] 浏览器新增弹窗-独立词性、星级、状态、读音、发音备注与相近词保存全流程",
                f"新增弹窗独立词性、星级、状态、读音/发音备注规范化或相近词交互失败: {manual_add_rating_similar}",
            )

            shared_add_edit_modal = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                const app = window.app;
                const target = app.words.find(word => app.getParsedExamples(word).length >= 3);
                const candidate = app.words.find(word => target && String(word.id) !== String(target.id));
                if (!target || !candidate) {
                  done(null);
                  return;
                }
                const originalWords = JSON.stringify(app.words);
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  ratingSort: app.ratingSort
                };
                const sharedGroupIds = ['addWordPartOfSpeechGroup', 'addWordTagsGroup', 'addWordRatingGroup', 'addWordMasteredGroup', 'addWordSimilarGroup'];
                const form = document.getElementById('wordForm');

                app.openWordModal();
                const addTitle = document.getElementById('modalTitle')?.textContent || '';
                const addSignature = Array.from(form?.children || []).map(node => `${node.tagName}:${node.id || node.className}`).join('|');
                const addGroupsVisible = sharedGroupIds.every(id => getComputedStyle(document.getElementById(id)).display !== 'none');
                const addPronunciationNoteStartsEmpty = document.getElementById('inputPronunciationNote')?.value === '';
                app.closeWordModal();

                target.pronunciationNote = '原有弹窗发音备注';
                app.openWordModal(target);
                const editTitle = document.getElementById('modalTitle')?.textContent || '';
                const editSignature = Array.from(form?.children || []).map(node => `${node.tagName}:${node.id || node.className}`).join('|');
                const editGroupsVisible = sharedGroupIds.every(id => getComputedStyle(document.getElementById(id)).display !== 'none');
                const expectedSimilarIds = app.getSimilarWords(target).map(word => String(word.id));
                const expectedLoadedTags = [...new Set([...(target.tags || []), '发音'])];
                const existingValuesLoaded = document.getElementById('inputWord')?.value === String(target.word || '')
                  && document.getElementById('inputReading')?.value === app.normalizeBracketedReading(target.reading)
                  && document.getElementById('inputPronunciationNote')?.value === '原有弹窗发音备注'
                  && document.getElementById('inputMeaning')?.value === String(target.meaning || '')
                  && document.getElementById('inputPartOfSpeech')?.value === String(target.partOfSpeech || '')
                  && JSON.stringify(app.editingModalTags) === JSON.stringify(expectedLoadedTags)
                  && app.editingModalRating === app.normalizeRating(target.rating)
                  && app.editingModalMastered === Boolean(target.mastered)
                  && JSON.stringify(app.editingModalSimilarWordIds) === JSON.stringify(expectedSimilarIds);
                const onlyTitleChanges = addSignature === editSignature
                  && addTitle !== editTitle
                  && addTitle.startsWith('添加')
                  && editTitle.startsWith('编辑');

                const editedTags = ['编辑字段测试'];
                const editedPartOfSpeech = '自定义编辑词性';
                const editedRating = app.normalizeRating(target.rating) === 5 ? 4 : 5;
                const editedMastered = !Boolean(target.mastered);
                app.editingModalTags = [...editedTags];
                app.editingModalRating = editedRating;
                app.editingModalMastered = editedMastered;
                app.editingModalSimilarWordIds = [String(candidate.id)];
                document.getElementById('inputPartOfSpeech').value = editedPartOfSpeech;
                app.renderModalTags();
                app.renderModalDraftRating();
                app.renderModalDraftMastered();
                app.renderModalSelectedSimilarWords();
                document.getElementById('inputPronunciationNote').value = '编辑弹窗发音备注测试';
                document.getElementById('inputUserNote').value = '编辑弹窗共用字段测试';

                const similarSearch = document.getElementById('modalSimilarSearchInput');
                similarSearch.value = target.word;
                similarSearch.dispatchEvent(new Event('input', { bubbles: true }));
                const selfExcludedFromSearch = !Array.from(document.querySelectorAll('#modalSimilarSearchResults .similar-word-search-result strong'))
                  .some(element => element.textContent === target.word);
                const saveSucceeded = await app.commitWordModalDraftAndSave();

                const savedTarget = app.words.find(word => String(word.id) === String(target.id));
                const savedCandidate = app.words.find(word => String(word.id) === String(candidate.id));
                const expectedEditedTags = [...editedTags, '发音'];
                const sharedFieldsSaved = JSON.stringify(savedTarget?.tags || []) === JSON.stringify(expectedEditedTags)
                  && savedTarget?.partOfSpeech === editedPartOfSpeech
                  && !savedTarget?.tags?.includes(editedPartOfSpeech)
                  && savedTarget?.rating === editedRating
                  && Boolean(savedTarget?.mastered) === editedMastered
                  && savedTarget?.pronunciationNote === '编辑弹窗发音备注测试'
                  && savedTarget?.userNote === '编辑弹窗共用字段测试'
                  && JSON.stringify((savedTarget?.manualSimilarWordIds || []).map(String)) === JSON.stringify([String(candidate.id)]);
                const reverseRelationSaved = (savedCandidate?.manualSimilarWordIds || []).map(String).includes(String(target.id));
                const storedTarget = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(target.id));
                const persisted = storedTarget?.rating === editedRating
                  && Boolean(storedTarget?.mastered) === editedMastered
                  && storedTarget?.partOfSpeech === editedPartOfSpeech
                  && storedTarget?.pronunciationNote === '编辑弹窗发音备注测试'
                  && storedTarget?.userNote === '编辑弹窗共用字段测试'
                  && JSON.stringify(storedTarget?.tags || []) === JSON.stringify(expectedEditedTags)
                  && (storedTarget?.manualSimilarWordIds || []).map(String).includes(String(candidate.id));

                app.words = JSON.parse(originalWords);
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.ratingSort = originalState.ratingSort;
                app.saveData();
                app.renderWordList();
                app.closeWordModal();
                done({
                  addGroupsVisible, addPronunciationNoteStartsEmpty, editGroupsVisible, onlyTitleChanges, existingValuesLoaded,
                  selfExcludedFromSearch, sharedFieldsSaved, reverseRelationSaved, persisted, saveSucceeded
                });
                })().catch(error => done({error:String(error?.message || error)}));
            """)
            self.assert_true(
                bool(shared_add_edit_modal and all(shared_add_edit_modal.values())),
                f"[{lang_name}] 浏览器新建/编辑弹窗-发音备注独立为空/回填且全部旧值可编辑保存",
                f"新建/编辑弹窗字段镜像、发音备注空白新建/回填或保存失败: {shared_add_edit_modal}",
            )

            status_rating_persistence = driver.execute_script("""
                const app = window.app;
                const target = app.words.find(word => word && !word.mastered);
                if (!target) return null;
                const targetId = String(target.id);
                const originalWord = JSON.parse(JSON.stringify(target));
                const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                const originalState = {
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  selectedTags: Array.from(app.selectedTags || []),
                  currentPage: app.currentPage,
                  ratingSort: app.ratingSort
                };

                app.currentFilter = 'learning';
                app.subFilter = 'all';
                app.searchQuery = String(target.word || '').toLowerCase();
                app.selectedTags = new Set();
                app.currentPage = 1;
                app.renderWordList();
                const initialCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === targetId);
                const bottomStatusRemoved = !initialCard?.querySelector('.card-actions button[onclick*="toggleMastered"]');
                const statusButton = initialCard?.querySelector('.word-card-status-btn');
                const statusBeforeRating = !!statusButton && !!initialCard?.querySelector('.word-card-rating')
                  && Boolean(statusButton.compareDocumentPosition(initialCard.querySelector('.word-card-rating')) & Node.DOCUMENT_POSITION_FOLLOWING);
                const beforeUpdatedAt = Number(target.updatedAt || 0);
                statusButton?.click();

                const masteredWord = app.words.find(word => String(word.id) === targetId);
                const statusMemoryUpdated = masteredWord?.mastered === true;
                const statusTimestampUpdated = Number(masteredWord?.updatedAt || 0) > beforeUpdatedAt;
                const hiddenFromLearning = !Array.from(document.querySelectorAll('#wordList .word-card')).some(card => String(card.dataset.id) === targetId);
                const statusStoredWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === targetId);
                const statusStored = statusStoredWord?.mastered === true && Number(statusStoredWord.updatedAt || 0) === Number(masteredWord?.updatedAt || 0);
                const searchMatchesAfterStatus = app.getSearchFilteredWords();
                const expectedLearning = searchMatchesAfterStatus.filter(word => !word.mastered).length;
                const expectedMastered = searchMatchesAfterStatus.filter(word => word.mastered).length;
                const statusStatsUpdated = Number(document.getElementById('count-learning')?.textContent) === expectedLearning
                  && Number(document.getElementById('count-mastered')?.textContent) === expectedMastered
                  && Number(document.getElementById('count-all')?.textContent) === searchMatchesAfterStatus.length;
                const statusPendingMeta = app.getPendingCloudMeta(app.getPendingCloudChanges()[targetId]);
                const statusQueuedForCloud = statusPendingMeta.source === 'user'
                  && statusPendingMeta.changedAt >= Number(masteredWord?.updatedAt || 0);
                const statusUpdatedAt = Number(masteredWord?.updatedAt || 0);

                app.currentFilter = 'all';
                app.currentPage = 1;
                app.renderWordList();
                const masteredCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === targetId);
                const masteredLabelUpdated = masteredCard?.querySelector('.word-card-status-btn')?.textContent.includes('已掌握');
                const ratingWidget = masteredCard?.querySelector('.word-card-rating');
                const initialRating = app.normalizeRating(masteredWord?.rating);
                const nextRating = initialRating === 5 ? 4 : initialRating + 1;
                if (ratingWidget) {
                  const rect = ratingWidget.getBoundingClientRect();
                  const clientX = rect.left + rect.width * ((nextRating - 0.5) / 5);
                  ratingWidget.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerId: 77, button: 0, buttons: 1, clientX, clientY: rect.top + rect.height / 2 }));
                  ratingWidget.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerId: 77, button: 0, buttons: 0, clientX, clientY: rect.top + rect.height / 2 }));
                }

                const ratedWord = app.words.find(word => String(word.id) === targetId);
                const ratingMemoryUpdated = app.normalizeRating(ratedWord?.rating) === nextRating;
                const ratingTimestampUpdated = Number(ratedWord?.updatedAt || 0) > statusUpdatedAt;
                const ratingStoredWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === targetId);
                const ratingStored = app.normalizeRating(ratingStoredWord?.rating) === nextRating
                  && Number(ratingStoredWord?.updatedAt || 0) === Number(ratedWord?.updatedAt || 0);
                const rerenderedRating = document.querySelector(`.word-card[data-id="${targetId}"] .word-card-rating`);
                const ratingUiUpdated = rerenderedRating?.querySelectorAll('.rating-star.filled').length === nextRating
                  && rerenderedRating?.getAttribute('aria-valuenow') === String(nextRating);
                const ratingPendingMeta = app.getPendingCloudMeta(app.getPendingCloudChanges()[targetId]);
                const ratingQueuedForCloud = ratingPendingMeta.source === 'user'
                  && ratingPendingMeta.changedAt >= Number(ratedWord?.updatedAt || 0);

                const targetIndex = app.words.findIndex(word => String(word.id) === targetId);
                if (targetIndex >= 0) app.words[targetIndex] = originalWord;
                app.savePendingCloudChanges(originalPending);
                app.persistSyncedData();
                app.currentFilter = originalState.currentFilter;
                app.subFilter = originalState.subFilter;
                app.searchQuery = originalState.searchQuery;
                app.selectedTags = new Set(originalState.selectedTags);
                app.currentPage = originalState.currentPage;
                app.ratingSort = originalState.ratingSort;
                app.renderWordList();
                return {
                  bottomStatusRemoved, statusBeforeRating, statusMemoryUpdated, statusTimestampUpdated, hiddenFromLearning, statusStored,
                  statusStatsUpdated, statusQueuedForCloud, masteredLabelUpdated, ratingMemoryUpdated,
                  ratingTimestampUpdated, ratingStored, ratingUiUpdated, ratingQueuedForCloud
                };
            """)
            self.assert_true(
                bool(status_rating_persistence and all(status_rating_persistence.values())),
                f"[{lang_name}] 浏览器列表右上角状态 Label-唯一切换入口及持久化同步完整",
                f"右上角状态 Label、底部去重或持久化同步失败: {status_rating_persistence}",
            )

            first_card = driver.find_element(By.CSS_SELECTOR, '.word-card')
            driver.execute_script('arguments[0].scrollIntoView({block: "center"})', first_card)
            preview_decoration = driver.execute_script("""
                const preview = arguments[0].querySelector('.word-example-preview');
                if (!preview) return null;
                const style = getComputedStyle(preview);
                return {
                  borderWidth: parseFloat(style.borderLeftWidth || '0'),
                  borderStyle: style.borderLeftStyle,
                  paddingLeft: parseFloat(style.paddingLeft || '0')
                };
            """, first_card)
            self.assert_true(
                bool(preview_decoration and preview_decoration.get('borderWidth', 0) >= 3 and preview_decoration.get('borderStyle') == 'solid' and preview_decoration.get('paddingLeft', 0) >= 10),
                f"[{lang_name}] 浏览器列表卡片-例句左侧粉红强调边实际渲染",
                "列表卡片例句预览未渲染 3px 实线左边或缺少足够左内距",
            )
            first_card.click()
            time.sleep(0.2)
            detail_modal_active = 'active' in driver.find_element(By.ID, 'detailModal').get_attribute('class').split()
            self.assert_true(
                detail_modal_active,
                f"[{lang_name}] 浏览器真实点击-单词卡片打开详情弹窗",
                "点击第一张 .word-card 后 #detailModal 未进入 active 状态",
            )
            time.sleep(0.2)
            detail_delete_flow = driver.execute_script("""
                const app = window.app;
                const modal = document.getElementById('detailModal');
                const originalConfirm = window.confirm;
                const originalWords = JSON.parse(JSON.stringify(app.words || []));
                const originalDeleted = JSON.parse(JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {}));
                const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {}));
                const originalState = {
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchRestoreContext: app.searchRestoreContext ? JSON.parse(JSON.stringify(app.searchRestoreContext)) : null,
                  selectedTags: [...(app.selectedTags || [])],
                  selectedPartOfSpeech: [...(app.selectedPartOfSpeech || [])],
                  currentPage: app.currentPage,
                  ratingSort: app.ratingSort,
                  detailId: app.currentDetailWordId,
                  detailHistory: [...(app.detailModalHistory || [])],
                  searchInputValue: document.getElementById('searchInput')?.value || ''
                };
                const source = app.words.find(word => String(word.id) === String(app.currentDetailWordId)) || app.words[0];
                let result = { setup:false };
                try {
                  if (!source) return result;
                  const fixtureId = `detail_delete_fixture_${Date.now()}_${Math.random().toString(36).slice(2)}`;
                  const ancestorId = `detail_delete_ancestor_${Date.now()}_${Math.random().toString(36).slice(2)}`;
                  const rootId = `detail_delete_root_${Date.now()}_${Math.random().toString(36).slice(2)}`;
                  const fixture = JSON.parse(JSON.stringify(source));
                  fixture.id = fixtureId;
                  fixture.word = `${String(source.word || 'fixture')} · detail delete fixture`;
                  fixture.createdAt = Date.now();
                  fixture.updatedAt = Date.now();
                  fixture.manualSimilarWordIds = [String(source.id)];
                  fixture.hiddenSimilarWordIds = (fixture.hiddenSimilarWordIds || []).map(String).filter(id => id !== String(source.id));
                  const ancestorFixture = JSON.parse(JSON.stringify(source));
                  ancestorFixture.id = ancestorId;
                  ancestorFixture.word = `${String(source.word || 'fixture')} · detail ancestor fixture`;
                  ancestorFixture.createdAt = Date.now();
                  ancestorFixture.updatedAt = Date.now();
                  ancestorFixture.manualSimilarWordIds = [String(source.id)];
                  ancestorFixture.hiddenSimilarWordIds = (ancestorFixture.hiddenSimilarWordIds || []).map(String).filter(id => id !== String(source.id));
                  const rootFixture = JSON.parse(JSON.stringify(source));
                  rootFixture.id = rootId;
                  rootFixture.word = `${String(source.word || 'fixture')} · detail root fixture`;
                  rootFixture.createdAt = Date.now();
                  rootFixture.updatedAt = Date.now();
                  rootFixture.manualSimilarWordIds = [];
                  rootFixture.hiddenSimilarWordIds = [];
                  source.manualSimilarWordIds = [...new Set([
                    ...(source.manualSimilarWordIds || []).map(String),
                    String(ancestorFixture.id),
                    String(fixture.id)
                  ])];
                  source.hiddenSimilarWordIds = (source.hiddenSimilarWordIds || []).map(String)
                    .filter(id => id !== String(ancestorFixture.id) && id !== String(fixture.id));
                  app.words.push(ancestorFixture, fixture, rootFixture);
                  app.saveData();
                  app.currentFilter = 'all';
                  app.subFilter = 'all';
                  app.searchQuery = fixture.word.toLowerCase();
                  app.searchRestoreContext = null;
                  app.selectedTags = new Set();
                  app.selectedPartOfSpeech = new Set();
                  app.currentPage = 1;
                  const searchInput = document.getElementById('searchInput');
                  if (searchInput) searchInput.value = fixture.word;
                  app.renderWordList();
                  app.detailModalHistory = [];
                  app.showDetailModal(ancestorFixture.id, true);
                  document.querySelector(`#detailSimilarBlock [data-similar-word-id="${source.id}"]`)?.click();
                  document.querySelector(`#detailSimilarBlock [data-similar-word-id="${fixture.id}"]`)?.click();
                  const nestedNavigationBuilt = String(app.currentDetailWordId) === String(fixture.id)
                    && JSON.stringify(app.detailModalHistory || []) === JSON.stringify([String(ancestorFixture.id), String(source.id)]);
                  const staleHistoryId = `missing_parent_${Date.now()}_${Math.random().toString(36).slice(2)}`;
                  app.detailModalHistory.push(staleHistoryId);

                  const deleteButton = document.getElementById('detailDeleteBtn');
                  const speakButton = document.getElementById('detailSpeakBtn');
                  const editButton = document.getElementById('detailEditBtn');
                  const deleteRect = deleteButton?.getBoundingClientRect();
                  const speakRect = speakButton?.getBoundingClientRect();
                  const editRect = editButton?.getBoundingClientRect();
                  const compactLeftPlacement = !!deleteRect && !!speakRect && !!editRect
                    && deleteRect.right <= speakRect.left
                    && speakRect.right <= editRect.left
                    && Math.abs(deleteRect.width - 40) <= 1
                    && deleteRect.width < speakRect.width
                    && deleteButton?.textContent.trim() === '🗑️'
                    && deleteButton?.getAttribute('title') === '删除当前词条'
                    && deleteButton?.getAttribute('aria-label') === '删除当前词条';
                  const fixtureCardVisibleBeforeDelete = !!app.findWordCardById(fixtureId);
                  const cancellationBaseline = {
                    words: JSON.stringify(app.words),
                    storedWords: SafeStorage.getItem(app.STORAGE_KEY),
                    deleted: JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {}),
                    pending: JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {}),
                    currentDetailWordId: app.currentDetailWordId,
                    detailHistory: JSON.stringify(app.detailModalHistory || []),
                    toastText: document.getElementById('toast')?.textContent || ''
                  };
                  let confirmCalls = 0;
                  window.confirm = () => {
                    confirmCalls += 1;
                    return confirmCalls > 1;
                  };

                  deleteButton?.click();
                  const cancelKeptEverything = confirmCalls === 1
                    && JSON.stringify(app.words) === cancellationBaseline.words
                    && SafeStorage.getItem(app.STORAGE_KEY) === cancellationBaseline.storedWords
                    && JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {}) === cancellationBaseline.deleted
                    && JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {}) === cancellationBaseline.pending
                    && app.currentDetailWordId === cancellationBaseline.currentDetailWordId
                    && JSON.stringify(app.detailModalHistory || []) === cancellationBaseline.detailHistory
                    && modal?.classList.contains('active') === true
                    && (document.getElementById('toast')?.textContent || '') === cancellationBaseline.toastText;

                  const totalBeforeDelete = app.words.length;
                  const allCountBeforeDelete = Number(document.getElementById('count-all')?.textContent || 0);
                  document.getElementById('detailDeleteBtn')?.click();
                  const storedWordsAfterDelete = JSON.parse(SafeStorage.getItem(app.STORAGE_KEY) || '[]');
                  const deletedAfterDelete = app.getDeletedRecords ? app.getDeletedRecords() : {};
                  const pendingAfterDelete = app.getPendingCloudChanges ? app.getPendingCloudChanges() : {};
                  const confirmedDeletionComplete = confirmCalls === 2
                    && app.words.length === totalBeforeDelete - 1
                    && !app.words.some(word => String(word.id) === fixtureId)
                    && !storedWordsAfterDelete.some(word => String(word.id) === fixtureId)
                    && Number(deletedAfterDelete?.[fixtureId]?.deletedAt || 0) > 0
                    && !!pendingAfterDelete?.[fixtureId]
                    && !app.findWordCardById(fixtureId)
                    && Number(document.getElementById('count-all')?.textContent || 0) === allCountBeforeDelete - 1
                    && modal?.classList.contains('active') === true
                    && String(app.currentDetailWordId) === String(source.id)
                    && Array.isArray(app.detailModalHistory)
                    && JSON.stringify(app.detailModalHistory) === JSON.stringify([String(ancestorFixture.id)])
                    && document.getElementById('detailWord')?.textContent === String(source.word || '')
                    && !document.querySelector(`#detailSimilarBlock [data-similar-word-id="${fixtureId}"]`)
                    && document.getElementById('detailBackBtn')?.style.display !== 'none'
                    && (document.getElementById('toast')?.textContent || '').includes('已删除');

                  app.detailModalHistory = [`missing_root_parent_${Date.now()}_${Math.random().toString(36).slice(2)}`];
                  app.showDetailModal(rootFixture.id, true);
                  const originalRootDeleteWord = app.deleteWord;
                  let rootDeletion = false;
                  try {
                    app.deleteWord = id => String(id) === String(rootFixture.id);
                    rootDeletion = app.deleteCurrentDetailWord();
                  } finally {
                    app.deleteWord = originalRootDeleteWord;
                  }
                  const rootDeletionClosed = rootDeletion === true
                    && confirmCalls === 2
                    && modal?.classList.contains('active') === false
                    && app.currentDetailWordId === null
                    && Array.isArray(app.detailModalHistory)
                    && app.detailModalHistory.length === 0;
                  result = {
                    setup:true,
                    compactLeftPlacement,
                    fixtureCardVisibleBeforeDelete,
                    nestedNavigationBuilt,
                    cancelKeptEverything,
                    confirmedDeletionComplete,
                    rootDeletionClosed
                  };
                } finally {
                  window.confirm = originalConfirm;
                  app.words = originalWords;
                  if (app.saveDeletedRecords) app.saveDeletedRecords(originalDeleted);
                  if (app.savePendingCloudChanges) app.savePendingCloudChanges(originalPending);
                  SafeStorage.setItem(app.STORAGE_KEY, JSON.stringify(originalWords));
                  if (app.refreshWordFingerprints) app.refreshWordFingerprints();
                  app.currentFilter = originalState.currentFilter;
                  app.subFilter = originalState.subFilter;
                  app.searchQuery = originalState.searchQuery;
                  app.searchRestoreContext = originalState.searchRestoreContext;
                  app.selectedTags = new Set(originalState.selectedTags);
                  app.selectedPartOfSpeech = new Set(originalState.selectedPartOfSpeech);
                  app.currentPage = originalState.currentPage;
                  app.ratingSort = originalState.ratingSort;
                  const searchInput = document.getElementById('searchInput');
                  if (searchInput) searchInput.value = originalState.searchInputValue;
                  app.renderWordList();
                  app.updateStats();
                  app.detailModalHistory = [...originalState.detailHistory];
                  app.currentDetailWordId = originalState.detailId;
                  if (originalState.detailId && app.words.some(word => String(word.id) === String(originalState.detailId))) {
                    app.showDetailModal(originalState.detailId, true);
                  } else {
                    app.closeDetailModal();
                  }
                }
                return result;
            """)
            self.assert_true(
                bool(
                    detail_delete_flow
                    and detail_delete_flow.get('setup')
                    and detail_delete_flow.get('compactLeftPlacement')
                    and detail_delete_flow.get('fixtureCardVisibleBeforeDelete')
                    and detail_delete_flow.get('nestedNavigationBuilt')
                    and detail_delete_flow.get('cancelKeptEverything')
                    and detail_delete_flow.get('confirmedDeletionComplete')
                    and detail_delete_flow.get('rootDeletionClosed')
                ),
                f"[{lang_name}] 浏览器详情删除-嵌套返回有效上级并跳过陈旧历史、根详情才关闭",
                f"详情删除布局、确认取消保护、嵌套返回/父详情刷新、墓碑持久化或根详情关闭不完整: {detail_delete_flow}",
            )
            detail_delete_durable_runtime = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const source = app?.words?.[0];
                  if (!app || !source) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const originalWords = JSON.parse(JSON.stringify(app.words || []));
                  const originalStorage = SafeStorage.getItem(app.STORAGE_KEY);
                  const originalDeleted = JSON.parse(JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {}));
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {}));
                  const originalState = {
                    currentFilter: app.currentFilter,
                    subFilter: app.subFilter,
                    searchQuery: app.searchQuery,
                    searchRestoreContext: app.searchRestoreContext ? JSON.parse(JSON.stringify(app.searchRestoreContext)) : null,
                    selectedTags: [...(app.selectedTags || [])],
                    selectedPartOfSpeech: [...(app.selectedPartOfSpeech || [])],
                    currentPage: app.currentPage,
                    ratingSort: app.ratingSort,
                    detailId: app.currentDetailWordId,
                    detailHistory: [...(app.detailModalHistory || [])],
                    searchInputValue: document.getElementById('searchInput')?.value || ''
                  };
                  const originalConfirm = window.confirm;
                  const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                  const originalDeleteWord = app.deleteWord;
                  const originalShowToast = app.showToast;
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  const blockedKeys = new Set([app.STORAGE_KEY, app.PENDING_CLOUD_KEY, app.DELETED_KEY].map(String));
                  const setFixtureView = fixture => {
                    app.currentFilter = 'all';
                    app.subFilter = 'all';
                    app.searchQuery = String(fixture.word || '').toLowerCase();
                    app.searchRestoreContext = null;
                    app.selectedTags = new Set();
                    app.selectedPartOfSpeech = new Set();
                    app.currentPage = 1;
                    const searchInput = document.getElementById('searchInput');
                    if (searchInput) searchInput.value = fixture.word;
                    app.renderWordList();
                    app.updateStats();
                    app.showDetailModal(fixture.id, true);
                    app.detailModalHistory = [String(source.id)];
                  };
                  const createFixture = async suffix => {
                    const fixture = JSON.parse(JSON.stringify(source));
                    fixture.id = `detail_delete_durable_${suffix}_${Date.now()}_${Math.random().toString(36).slice(2)}`;
                    fixture.word = `${String(source.word || 'fixture')} · ${suffix}`;
                    fixture.createdAt = Date.now();
                    fixture.updatedAt = Date.now();
                    app.words.push(fixture);
                    app.saveData({ reportFailure: false });
                    if (app._lastSaveDataDurablePromise) await app._lastSaveDataDurablePromise.catch(() => false);
                    setFixtureView(fixture);
                    return fixture;
                  };
                  const blockPrimaryStorage = () => {
                    storagePrototype.setItem = function(key, value) {
                      if (blockedKeys.has(String(key))) {
                        throw new DOMException('模拟词条删除 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };
                  };
                  let toastMessages = [];
                  let result = null;
                  try {
                    app.showToast = message => {
                      toastMessages.push(String(message || ''));
                      return originalShowToast.call(app, message);
                    };

                    const contextFixture = await createFixture('context-change');
                    let resolveControlledDeletion = null;
                    app.deleteWord = () => new Promise(resolve => {
                      resolveControlledDeletion = resolve;
                    });
                    const controlledDeletion = app.deleteCurrentDetailWord();
                    app.detailModalHistory = [];
                    app.showDetailModal(source.id, true);
                    const switchedContextBeforeSettlement = {
                      currentDetailWordId: String(app.currentDetailWordId || ''),
                      history: JSON.stringify(app.detailModalHistory || []),
                      modalActive: document.getElementById('detailModal')?.classList.contains('active') === true
                    };
                    resolveControlledDeletion(true);
                    const controlledDeletionSaved = await Promise.resolve(controlledDeletion) === true;
                    const contextChangedNotOverwritten = controlledDeletionSaved
                      && switchedContextBeforeSettlement.currentDetailWordId === String(source.id)
                      && switchedContextBeforeSettlement.history === '[]'
                      && switchedContextBeforeSettlement.modalActive
                      && String(app.currentDetailWordId || '') === String(source.id)
                      && JSON.stringify(app.detailModalHistory || []) === '[]'
                      && document.getElementById('detailModal')?.classList.contains('active') === true;
                    app.deleteWord = originalDeleteWord;

                    const fallbackFixture = await createFixture('indexeddb-success');
                    const fallbackCountBefore = Number(document.getElementById('count-all')?.textContent || 0);
                    let fallbackConfirmCalls = 0;
                    window.confirm = () => {
                      fallbackConfirmCalls += 1;
                      return true;
                    };
                    blockPrimaryStorage();
                    toastMessages = [];
                    const fallbackDeletion = app.deleteCurrentDetailWord();
                    const pendingButton = document.getElementById('detailDeleteBtn');
                    const fallbackGuardActive = app._wordDeletionMutationInFlight === true;
                    const fallbackButtonLocked = pendingButton?.disabled === true
                      && pendingButton?.getAttribute('aria-busy') === 'true';
                    const repeatBlocked = app.deleteCurrentDetailWord() === false && fallbackConfirmCalls === 1;
                    const pendingFeedbackVisible = toastMessages.filter(message => message.includes('正在删除')).length === 1;
                    const fallbackUiPromise = app._lastWordDeletionUiPromise || fallbackDeletion;
                    const fallbackSaved = await Promise.resolve(fallbackUiPromise) === true;
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const fallbackDeletedRecord = durableSnapshot?.deletedRecords?.[String(fallbackFixture.id)];
                    const fallbackPendingRecord = durableSnapshot?.pendingCloudChanges?.[String(fallbackFixture.id)];
                    const fallbackNoReloadResult = fallbackSaved
                      && !app.words.some(word => String(word.id) === String(fallbackFixture.id))
                      && !durableSnapshot?.words?.some(word => String(word.id) === String(fallbackFixture.id))
                      && Number(fallbackDeletedRecord?.deletedAt || 0) > 0
                      && !!fallbackPendingRecord
                      && !app.findWordCardById(fallbackFixture.id)
                      && Number(document.getElementById('count-all')?.textContent || 0) === fallbackCountBefore - 1
                      && document.getElementById('detailModal')?.classList.contains('active') === true
                      && String(app.currentDetailWordId) === String(source.id)
                      && document.getElementById('detailWord')?.textContent === String(source.word || '')
                      && Array.isArray(app.detailModalHistory)
                      && app.detailModalHistory.length === 0;
                    const fallbackFeedbackExact = toastMessages.filter(message => message.includes('🗑️ 已删除')).length === 1
                      && toastMessages.filter(message => message.includes('删除失败')).length === 0;
                    const fallbackGuardReleased = app._wordDeletionMutationInFlight !== true
                      && pendingButton?.disabled === false
                      && !pendingButton?.hasAttribute('aria-busy');

                    storagePrototype.setItem = originalSetItem;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    const failureFixture = await createFixture('double-failure');
                    const failureWordsBefore = JSON.stringify(app.words);
                    const failureDeletedBefore = JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {});
                    const failurePendingBefore = JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {});
                    const failureStorageBefore = SafeStorage.getItem(app.STORAGE_KEY);
                    const failureCountBefore = Number(document.getElementById('count-all')?.textContent || 0);
                    const failureHistoryBefore = JSON.stringify(app.detailModalHistory || []);
                    let failureConfirmCalls = 0;
                    window.confirm = () => {
                      failureConfirmCalls += 1;
                      return true;
                    };
                    app.queueDurableSnapshot = () => Promise.resolve(false);
                    blockPrimaryStorage();
                    toastMessages = [];
                    const failedDeletion = app.deleteCurrentDetailWord();
                    const failurePendingButton = document.getElementById('detailDeleteBtn');
                    const failureGuardActive = app._wordDeletionMutationInFlight === true;
                    const failureButtonLocked = failurePendingButton?.disabled === true
                      && failurePendingButton?.getAttribute('aria-busy') === 'true';
                    const failureUiPromise = app._lastWordDeletionUiPromise || failedDeletion;
                    const doubleFailureRejected = await Promise.resolve(failureUiPromise) === false;
                    const doubleFailureRolledBack = doubleFailureRejected
                      && JSON.stringify(app.words) === failureWordsBefore
                      && JSON.stringify(app.getDeletedRecords ? app.getDeletedRecords() : {}) === failureDeletedBefore
                      && JSON.stringify(app.getPendingCloudChanges ? app.getPendingCloudChanges() : {}) === failurePendingBefore
                      && SafeStorage.getItem(app.STORAGE_KEY) === failureStorageBefore
                      && !!app.findWordCardById(failureFixture.id)
                      && Number(document.getElementById('count-all')?.textContent || 0) === failureCountBefore
                      && document.getElementById('detailModal')?.classList.contains('active') === true
                      && String(app.currentDetailWordId) === String(failureFixture.id)
                      && JSON.stringify(app.detailModalHistory || []) === failureHistoryBefore;
                    const failureFeedbackExact = toastMessages.filter(message => message.includes('删除失败')).length === 1
                      && toastMessages.filter(message => message.includes('🗑️ 已删除')).length === 0;
                    const failureGuardReleased = app._wordDeletionMutationInFlight !== true
                      && failurePendingButton?.disabled === false
                      && !failurePendingButton?.hasAttribute('aria-busy')
                      && failureConfirmCalls === 1;
                    result = {
                      fallbackGuardActive,
                      fallbackButtonLocked,
                      repeatBlocked,
                      pendingFeedbackVisible,
                      contextChangedNotOverwritten,
                      fallbackSaved,
                      fallbackNoReloadResult,
                      fallbackFeedbackExact,
                      fallbackGuardReleased,
                      failureGuardActive,
                      failureButtonLocked,
                      doubleFailureRejected,
                      doubleFailureRolledBack,
                      failureFeedbackExact,
                      failureGuardReleased,
                    };
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    window.confirm = originalConfirm;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    app.deleteWord = originalDeleteWord;
                    app.showToast = originalShowToast;
                    app._wordDeletionMutationInFlight = false;
                    app._lastWordDeletionMutationPromise = null;
                    app._lastWordDeletionUiPromise = null;
                    app.words = JSON.parse(JSON.stringify(originalWords));
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    if (app.saveDeletedRecords) app.saveDeletedRecords(originalDeleted);
                    if (app.savePendingCloudChanges) app.savePendingCloudChanges(originalPending);
                    SafeStorage.flushMemoryStore();
                    if (app.refreshWordFingerprints) app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.currentFilter = originalState.currentFilter;
                    app.subFilter = originalState.subFilter;
                    app.searchQuery = originalState.searchQuery;
                    app.searchRestoreContext = originalState.searchRestoreContext;
                    app.selectedTags = new Set(originalState.selectedTags);
                    app.selectedPartOfSpeech = new Set(originalState.selectedPartOfSpeech);
                    app.currentPage = originalState.currentPage;
                    app.ratingSort = originalState.ratingSort;
                    const searchInput = document.getElementById('searchInput');
                    if (searchInput) searchInput.value = originalState.searchInputValue;
                    app.renderWordList();
                    app.updateStats();
                    if (originalState.detailId && app.words.some(word => String(word.id) === String(originalState.detailId))) {
                      app.detailModalHistory = [...originalState.detailHistory];
                      app.showDetailModal(originalState.detailId, true);
                    } else {
                      app.closeDetailModal();
                    }
                  }
                  done(result);
                })().catch(error => done({ error: String(error?.stack || error?.message || error) }));
            """)
            self.assert_true(
                bool(
                    detail_delete_durable_runtime
                    and not detail_delete_durable_runtime.get('error')
                    and all(detail_delete_durable_runtime.values())
                ),
                f"[{lang_name}] 浏览器词条删除-localStorage失败等待IndexedDB、无需刷新反馈及双层失败原子回滚",
                f"词条删除备用保存、等待锁、即时界面反馈或三份状态回滚异常: {detail_delete_durable_runtime}",
            )
            detail_modal_viewport_usage = driver.execute_script("""
                const modal = document.getElementById('detailModal');
                const sheet = modal?.querySelector('.detail-sheet');
                if (!modal || !sheet || !modal.classList.contains('active')) return null;
                const modalRect = modal.getBoundingClientRect();
                const rect = sheet.getBoundingClientRect();
                const viewportHeight = modalRect.height;
                return {
                  heightRatio: rect.height / viewportHeight,
                  topGapRatio: (rect.top - modalRect.top) / viewportHeight,
                  bottomAligned: Math.abs(modalRect.bottom - rect.bottom) <= 1.5
                };
            """)
            self.assert_true(
                bool(
                    detail_modal_viewport_usage
                    and 0.91 <= detail_modal_viewport_usage.get('heightRatio', 0) <= 0.93
                    and 0.07 <= detail_modal_viewport_usage.get('topGapRatio', 1) <= 0.09
                    and detail_modal_viewport_usage.get('bottomAligned')
                ),
                f"[{lang_name}] 浏览器详情弹窗高度-占用约92%视口且顶部仅留约8%",
                f"详情弹窗没有向上扩展或已脱离底部安全边界: {detail_modal_viewport_usage}",
            )
            detail_pronunciation_add_clearance = driver.execute_script("""
                const row = document.querySelector('#detailModal .detail-pronunciation-row');
                const reading = document.getElementById('detailReading');
                const addButton = document.querySelector('#detailPronunciationNoteControls > .word-card-pronunciation-note-add-btn');
                if (!row || !reading || !addButton) return null;
                const readingRect = reading.getBoundingClientRect();
                const addRect = addButton.getBoundingClientRect();
                return {
                  horizontalGap: addRect.left - readingRect.right,
                  rowGap: parseFloat(getComputedStyle(row).columnGap || getComputedStyle(row).gap || '0'),
                  buttonMarginLeft: parseFloat(getComputedStyle(addButton).marginLeft || '0'),
                  noOverlap: addRect.left >= readingRect.right
                };
            """)
            self.assert_true(
                bool(
                    detail_pronunciation_add_clearance
                    and detail_pronunciation_add_clearance.get('horizontalGap', 0) >= 7
                    and detail_pronunciation_add_clearance.get('rowGap') == 8
                    and detail_pronunciation_add_clearance.get('buttonMarginLeft') == 0
                    and detail_pronunciation_add_clearance.get('noOverlap')
                ),
                f"[{lang_name}] 浏览器详情发音备注加号-与读音保持完整间距且无重叠",
                f"详情加号仍贴住或遮挡左侧读音: {detail_pronunciation_add_clearance}",
            )
            detail_visible_content_alignment = driver.execute_script("""
                const title = document.getElementById('detailWord');
                const reading = document.getElementById('detailReading');
                const meaning = document.getElementById('detailMeaning');
                const partOfSpeech = meaning?.querySelector('.part-of-speech-label');
                const userNoteSlot = document.getElementById('detailUserNote');
                if (!title || !reading || !meaning || !partOfSpeech || !userNoteSlot) return null;
                const originalUserNoteHtml = userNoteSlot.innerHTML;
                if (!userNoteSlot.querySelector('.user-note-text')) {
                  userNoteSlot.innerHTML = '<div class="user-note-row"><div class="user-note-display"><span class="user-note-text">alignment probe</span></div></div>';
                }
                const userNoteText = userNoteSlot.querySelector('.user-note-text');
                const leftEdges = [title, reading, partOfSpeech, userNoteText].map(element => element.getBoundingClientRect().left);
                const meaningStyle = getComputedStyle(meaning);
                const result = {
                  sharedLeftEdge: Math.max(...leftEdges) - Math.min(...leftEdges) <= 1,
                  noMeaningInset: parseFloat(meaningStyle.paddingLeft || '0') === 0
                    && parseFloat(meaningStyle.borderLeftWidth || '0') === 0,
                  transparentMeaningBackground: meaningStyle.backgroundColor === 'rgba(0, 0, 0, 0)'
                };
                userNoteSlot.innerHTML = originalUserNoteHtml;
                return result;
            """)
            self.assert_true(
                bool(detail_visible_content_alignment and all(detail_visible_content_alignment.values())),
                f"[{lang_name}] 浏览器详情弹窗排版-标题、读音、词性标签与说明共用左边线",
                f"详情弹窗可见内容仍存在额外缩进或词性释义背景未移除: {detail_visible_content_alignment}",
            )

            detail_history_pronunciation_alignment = driver.execute_script("""
                const app = window.app;
                const sourceId = app?.currentDetailWordId;
                const target = app?.words?.find(word => sourceId && String(word.id) !== String(sourceId));
                const modal = document.getElementById('detailModal');
                const header = modal?.querySelector('.detail-modal-header');
                const backButton = document.getElementById('detailBackBtn');
                const title = document.getElementById('detailWord');
                const reading = document.getElementById('detailReading');
                const pronunciationRow = modal?.querySelector('.detail-pronunciation-row');
                if (!app || !sourceId || !target || !modal || !header || !backButton || !title || !reading || !pronunciationRow) return null;
                app.showDetailModal(target.id);
                const historyRowStyle = getComputedStyle(pronunciationRow);
                const historyAligned = Math.abs(title.getBoundingClientRect().left - reading.getBoundingClientRect().left) <= 1;
                const historyStateApplied = header.classList.contains('detail-history-visible')
                  && getComputedStyle(backButton).display !== 'none'
                  && Math.abs(parseFloat(historyRowStyle.paddingLeft || '0') - 48) <= 0.5;
                app.goBackDetailModal();
                const restoredRowStyle = getComputedStyle(pronunciationRow);
                const restoredAlignment = Math.abs(title.getBoundingClientRect().left - reading.getBoundingClientRect().left) <= 1;
                const historyStateCleared = !header.classList.contains('detail-history-visible')
                  && getComputedStyle(backButton).display === 'none'
                  && parseFloat(restoredRowStyle.paddingLeft || '0') === 0
                  && String(app.currentDetailWordId) === String(sourceId);
                return {historyAligned, historyStateApplied, restoredAlignment, historyStateCleared};
            """)
            self.assert_true(
                bool(detail_history_pronunciation_alignment and all(detail_history_pronunciation_alignment.values())),
                f"[{lang_name}] 浏览器详情弹窗排版-有返回箭头时发音与词条左对齐且返回后恢复",
                f"详情弹窗显示返回箭头时读音未随词条缩进，或返回后未恢复常规对齐: {detail_history_pronunciation_alignment}",
            )

            detail_modal_scroll_reset = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                const app = window.app;
                const modal = document.getElementById('detailModal');
                const sheet = modal?.querySelector('.detail-sheet');
                const body = modal?.querySelector('.detail-body');
                const summary = modal?.querySelector('.detail-summary');
                const scroller = modal?.querySelector('.detail-scroll-content');
                const meaning = document.getElementById('detailMeaning');
                const tags = document.getElementById('detailTags');
                const examples = document.getElementById('detailExamplesList');
                const wordId = app?.currentDetailWordId;
                if (!app || !modal || !sheet || !body || !summary || !scroller || !meaning || !tags || !examples || !wordId) { done(null); return; }
                const scrollProbe = document.createElement('div');
                scrollProbe.style.cssText = 'height:2000px;min-height:2000px;flex:none;';
                scrollProbe.setAttribute('data-scroll-reset-probe', '');
                requestAnimationFrame(() => requestAnimationFrame(() => {
                  scroller.appendChild(scrollProbe);
                  const summaryRect = summary.getBoundingClientRect();
                  const scrollerRect = scroller.getBoundingClientRect();
                  const meaningTopBefore = meaning.getBoundingClientRect().top;
                  const tagsTopBefore = tags.getBoundingClientRect().top;
                  const examplesTopBefore = examples.getBoundingClientRect().top;
                  scroller.scrollTop = scroller.scrollHeight;
                  requestAnimationFrame(() => {
                    const reachedBottom = scroller.scrollTop > 0;
                    const fixedMetadataStable = Math.abs(meaning.getBoundingClientRect().top - meaningTopBefore) <= 1
                      && Math.abs(tags.getBoundingClientRect().top - tagsTopBefore) <= 1;
                    const examplesMoved = examples.getBoundingClientRect().top < examplesTopBefore - 1;
                    const startsAfterSummary = scrollerRect.top >= summaryRect.bottom - 1
                      && scrollerRect.top <= summaryRect.bottom + 12;
                    const onlyInnerScroller = body.scrollTop === 0
                      && getComputedStyle(body).overflowY === 'hidden'
                      && getComputedStyle(sheet).overflowY === 'hidden'
                      && getComputedStyle(scroller).overflowY === 'auto';
                    app.closeDetailModal();
                    app.showDetailModal(wordId);
                    requestAnimationFrame(() => requestAnimationFrame(() => {
                      const result = {
                        reachedBottom,
                        fixedMetadataStable,
                        examplesMoved,
                        startsAfterSummary,
                        onlyInnerScroller,
                        reopenedAtTop: scroller.scrollTop === 0,
                        stillOpen: modal.classList.contains('active')
                      };
                      scrollProbe.remove();
                      done(result);
                    }));
                  });
                }));
            """)
            self.assert_true(
                bool(detail_modal_scroll_reset and all(detail_modal_scroll_reset.values())),
                f"[{lang_name}] 浏览器详情弹窗-滚到底部后重新打开自动回到顶部",
                f"详情弹窗重新打开仍沿用旧滚动位置: {detail_modal_scroll_reset}",
            )

            detail_header_status_toggle = driver.execute_script("""
                const app = window.app;
                const wordId = app.currentDetailWordId;
                const word = app.words.find(item => String(item.id) === String(wordId));
                const button = document.getElementById('detailMasteredBtn');
                const rating = document.getElementById('detailRating');
                if (!word || !button || !rating) return null;
                const originalMastered = Boolean(word.mastered);
                const initialSynced = String(button.dataset.masteredWordId) === String(word.id)
                  && button.getAttribute('aria-pressed') === (originalMastered ? 'true' : 'false')
                  && button.textContent.trim() === (originalMastered ? '✅ 已掌握' : '🔄 学习中');
                const positionedBeforeRating = button.nextElementSibling === rating;
                button.click();
                const toggledMastered = !originalMastered;
                const toggledInMemory = Boolean(word.mastered) === toggledMastered;
                const toggledInHeader = button.getAttribute('aria-pressed') === (toggledMastered ? 'true' : 'false')
                  && button.textContent.trim() === (toggledMastered ? '✅ 已掌握' : '🔄 学习中')
                  && button.classList.contains(toggledMastered ? 'status-mastered' : 'status-learning');
                const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(item => String(item.id) === String(word.id));
                const persisted = Boolean(storedWord?.mastered) === toggledMastered;
                button.click();
                const restored = Boolean(word.mastered) === originalMastered
                  && button.getAttribute('aria-pressed') === (originalMastered ? 'true' : 'false');
                return { initialSynced, positionedBeforeRating, toggledInMemory, toggledInHeader, persisted, restored };
            """)
            self.assert_true(
                bool(detail_header_status_toggle and all(detail_header_status_toggle.values())),
                f"[{lang_name}] 浏览器详情弹窗-星级左侧状态 Label 可点击切换并持久化同步",
                f"详情标题栏状态切换失败: {detail_header_status_toggle}",
            )

            detail_rating_tag_preservation = driver.execute_script("""
                const app = window.app;
                const wordId = app.currentDetailWordId;
                const wordIndex = app.words.findIndex(item => String(item.id) === String(wordId));
                const ratingWidget = document.querySelector('#detailRating .star-rating');
                if (wordIndex < 0 || !ratingWidget) return null;
                const originalWord = JSON.parse(JSON.stringify(app.words[wordIndex]));
                const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                const word = app.words[wordIndex];
                const expectedTags = ['星级保留测试'];
                word.tags = [...expectedTags];
                word.rating = 2;
                app.refreshWordFingerprints();
                app.showDetailModal(word.id, true);
                const activeRatingWidget = document.querySelector('#detailRating .star-rating');
                const beforeTagTexts = Array.from(document.querySelectorAll('#detailTags .tag-badge')).map(tag => tag.childNodes[0]?.textContent?.trim());
                const rect = activeRatingWidget.getBoundingClientRect();
                const clientX = rect.left + rect.width * 0.7;
                activeRatingWidget.dispatchEvent(new PointerEvent('pointerdown', {
                  bubbles: true, pointerId: 93, button: 0, buttons: 1,
                  clientX, clientY: rect.top + rect.height / 2
                }));
                // 模拟星级手势期间由失焦/局部刷新造成的旁路覆盖，结束时必须用按下瞬间的 Tag 快照恢复。
                word.tags = [];
                activeRatingWidget.dispatchEvent(new PointerEvent('pointerup', {
                  bubbles: true, pointerId: 93, button: 0, buttons: 0,
                  clientX, clientY: rect.top + rect.height / 2
                }));
                const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(item => String(item.id) === String(word.id));
                const afterTagTexts = Array.from(document.querySelectorAll('#detailTags .tag-badge')).map(tag => tag.childNodes[0]?.textContent?.trim());
                const memoryTagsPreserved = JSON.stringify(word.tags) === JSON.stringify(expectedTags);
                const storedTagsPreserved = JSON.stringify(storedWord?.tags) === JSON.stringify(expectedTags);
                const detailTagsPreserved = expectedTags.every(tag => afterTagTexts.includes(`#${tag}`));
                const tagsVisibleBeforeRating = expectedTags.every(tag => beforeTagTexts.includes(`#${tag}`));
                const ratingChanged = app.normalizeRating(word.rating) === 4;

                app.words[wordIndex] = originalWord;
                app.savePendingCloudChanges(originalPending);
                app.persistSyncedData();
                app.showDetailModal(originalWord.id, true);
                return {tagsVisibleBeforeRating, memoryTagsPreserved, storedTagsPreserved, detailTagsPreserved, ratingChanged};
            """)
            self.assert_true(
                bool(detail_rating_tag_preservation and all(detail_rating_tag_preservation.values())),
                f"[{lang_name}] 浏览器详情弹窗-调整星级后原有 Tag 保持显示并持久化",
                f"详情星级调整导致 Tag 丢失: {detail_rating_tag_preservation}",
            )

            save_data_deferred_feedback_runtime = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  if (!app) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const originalWordsJson = JSON.stringify(app.words);
                  const originalStorage = localStorage.getItem(app.STORAGE_KEY);
                  const originalPendingStorage = localStorage.getItem(app.PENDING_CLOUD_KEY);
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                  const originalShowToast = app.showToast;
                  const toastMessages = [];
                  let result = null;
                  try {
                    app.showToast = message => toastMessages.push(String(message || ''));
                    storagePrototype.setItem = function(key, value) {
                      if (String(key) === String(app.PENDING_CLOUD_KEY)) {
                        throw new DOMException('模拟仅待上传队列 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };

                    // 通用 saveData 默认仍会报告失败，但必须先等本次 IndexedDB 快照给出最终结论。
                    app.savePendingCloudChanges(originalPending);
                    const defaultReturnedFallback = app.saveData() === false;
                    const defaultDidNotReportSynchronously = toastMessages.filter(message => message.includes('保存失败')).length === 0;
                    const defaultFallbackSucceeded = await Promise.resolve(app._lastSaveDataFailureFeedbackPromise) === true;
                    const defaultSuccessNoFailure = toastMessages.filter(message => message.includes('保存失败')).length === 0;
                    const defaultOnlyPendingVolatile = SafeStorage.hasVolatileValue(app.PENDING_CLOUD_KEY)
                      && !SafeStorage.hasVolatileValue(app.STORAGE_KEY);
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const indexedDbSnapshotComplete = JSON.stringify(durableSnapshot?.words || []) === JSON.stringify(app.words || [])
                      && JSON.stringify(durableSnapshot?.pendingCloudChanges || {}) === JSON.stringify(app.getPendingCloudChanges());

                    toastMessages.length = 0;
                    app.queueDurableSnapshot = () => Promise.resolve(false);
                    const defaultDoubleReturnedFallback = app.saveData() === false;
                    const defaultDoubleRejected = await Promise.resolve(app._lastSaveDataFailureFeedbackPromise) === false;
                    const defaultFailureMessage = '⚠️ 保存失败：浏览器未能持久保存，请保留当前窗口并重试';
                    const defaultDoubleFailureReportedOnce = toastMessages.filter(message => message === defaultFailureMessage).length === 1;

                    result = {
                      defaultReturnedFallback,
                      defaultDidNotReportSynchronously,
                      defaultFallbackSucceeded,
                      defaultSuccessNoFailure,
                      defaultOnlyPendingVolatile,
                      indexedDbSnapshotComplete,
                      defaultDoubleReturnedFallback,
                      defaultDoubleRejected,
                      defaultDoubleFailureReportedOnce,
                    };
                  } catch (error) {
                    result = {error: String(error && (error.stack || error.message) || error)};
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    app.showToast = originalShowToast;
                    app.words = JSON.parse(originalWordsJson);
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    if (originalPendingStorage === null) SafeStorage.removeItem(app.PENDING_CLOUD_KEY);
                    else SafeStorage.setItem(app.PENDING_CLOUD_KEY, originalPendingStorage);
                    app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.updateStats();
                  }
                  done(result);
                })();
            """)
            self.assert_true(
                bool(save_data_deferred_feedback_runtime
                     and not save_data_deferred_feedback_runtime.get('error')
                     and all(save_data_deferred_feedback_runtime.values())),
                f"[{lang_name}] 浏览器通用保存-saveData 延迟反馈且双层失败只提示一次",
                f"通用 saveData 失败反馈耐久回归异常: {save_data_deferred_feedback_runtime}",
            )

            example_pair_edit_lifecycle = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                const app = window.app;
                const targetWord = app.words.find(word => app.getParsedExamples(word).length >= 2);
                if (!targetWord) return null;
                const currentId = targetWord.id;
                if (String(app.currentDetailWordId) !== String(currentId)) {
                  app.showDetailModal(currentId, true);
                }
                const wordIndex = app.words.findIndex(word => String(word.id) === String(currentId));
                if (wordIndex < 0) return null;
                const originalWord = JSON.parse(JSON.stringify(app.words[wordIndex]));
                const originalTags = JSON.stringify(originalWord.tags || []);
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex
                };
                const expectedPairs = app.getParsedExamples(app.words[wordIndex]);
                const detailModal = document.getElementById('detailModal');
                const detailHistoryBefore = JSON.stringify(app.detailModalHistory || []);
                document.getElementById('detailEditBtn')?.click();
                const modal = document.getElementById('wordModal');
                const rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const editModalOpened = modal?.classList.contains('active') === true;
                const detailHiddenWhileEditing = detailModal?.classList.contains('active') === false;
                const returnContextCaptured = String(app.wordModalReturnContext?.wordId) === String(currentId);
                const sharedControlsVisible = ['addWordPartOfSpeechGroup', 'addWordTagsGroup', 'addWordRatingGroup', 'addWordMasteredGroup', 'addWordSimilarGroup'].every(id => {
                  const element = document.getElementById(id);
                  return !!element && getComputedStyle(element).display !== 'none';
                });
                const sharedValuesLoaded = JSON.stringify(app.editingModalTags) === JSON.stringify(originalWord.tags || [])
                  && document.getElementById('inputPartOfSpeech')?.value === String(originalWord.partOfSpeech || '')
                  && app.editingModalRating === app.normalizeRating(originalWord.rating)
                  && app.editingModalMastered === Boolean(originalWord.mastered)
                  && JSON.stringify(app.editingModalSimilarWordIds) === JSON.stringify(app.getSimilarWords(app.words[wordIndex]).map(word => String(word.id)));
                const allExistingRowsLoaded = rows.length === expectedPairs.length;
                const existingPairsLoaded = expectedPairs.every((pair, index) =>
                  rows[index]?.querySelector('.example-source-input')?.value === pair.example &&
                  rows[index]?.querySelector('.example-translation-input')?.value === pair.trans
                );

                document.getElementById('closeModalBtn')?.click();
                const cancelReturnedToDetail = modal?.classList.contains('active') === false
                  && detailModal?.classList.contains('active') === true
                  && String(app.currentDetailWordId) === String(currentId)
                  && JSON.stringify(app.detailModalHistory || []) === detailHistoryBefore;
                document.getElementById('detailEditBtn')?.click();
                const reopenedFromDetail = modal?.classList.contains('active') === true
                  && detailModal?.classList.contains('active') === false
                  && String(app.wordModalReturnContext?.wordId) === String(currentId);

                let activeRows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const beforeIncompleteSave = JSON.stringify(app.words[wordIndex].examples);
                const missingTranslation = activeRows[1]?.querySelector('.example-translation-input');
                if (missingTranslation) missingTranslation.value = '';
                document.getElementById('saveWordBtn')?.click();
                await new Promise(resolve => setTimeout(resolve, 0));
                const allowsSingleSidedManualExample = app.RESOURCE_LANGUAGE === 'work';
                let incompletePolicySatisfied = false;
                if (allowsSingleSidedManualExample) {
                  const partialPairs = app.getParsedExamples(app.words[wordIndex]);
                  incompletePolicySatisfied = partialPairs.length === expectedPairs.length
                    && partialPairs[1]?.example === expectedPairs[1]?.example
                    && partialPairs[1]?.trans === ''
                    && modal?.classList.contains('active') === false
                    && detailModal?.classList.contains('active') === true;
                  document.getElementById('detailEditBtn')?.click();
                } else {
                  incompletePolicySatisfied = JSON.stringify(app.words[wordIndex].examples) === beforeIncompleteSave
                    && modal?.classList.contains('active') === true
                    && detailModal?.classList.contains('active') === false;
                }

                app.addExamplePairRow();
                activeRows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const editedPairCount = expectedPairs.length + 1;
                const appendedRowAdded = activeRows.length === editedPairCount
                  && activeRows[editedPairCount - 1].querySelector('.example-pair-remove-btn')?.disabled === false;
                activeRows.forEach((row, index) => {
                  const source = row.querySelector('.example-source-input');
                  const translation = row.querySelector('.example-translation-input');
                  if (source) source.value = `编辑原句 ${index + 1}`;
                  if (translation) translation.value = `编辑译文 ${index + 1}`;
                });
                const storagePrototype = Object.getPrototypeOf(localStorage);
                const originalSetItem = storagePrototype.setItem;
                const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                let failedSaveKeptDraft = false;
                let failedSaveReported = false;
                try {
                  app.queueDurableSnapshot = () => null;
                  storagePrototype.setItem = function(key, value) {
                    if (key === app.STORAGE_KEY || key === app.PENDING_CLOUD_KEY) {
                      throw new DOMException('模拟持久存储失败', 'QuotaExceededError');
                    }
                    return originalSetItem.call(this, key, value);
                  };
                  document.getElementById('saveWordBtn')?.click();
                  await new Promise(resolve => setTimeout(resolve, 0));
                  failedSaveKeptDraft = modal?.classList.contains('active') === true
                    && activeRows.every((row, index) => row.querySelector('.example-source-input')?.value === `编辑原句 ${index + 1}`);
                  failedSaveReported = document.getElementById('toast')?.textContent.includes('保存失败') === true;
                } finally {
                  storagePrototype.setItem = originalSetItem;
                  app.queueDurableSnapshot = originalQueueDurableSnapshot;
                }
                document.getElementById('saveWordBtn')?.click();
                await new Promise(resolve => setTimeout(resolve, 0));
                const savedWord = app.words[wordIndex];
                const parsedAfterSave = app.getParsedExamples(savedWord);
                const structuredSaved = parsedAfterSave.length === editedPairCount && parsedAfterSave.every((pair, index) =>
                  pair.example === `编辑原句 ${index + 1}` && pair.trans === `编辑译文 ${index + 1}`
                );
                const tagsPreserved = JSON.stringify(savedWord.tags || []) === originalTags;
                const expectedLegacyExamples = Array.from({length: editedPairCount}, (_, index) => `编辑原句 ${index + 1}`).join('|');
                const expectedLegacyTranslations = Array.from({length: editedPairCount}, (_, index) => `编辑译文 ${index + 1}`).join('|');
                const legacySaved = savedWord.example.split(String.fromCharCode(10)).join('|') === expectedLegacyExamples &&
                  savedWord.exampleTrans.split(String.fromCharCode(10)).join('|') === expectedLegacyTranslations;
                const modalClosedAfterSave = modal?.classList.contains('active') === false;
                const saveReturnedToDetail = detailModal?.classList.contains('active') === true
                  && String(app.currentDetailWordId) === String(savedWord.id)
                  && document.getElementById('detailWord')?.textContent === savedWord.word
                  && JSON.stringify(app.detailModalHistory || []) === detailHistoryBefore;
                const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(savedWord.id));
                const persisted = storedWord?.examples?.length === editedPairCount && storedWord.example === savedWord.example && storedWord.exampleTrans === savedWord.exampleTrans;
                const userEditProtected = Number(savedWord.userEditedAt || 0) > 0;

                app.currentFilter = 'all';
                app.searchQuery = String(savedWord.word || '').toLowerCase();
                app.currentPage = 1;
                app.renderWordList();
                const savedCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(savedWord.id));
                const listPreviewUpdated = savedCard?.querySelector('.ex-preview-text')?.textContent === '编辑原句 1' &&
                  savedCard?.querySelector('.ex-preview-trans')?.textContent === '编辑译文 1';

                app.showDetailModal(savedWord.id);
                const detailShowsAllPairs = document.querySelectorAll('#detailExamplesList .detail-example-item').length === editedPairCount &&
                  document.querySelector('#detailExamplesList .detail-example-text')?.textContent === '编辑原句 1';
                app.reviewList = [savedWord];
                app.currentReviewIndex = 0;
                app.renderCurrentCard();
                const reviewShowsAllPairs = document.querySelectorAll('#cardBackExampleBlock .word-example-item').length === editedPairCount &&
                  document.querySelector('#cardBackExampleBlock .word-example')?.textContent === '编辑原句 1';

                app.words[wordIndex] = originalWord;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.saveData();
                app.renderWordList();
                app.closeDetailModal();
                return {
                  editModalOpened, detailHiddenWhileEditing, returnContextCaptured, cancelReturnedToDetail,
                  reopenedFromDetail, sharedControlsVisible, sharedValuesLoaded, allExistingRowsLoaded, existingPairsLoaded, incompletePolicySatisfied,
                  appendedRowAdded, failedSaveKeptDraft, failedSaveReported, structuredSaved, tagsPreserved, legacySaved,
                  userEditProtected, modalClosedAfterSave, persisted,
                  saveReturnedToDetail, listPreviewUpdated, detailShowsAllPairs, reviewShowsAllPairs
                };
                })().then(done).catch(error => done({error: String(error)}));
            """)
            self.assert_true(
                bool(example_pair_edit_lifecycle and all(example_pair_edit_lifecycle.values())),
                f"[{lang_name}] 浏览器编辑弹窗-无限例句全量回填、追加、校验、持久化及各视图展示",
                f"编辑弹窗动态双栏例句全流程失败: {example_pair_edit_lifecycle}",
            )

            example_drag_sort_lifecycle = driver.execute_script("""
                const app = window.app;
                const wordIndex = app.words.findIndex(word => app.getParsedExamples(word).length >= 3);
                if (wordIndex < 0) return null;
                const originalWord = JSON.parse(JSON.stringify(app.words[wordIndex]));
                const originalPairs = app.getParsedExamples(originalWord);
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex
                };
                const targetId = app.words[wordIndex].id;
                const pressArrow = (handle, key) => {
                  if (!handle) return false;
                  handle.dispatchEvent(new KeyboardEvent('keydown', {key, bubbles: true, cancelable: true}));
                  return true;
                };

                app.showDetailModal(targetId);
                let detailItems = Array.from(document.querySelectorAll('#detailExamplesList .detail-example-item'));
                const detailHandlesComplete = detailItems.length === originalPairs.length
                  && detailItems.every(item => item.querySelector('.example-drag-handle'));
                const detailMoved = pressArrow(detailItems[0]?.querySelector('.example-drag-handle'), 'ArrowDown');
                const detailPairs = app.getParsedExamples(app.words[wordIndex]);
                const detailOrderSaved = detailMoved
                  && detailPairs[0]?.example === originalPairs[1]?.example
                  && detailPairs[1]?.example === originalPairs[0]?.example
                  && JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(targetId))?.examples?.[0]?.example === originalPairs[1]?.example;
                detailItems = Array.from(document.querySelectorAll('#detailExamplesList .detail-example-item'));
                const detailRenumbered = detailItems.every((item, index) =>
                  item.dataset.exampleIndex === String(index)
                  && item.querySelector('.detail-example-num')?.textContent === `例句 ${index + 1}`
                );

                document.getElementById('detailEditBtn')?.click();
                let editorRows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const editorHandlesComplete = editorRows.length === originalPairs.length
                  && editorRows.every(row => row.querySelector('.example-drag-handle'));
                const storedBeforeEditorMove = app.getParsedExamples(app.words[wordIndex])[0]?.example;
                const editorMoved = pressArrow(editorRows[0]?.querySelector('.example-drag-handle'), 'ArrowDown');
                editorRows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const editorDomReordered = editorMoved
                  && editorRows[0]?.querySelector('.example-source-input')?.value === originalPairs[0]?.example
                  && editorRows.every((row, index) => row.dataset.exampleIndex === String(index));
                const editorDeferredPersistence = app.getParsedExamples(app.words[wordIndex])[0]?.example === storedBeforeEditorMove;
                document.getElementById('saveWordBtn')?.click();
                const editorOrderSaved = app.getParsedExamples(app.words[wordIndex])[0]?.example === originalPairs[0]?.example
                  && JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(targetId))?.examples?.[0]?.example === originalPairs[0]?.example;

                app.closeDetailModal();
                app.reviewList = [app.words[wordIndex]];
                app.currentReviewIndex = 0;
                app.renderCurrentCard();
                let reviewItems = Array.from(document.querySelectorAll('#cardBackExampleBlock .word-example-item'));
                const reviewHandlesComplete = reviewItems.length === originalPairs.length
                  && reviewItems.every(item => item.querySelector('.example-drag-handle'));
                const reviewMoved = pressArrow(reviewItems[0]?.querySelector('.example-drag-handle'), 'ArrowDown');
                const reviewPairs = app.getParsedExamples(app.words[wordIndex]);
                reviewItems = Array.from(document.querySelectorAll('#cardBackExampleBlock .word-example-item'));
                const reviewOrderSaved = reviewMoved
                  && reviewPairs[0]?.example === originalPairs[1]?.example
                  && reviewItems[0]?.querySelector('.word-example')?.textContent === originalPairs[1]?.example
                  && JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(targetId))?.examples?.[0]?.example === originalPairs[1]?.example;

                app.words[wordIndex] = originalWord;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.saveData();
                app.renderWordList();
                app.closeWordModal();
                app.closeDetailModal();
                return {
                  detailHandlesComplete, detailOrderSaved, detailRenumbered,
                  editorHandlesComplete, editorDomReordered, editorDeferredPersistence, editorOrderSaved,
                  reviewHandlesComplete, reviewOrderSaved
                };
            """)
            self.assert_true(
                bool(example_drag_sort_lifecycle and all(example_drag_sort_lifecycle.values())),
                f"[{lang_name}] 浏览器例句排序-详情/复习即时持久化且编辑区保存后持久化",
                f"例句拖动排序三视图全流程失败: {example_drag_sort_lifecycle}",
            )

            zero_example_save_lifecycle = driver.execute_script("""
                const app = window.app;
                const wordIndex = app.words.findIndex(word => app.getParsedExamples(word).length >= 3);
                if (wordIndex < 0) return null;
                const originalWord = JSON.parse(JSON.stringify(app.words[wordIndex]));
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex
                };
                const targetId = app.words[wordIndex].id;
                app.showDetailModal(targetId);
                document.getElementById('detailEditBtn')?.click();
                let rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const everyExistingRowRemovable = rows.length >= 3
                  && rows.every(row => row.querySelector('.example-pair-remove-btn')?.disabled === false);
                while (rows.length > 0) {
                  const removeButton = rows[rows.length - 1].querySelector('.example-pair-remove-btn');
                  if (!removeButton || !app.removeExamplePairRow(removeButton)) break;
                  rows = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                }
                const deletedAllRows = rows.length === 0;
                document.getElementById('saveWordBtn')?.click();
                const savedWord = app.words[wordIndex];
                const zeroExamplesSaved = Array.isArray(savedWord.examples)
                  && savedWord.examples.length === 0
                  && savedWord.example === ''
                  && savedWord.exampleTrans === '';
                const detailShowsEmptyState = document.querySelectorAll('#detailExamplesList .detail-example-item').length === 0
                  && document.getElementById('detailExamplesList')?.textContent.includes('暂无例句');
                const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(targetId));
                const zeroExamplesPersisted = Array.isArray(storedWord?.examples)
                  && storedWord.examples.length === 0
                  && storedWord.example === ''
                  && storedWord.exampleTrans === '';

                app.words[wordIndex] = originalWord;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.saveData();
                app.renderWordList();
                app.closeWordModal();
                app.closeDetailModal();
                return {everyExistingRowRemovable, deletedAllRows, zeroExamplesSaved, detailShowsEmptyState, zeroExamplesPersisted};
            """)
            self.assert_true(
                bool(zero_example_save_lifecycle and all(zero_example_save_lifecycle.values())),
                f"[{lang_name}] 浏览器例句删除-任意行可删除至零条并完整持久化",
                f"解除最低三条例句限制全流程失败: {zero_example_save_lifecycle}",
            )

            example_ocr_draft_lifecycle = driver.execute_script("""
                const app = window.app;
                const storageBefore = localStorage.getItem(app.STORAGE_KEY);
                const wordCountBefore = app.words.length;
                app.openWordModal();
                const ocrButton = document.getElementById('exampleImageOcrBtn');
                const ocrInput = document.getElementById('exampleImageOcrInput');
                const ocrStatus = document.getElementById('exampleImageOcrStatus');
                const expectedLanguages = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                  ? ['kor', 'chi_sim']
                  : (app.RESOURCE_LANGUAGE === 'en' ? ['eng', 'chi_sim'] : ['jpn', 'chi_sim']);
                const firstText = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                  ? `목이 칼칼할 때는 따뜻한 물에 꿀을 타서 마시는 게 직방이야.\n嗓子发干发痒时，喝点加了蜂蜜的温水最管用。\n스트레스가 쌓이면 한 시간쯤 걷는 게 나한테는 직방이더라.\n压力一大，走上一个小时对我来说最有效。\n앱을 다시 설치했더니 오류가 직방으로 해결됐어.\n重新安装应用后，问题一下就解决了。`
                  : (app.RESOURCE_LANGUAGE === 'en'
                    ? `Warm honey water works well when my throat feels dry.\n嗓子发干时，温热的蜂蜜水很管用。\nReinstalling the app fixed the error immediately.\n重新安装应用后，错误很快就解决了。`
                    : `喉がいがらっぽい時は、温かい蜂蜜湯が一番効く。\n嗓子发干发痒时，温热的蜂蜜水最有效。\nアプリを入れ直したら、エラーがすぐに直った。\n重新安装应用后，错误很快就解决了。`);
                const secondText = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                  ? `이 방법이 통증 완화에 직방이다.\n这个方法缓解疼痛特别有效。`
                  : (app.RESOURCE_LANGUAGE === 'en'
                    ? `This method is effective for relieving pain.\n这个方法缓解疼痛很有效。`
                    : `この方法は痛みを和らげるのに効果てきめんだ。\n这个方法缓解疼痛很有效。`);
                const expectedFirstCount = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE) ? 3 : 2;
                const parsedFirst = app.parseExampleOcrText(firstText);
                const mergedText = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                  ? `연인한테 돈을 계속 받아 쓰면서 등골을 빼먹는 건 너무하잖아. 一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。`
                  : (app.RESOURCE_LANGUAGE === 'en'
                    ? `It is wrong to keep taking money from your partner. 一直向恋人要钱花，这样做太过分了。`
                    : `恋人からずっとお金をもらって、相手を食い物にするなんてひどすぎるよ。 一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。`);
                const parsedMerged = app.parseExampleOcrText(mergedText);
                const expectedMergedSource = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                  ? '연인한테 돈을 계속 받아 쓰면서 등골을 빼먹는 건 너무하잖아.'
                  : (app.RESOURCE_LANGUAGE === 'en'
                    ? 'It is wrong to keep taking money from your partner.'
                    : '恋人からずっとお金をもらって、相手を食い物にするなんてひどすぎるよ。');
                const expectedMergedTranslation = app.RESOURCE_LANGUAGE === 'en'
                  ? '一直向恋人要钱花，这样做太过分了。'
                  : '一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。';
                const mergedUserReportRecovered = parsedMerged.length === 1
                  && parsedMerged[0]?.example === expectedMergedSource
                  && parsedMerged[0]?.trans === expectedMergedTranslation;
                const partialRow = app.addExamplePairRow(null, false);
                partialRow.querySelector('.example-source-input').value = '用户已经输入的原句';
                partialRow.querySelector('.example-translation-input').value = '';
                const emptyRow = app.addExamplePairRow(null, false);
                const firstFilled = app.fillExampleOcrPairs(parsedFirst);
                const rowsAfterFirst = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const partialPreserved = partialRow.querySelector('.example-source-input').value === '用户已经输入的原句'
                  && partialRow.querySelector('.example-translation-input').value === '';
                const emptyRowUsedFirst = emptyRow.querySelector('.example-source-input').value === parsedFirst[0]?.example
                  && emptyRow.querySelector('.example-translation-input').value === parsedFirst[0]?.trans;
                const firstOrderPreserved = parsedFirst.every((pair, index) => {
                  const row = rowsAfterFirst[index + 1];
                  return row?.querySelector('.example-source-input')?.value === pair.example
                    && row?.querySelector('.example-translation-input')?.value === pair.trans;
                });
                const parsedSecond = app.parseExampleOcrText(secondText);
                const secondFilled = app.fillExampleOcrPairs(parsedSecond);
                const rowsAfterSecond = Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row'));
                const lastRow = rowsAfterSecond[rowsAfterSecond.length - 1];
                const splitBatchAppended = lastRow?.querySelector('.example-source-input')?.value === parsedSecond[0]?.example
                  && lastRow?.querySelector('.example-translation-input')?.value === parsedSecond[0]?.trans;
                const incompleteRejected = app.fillExampleOcrPairs([{example:'只有原句', trans:''}]) === 0
                  && rowsAfterSecond.length === document.querySelectorAll('#examplePairsEditor .example-pair-row').length;
                const validFilesAccepted = app.validateExampleOcrFiles([
                  {name:'01.png', type:'image/png', size:1024},
                  {name:'02.webp', type:'image/webp', size:2048}
                ]).files.length === 2;
                const invalidFileRejected = Boolean(app.validateExampleOcrFiles([
                  {name:'bad.txt', type:'text/plain', size:12}
                ]).error);
                const oversizedFileRejected = Boolean(app.validateExampleOcrFiles([
                  {name:'large.jpg', type:'image/jpeg', size:app.EXAMPLE_OCR_MAX_FILE_SIZE + 1}
                ]).error);
                const tooManyFilesRejected = Boolean(app.validateExampleOcrFiles(
                  Array.from({length: app.EXAMPLE_OCR_MAX_FILES + 1}, (_, index) => ({name:`${index}.png`, type:'image/png', size:1}))
                ).error);
                app.setExampleOcrBusy(true);
                const busyGuardsSave = ocrButton?.disabled === true && document.getElementById('saveWordBtn')?.disabled === true;
                app.setExampleOcrBusy(false);
                const draftOnly = app.words.length === wordCountBefore && localStorage.getItem(app.STORAGE_KEY) === storageBefore;
                const controlsComplete = Boolean(ocrButton && ocrInput?.multiple && ocrStatus)
                  && JSON.stringify(app.EXAMPLE_OCR_LANGUAGES) === JSON.stringify(expectedLanguages);
                app.closeWordModal();
                return {
                  controlsComplete,
                  parserCountCorrect: parsedFirst.length === expectedFirstCount && parsedSecond.length === 1,
                  mergedUserReportRecovered,
                  firstFilledCorrect: firstFilled === expectedFirstCount,
                  partialPreserved,
                  emptyRowUsedFirst,
                  firstOrderPreserved,
                  splitBatchAppended: secondFilled === 1 && splitBatchAppended,
                  incompleteRejected,
                  validFilesAccepted,
                  invalidFileRejected,
                  oversizedFileRejected,
                  tooManyFilesRejected,
                  busyGuardsSave,
                  draftOnly
                };
            """)
            self.assert_true(
                bool(example_ocr_draft_lifecycle and all(example_ocr_draft_lifecycle.values())),
                f"[{lang_name}] 浏览器例句截图 OCR-解析顺序、空行优先、非空保护、分批追加与草稿隔离",
                f"例句截图 OCR 草稿全流程失败: {example_ocr_draft_lifecycle}",
            )
            self.assert_true(
                bool(example_ocr_draft_lifecycle and example_ocr_draft_lifecycle.get("mergedUserReportRecovered")),
                f"[{lang_name}] 浏览器例句截图 OCR-用户反馈的两行合并结果可恢复为完整外文原句与中文翻译",
                f"用户反馈的 OCR 合并行未正确恢复: {example_ocr_draft_lifecycle}",
            )

            example_ocr_low_resolution_fallback = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const originalLoader = app.loadExampleOcrLibrary;
                  const originalPrepare = app.prepareExampleOcrImage;
                  app.openWordModal();
                  let inputFile = null;
                  let preparedSource = null;
                  const recognizedSources = [];
                  let capturedParameters = null;
                  let terminated = false;
                  try {
                    const canvas = document.createElement('canvas');
                    canvas.width = 120;
                    canvas.height = 40;
                    const context = canvas.getContext('2d');
                    context.fillStyle = '#fff';
                    context.fillRect(0, 0, canvas.width, canvas.height);
                    context.fillStyle = '#000';
                    context.font = '12px sans-serif';
                    context.fillText('OCR test', 4, 22);
                    const smallBlob = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
                    const enlargedBlob = await originalPrepare.call(app, smallBlob);
                    const enlargedBitmap = await createImageBitmap(enlargedBlob);
                    const lowResolutionUpscaled = enlargedBlob !== smallBlob
                      && enlargedBitmap.width > canvas.width
                      && enlargedBitmap.height > canvas.height
                      && Math.max(enlargedBitmap.width, enlargedBitmap.height) <= 3000;
                    const contrastBlob = await app.createExampleOcrImageVariant(enlargedBlob, 'contrast');
                    const binaryBlob = await app.createExampleOcrImageVariant(enlargedBlob, 'binary');
                    const contrastBitmap = await createImageBitmap(contrastBlob);
                    const binaryBitmap = await createImageBitmap(binaryBlob);
                    const imageVariantsKeepDimensions = contrastBlob instanceof Blob
                      && binaryBlob instanceof Blob
                      && contrastBitmap.width === enlargedBitmap.width
                      && contrastBitmap.height === enlargedBitmap.height
                      && binaryBitmap.width === enlargedBitmap.width
                      && binaryBitmap.height === enlargedBitmap.height;
                    contrastBitmap.close();
                    binaryBitmap.close();
                    enlargedBitmap.close();

                    const lineCanvas = document.createElement('canvas');
                    lineCanvas.width = 600;
                    lineCanvas.height = 240;
                    const lineContext = lineCanvas.getContext('2d');
                    lineContext.fillStyle = '#fff';
                    lineContext.fillRect(0, 0, lineCanvas.width, lineCanvas.height);
                    lineContext.fillStyle = '#111';
                    [12, 42, 82, 112, 162, 192].forEach((top, index) => {
                      lineContext.fillRect(10, top, 280 + index * 20, 12);
                    });
                    const sixLineBlob = await new Promise(resolve => lineCanvas.toBlob(resolve, 'image/png'));
                    const pixelLines = await app.detectExampleOcrPixelTextLines(sixLineBlob, 6);
                    const pixelProjectionFindsSixFullWidthLines = pixelLines.width === 600
                      && pixelLines.height === 240
                      && pixelLines.lines.length === 6
                      && pixelLines.lines.every((line, index) => line.bbox.x0 === 0
                        && line.bbox.x1 === 600
                        && (index === 0 || line.bbox.y0 >= pixelLines.lines[index - 1].bbox.y1));
                    const physicalLineCrops = await app.createExampleOcrLineCropImages(
                      sixLineBlob,
                      pixelLines.lines,
                      {data:{width:600, height:240}}
                    );
                    const physicalLineBitmaps = await Promise.all(physicalLineCrops.map(crop => createImageBitmap(crop)));
                    const physicalLineCropsAreStandaloneImages = physicalLineCrops.length === 6
                      && physicalLineBitmaps.every((bitmap, index) => bitmap.width === 600
                        && bitmap.height > pixelLines.lines[index].bbox.y1 - pixelLines.lines[index].bbox.y0);
                    physicalLineBitmaps.forEach(bitmap => bitmap.close());

                    const blankCanvas = document.createElement('canvas');
                    blankCanvas.width = 640;
                    blankCanvas.height = 100;
                    const blankContext = blankCanvas.getContext('2d');
                    blankContext.fillStyle = '#fff';
                    blankContext.fillRect(0, 0, blankCanvas.width, blankCanvas.height);
                    const blankBlob = await new Promise(resolve => blankCanvas.toBlob(resolve, 'image/png'));
                    const fallbackSource = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                      ? '날씨가 썰렁해.'
                      : (app.RESOURCE_LANGUAGE === 'en' ? 'The room feels chilly.' : '部屋が寒々しい。');
                    const fallbackTranslation = '房间里冷冷清清的。';
                    const fallbackLayout = await app.getExampleOcrRefinementLayout(
                      blankBlob,
                      {data:{blocks:[{paragraphs:[{lines:[
                        {text:fallbackTranslation, bbox:{x0:30,y0:50,x1:260,y1:72}},
                        {text:fallbackSource, bbox:{x0:40,y0:10,x1:220,y1:32}}
                      ]}]}]}},
                      [{example:fallbackSource, trans:fallbackTranslation}]
                    );
                    const missingResultWidthUsesDecodedFullImage = fallbackLayout.width === 640
                      && fallbackLayout.height === 100
                      && fallbackLayout.lines.length === 2
                      && fallbackLayout.lines[0].text === fallbackSource
                      && fallbackLayout.lines[1].text === fallbackTranslation;

                    inputFile = new File(['original'], 'reported-small.png', {type:'image/png'});
                    preparedSource = new Blob(['prepared'], {type:'image/png'});
                    app.prepareExampleOcrImage = async file => file === inputFile ? preparedSource : file;
                    const fallbackText = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE)
                      ? `연인한테 돈을 계속 받아 쓰면서 등골을 빼먹는 건 너무하잖아.\n一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。`
                      : (app.RESOURCE_LANGUAGE === 'en'
                        ? `It is wrong to keep taking money from your partner.\n一直向恋人要钱花，这样做太过分了。`
                        : `恋人からずっとお金をもらって、相手を食い物にするなんてひどすぎるよ。\n一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。`);
                    const worker = {
                      setParameters: async parameters => { capturedParameters = parameters; },
                      recognize: async source => {
                        recognizedSources.push(source);
                        return {data:{text:recognizedSources.length === 1 ? '无法配对' : fallbackText}};
                      },
                      terminate: async () => { terminated = true; }
                    };
                    app.loadExampleOcrLibrary = async () => ({
                      PSM:{SINGLE_BLOCK:'6'},
                      createWorker: async () => worker
                    });
                    const handled = await app.handleExampleOcrFiles([inputFile]);
                    const firstRow = document.querySelector('#examplePairsEditor .example-pair-row');
                    const expectedFallbackTranslation = app.RESOURCE_LANGUAGE === 'en'
                      ? '一直向恋人要钱花，这样做太过分了。'
                      : '一直向恋人要钱花，简直是在榨取对方的钱财，这也太过分了吧。';
                    const fallbackInserted = firstRow?.querySelector('.example-source-input')?.value.length > 0
                      && firstRow?.querySelector('.example-translation-input')?.value === expectedFallbackTranslation;
                    done({
                      lowResolutionUpscaled,
                      imageVariantsKeepDimensions,
                      pixelProjectionFindsSixFullWidthLines,
                      physicalLineCropsAreStandaloneImages,
                      missingResultWidthUsesDecodedFullImage,
                      recognitionParametersApplied: capturedParameters?.tessedit_pageseg_mode === '6'
                        && capturedParameters?.user_defined_dpi === '300'
                        && capturedParameters?.preserve_interword_spaces === '1',
                      preparedThenOriginalRetried: recognizedSources.length === 2
                        && recognizedSources[0] === preparedSource
                        && recognizedSources[1] === inputFile,
                      fallbackInserted: handled === true && fallbackInserted,
                      workerTerminated: terminated === true
                    });
                  } catch (error) {
                    done({error:String(error?.message || error)});
                  } finally {
                    app.loadExampleOcrLibrary = originalLoader;
                    app.prepareExampleOcrImage = originalPrepare;
                    app.closeWordModal();
                  }
                })();
            """)
            self.assert_true(
                bool(
                    example_ocr_low_resolution_fallback
                    and not example_ocr_low_resolution_fallback.get("error")
                    and all(value is True for value in example_ocr_low_resolution_fallback.values())
                ),
                f"[{lang_name}] 浏览器例句截图 OCR-小图放大、图像变体、识别参数、原图重试与 Worker 释放",
                f"低分辨率截图恢复流程失败: {example_ocr_low_resolution_fallback}",
            )

            example_ocr_single_language_refinement = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const isKr = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE);
                  const isEn = app.RESOURCE_LANGUAGE === 'en';
                  const sourceOne = isKr
                    ? '친구한테 계속 얹혀살 수는 없어서 일자리를 알아보기 시작했어.'
                    : (isEn ? 'I cannot keep relying on my friend, so I started looking for work.' : '友達にずっと頼って暮らすわけにはいかないから、仕事を探し始めた。');
                  const wrongSourceOne = isKr
                    ? '친구한테 계속 없혀살 수는 없어서 일자리를 알아보기 시작했어.'
                    : (isEn ? 'I cannot keep re1ying on my friend, so I started looking for work.' : '有達にずっと頼って暮らすわけにはいかないから、仕事を探し始めた。');
                  const sourceTwo = isKr
                    ? '내가 너한테 얹혀살겠다는 것도 아닌데 왜 그렇게 걱정해?'
                    : (isEn ? 'I am not asking you to support me, so why are you so worried?' : '君に養ってもらうつもりでもないのに、どうしてそんなに心配するの？');
                  const correctTransOne = '我不能一直靠朋友接济，所以开始找工作了。';
                  const correctTransTwo = '我又不是要靠你养着，你干吗那么担心？';
                  const wrongTransOne = '我不能一直靠朋友接济，所以开始找工人了。';
                  const mixedPairs = [
                    {example:wrongSourceOne, trans:wrongTransOne},
                    {example:sourceTwo, trans:correctTransTwo}
                  ];
                  const layoutTexts = [wrongSourceOne, wrongTransOne, sourceTwo, correctTransTwo];
                  const blocks = [{paragraphs:[{lines:layoutTexts.map((text, index) => ({
                    text,
                    bbox:{x0:10, y0:index * 30, x1:610, y1:index * 30 + 24}
                  }))}]}];
                  const languageChanges = [];
                  const parameterModes = [];
                  const rectangleCalls = [];
                  let currentLanguage = null;
                  let currentMode = null;
                  let sourceCalls = 0;
                  let translationCalls = 0;
                  const originalVariantFunction = app.createExampleOcrImageVariant;
                  const originalLineCropFunction = app.createExampleOcrLineCropImages;
                  app.createExampleOcrImageVariant = async (_image, mode) => ({ocrVariant:mode});
                  app.createExampleOcrLineCropImages = async (targetImage, lines) => lines.map((_line, lineIndex) => ({
                    ocrVariant:targetImage?.ocrVariant || 'original',
                    ocrLineIndex:lineIndex
                  }));
                  const isolatedWrongSourceTwo = isKr
                    ? '내가 너한테 얹혀살겠다는 것도 아닌데 왜 그렇게 걱정헤?'
                    : (isEn ? 'I am not asking you to supp0rt me, so why are you so worried?' : '君に養ってもらうつもりでもないのに、どうしてそんなに心配するの?');
                  const isolatedWrongTransTwo = '我双不是要靠你养着，你干吗那么担心？';
                  const worker = {
                    reinitialize: async language => {
                      currentLanguage = language;
                      languageChanges.push(Array.isArray(language) ? [...language] : language);
                    },
                    setParameters: async parameters => {
                      currentMode = parameters.tessedit_pageseg_mode;
                      parameterModes.push(currentMode);
                    },
                    recognize: async (image, options = {}) => {
                      rectangleCalls.push(options?.rectangle || null);
                      if (currentLanguage === 'chi_sim') {
                        translationCalls += 1;
                        const pairIndex = (translationCalls - 1) % 2;
                        if (image?.ocrVariant === 'contrast' || image?.ocrVariant === 'binary') {
                          return {data:{text:pairIndex === 0 ? correctTransOne : correctTransTwo, confidence:94}};
                        }
                        if (pairIndex === 0) return {data:{text:wrongTransOne, confidence:91}};
                        return {data:{text:currentMode === '13' ? isolatedWrongTransTwo : correctTransTwo, confidence:currentMode === '13' ? 84 : 92}};
                      }
                      sourceCalls += 1;
                      const pairIndex = (sourceCalls - 1) % 2;
                      if (image?.ocrVariant === 'contrast' || image?.ocrVariant === 'binary') {
                        return {data:{text:pairIndex === 0 ? sourceOne : sourceTwo, confidence:94}};
                      }
                      if (pairIndex === 0) return {data:{text:wrongSourceOne, confidence:91}};
                      return {data:{text:currentMode === '13' ? isolatedWrongSourceTwo : sourceTwo, confidence:currentMode === '13' ? 85 : 93}};
                    }
                  };
                  try {
                    const refined = await app.refineExampleOcrPairsByLanguage(
                      worker,
                      {PSM:{SINGLE_BLOCK:'6', SINGLE_LINE:'7'}},
                      new Blob(['image'], {type:'image/png'}),
                      {data:{blocks, width:720, height:120}},
                      mixedPairs
                    );
                    const ambiguous = await app.refineExampleOcrPairsByLanguage(
                      worker,
                      {PSM:{SINGLE_BLOCK:'6', SINGLE_LINE:'7'}},
                      new Blob(['image'], {type:'image/png'}),
                      {data:{blocks:[{paragraphs:[{lines:[
                        {text:sourceOne, bbox:{x0:0,y0:0,x1:100,y1:20}},
                        {text:sourceTwo, bbox:{x0:0,y0:30,x1:100,y1:50}}
                      ]}]}]}},
                      mixedPairs
                    );
                    let isolatedFieldLanguage = null;
                    const isolatedFieldBadSource = isKr
                      ? '铅习填·六 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'support 韓文 contamination.' : '最近、한국어が混ざった。');
                    const isolatedFieldWorker = {
                      reinitialize: async language => { isolatedFieldLanguage = language; },
                      setParameters: async () => {},
                      recognize: async () => ({data:{
                        text: isolatedFieldLanguage === 'chi_sim' ? correctTransOne : isolatedFieldBadSource,
                        confidence:94
                      }})
                    };
                    const isolatedFieldRefined = await app.refineExampleOcrPairsByLanguage(
                      isolatedFieldWorker,
                      {PSM:{SINGLE_BLOCK:'6', SINGLE_LINE:'7', RAW_LINE:'13'}},
                      new Blob(['image'], {type:'image/png'}),
                      {data:{width:720, height:60, blocks:[{paragraphs:[{lines:[
                        {text:sourceOne, confidence:90, bbox:{x0:10,y0:0,x1:610,y1:24}},
                        {text:'鹿弄刑弄。', confidence:88, bbox:{x0:10,y0:30,x1:610,y1:54}}
                      ]}]}]}},
                      [{example:sourceOne, trans:'鹿弄刑弄。'}]
                    );
                    const wordInput = document.getElementById('inputWord');
                    const previousWordValue = wordInput?.value || '';
                    const anchorWord = isKr ? '얹혀살다' : (isEn ? 'support' : '支える');
                    const wrongAnchorSource = isKr
                      ? '친구한테 계속 없혀살 수는 없어서 일자리를 알아보기 시작했어.'
                      : (isEn ? 'I cannot supp0rt this plan.' : '友達をずっと枝えることはできない。');
                    const expectedAnchorSource = isKr
                      ? '친구한테 계속 얹혀살 수는 없어서 일자리를 알아보기 시작했어.'
                      : (isEn ? 'I cannot support this plan.' : '友達をずっと支えることはできない。');
                    const ambiguousAnchorSource = isKr
                      ? '없혀살 수는 없지만 없혀살 수도 있다.'
                      : (isEn ? 'We may supp0rt this and supp0rt that.' : '枝える時も枝える必要がある。');
                    const twoCharacterDifferenceSource = isKr
                      ? '친구한테 계속 앉여살 수는 없다.'
                      : (isEn ? 'I cannot sapp0rt this plan.' : '友達をずっと校ぁることはできない。');
                    if (wordInput) wordInput.value = anchorWord;
                    const currentWordUniqueNearMatchCorrected = app.anchorExampleOcrSourceToCurrentWord(wrongAnchorSource) === expectedAnchorSource;
                    const ambiguousCurrentWordMatchPreserved = app.anchorExampleOcrSourceToCurrentWord(ambiguousAnchorSource) === ambiguousAnchorSource;
                    const twoCharacterDifferencePreserved = app.anchorExampleOcrSourceToCurrentWord(twoCharacterDifferenceSource) === twoCharacterDifferenceSource;
                    const indelAnchorWord = isKr ? '썰렁하다' : (isEn ? 'support' : '支える');
                    const missingCharacterSource = isKr
                      ? '요즘 아침저녁으로 날씨가 렁하니까 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'I cannot suport this plan.' : '友達を支ることはできない。');
                    const extraCharacterSource = isKr
                      ? '요즘 아침저녁으로 날씨가 썰썰렁하니까 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'I cannot suppport this plan.' : '友達を支ええることはできない。');
                    const expectedIndelSource = isKr
                      ? '요즘 아침저녁으로 날씨가 썰렁하니까 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'I cannot support this plan.' : '友達を支えることはできない。');
                    const ambiguousMissingCharacterSource = isKr
                      ? '날씨가 렁하니까 방도 렁하게 느껴져.'
                      : (isEn ? 'We may suport this and suport that.' : '支る時も支る必要がある。');
                    if (wordInput) wordInput.value = indelAnchorWord;
                    const currentWordUniqueMissingCharacterCorrected = app.anchorExampleOcrSourceToCurrentWord(missingCharacterSource) === expectedIndelSource;
                    const currentWordUniqueExtraCharacterCorrected = app.anchorExampleOcrSourceToCurrentWord(extraCharacterSource) === expectedIndelSource;
                    const ambiguousMissingCharacterPreserved = app.anchorExampleOcrSourceToCurrentWord(ambiguousMissingCharacterSource) === ambiguousMissingCharacterSource;
                    if (wordInput) wordInput.value = isKr ? '꿀꺽하다' : anchorWord;
                    const shortRootMissingSource = isKr ? '침을 꿀 삼키고는 아무 말도 못 했어.' : wrongAnchorSource;
                    const shortRootExpectedSource = isKr ? '침을 꿀꺽 삼키고는 아무 말도 못 했어.' : expectedAnchorSource;
                    const shortRootInflectedSource = isKr ? '그 사람이 회사 돈을 꿀했다는 소문이 돌고 있어.' : wrongAnchorSource;
                    const shortRootInflectedExpected = isKr ? '그 사람이 회사 돈을 꿀꺽했다는 소문이 돌고 있어.' : expectedAnchorSource;
                    const shortRootAmbiguousSource = isKr ? '꿀 삼키고 다시 꿀 삼켰어.' : ambiguousAnchorSource;
                    const twoSyllableHadaRootMissingCharacterCorrected = !isKr
                      || app.anchorExampleOcrSourceToCurrentWord(shortRootMissingSource) === shortRootExpectedSource;
                    const twoSyllableHadaRootInflectionCorrected = !isKr
                      || app.anchorExampleOcrSourceToCurrentWord(shortRootInflectedSource) === shortRootInflectedExpected;
                    const ambiguousTwoSyllableRootPreserved = !isKr
                      || app.anchorExampleOcrSourceToCurrentWord(shortRootAmbiguousSource) === shortRootAmbiguousSource;
                    if (wordInput) wordInput.value = '';
                    const emptyCurrentWordPreserved = app.anchorExampleOcrSourceToCurrentWord(wrongAnchorSource) === wrongAnchorSource;
                    if (wordInput) wordInput.value = previousWordValue;
                    const futureWrong = '이번에는 네 의견을 따르다어.';
                    const futureCorrect = '이번에는 네 의견을 따르겠어.';
                    const futureVote = isKr
                      ? app.voteExampleOcrSourceImageFamilies(futureWrong, futureWrong, futureWrong, futureCorrect, futureCorrect, futureCorrect, futureCorrect)
                      : null;
                    const performanceWrong = '수치가 약 8,000에 도달해야 성능 향상이 뚜렷하계 나타납니다.';
                    const performanceCorrect = '수치가 약 8,000에 도달해야 성능 향상이 뚜렷하게 나타납니다.';
                    const performanceVote = isKr
                      ? app.voteExampleOcrSourceImageFamilies(performanceWrong, performanceWrong, performanceWrong, performanceCorrect, performanceCorrect, performanceCorrect, performanceCorrect)
                      : null;
                    const severeSourceWrong = isKr
                      ? '요즘車對二皮害售.'
                      : (isEn ? 'I keep 忘記 things lately.' : '最近、うっかり忘れて皮害。');
                    const severeSourceCorrect = isKr
                      ? '요즘 깜빡깜빡해서.'
                      : (isEn ? 'I keep forgetting things lately.' : '最近、うっかり忘れてばかりだ。');
                    const severeSourceVote = app.voteExampleOcrSourceImageFamilies(
                      severeSourceWrong,
                      isKr ? '요즘 깜빡車對해서.' : (isEn ? 'I keep forgett1ng things lately.' : '最近、うっかり忘れて皮害。'),
                      isKr ? '요즘 깜二皮해서.' : (isEn ? 'I keep forgetting thing5 lately.' : '最近、うっかり忘れてばかりこ。'),
                      severeSourceCorrect,
                      isKr ? '요즘 깜빡깜빡해.' : (isEn ? 'I keep forgetting lately.' : '最近、うっかり忘れてばかり。'),
                      severeSourceCorrect,
                      severeSourceCorrect.replace(/[。.]+$/, '')
                    );
                    const severeSourceSafe = app.isSafeExampleOcrSourceRefinement(
                      {text:severeSourceWrong, confidence:88},
                      severeSourceVote.text,
                      92,
                      severeSourceVote
                    );
                    const corruptSourceCandidate = isKr
                      ? '요즘車對二皮害售.'
                      : (isEn ? 'A한국어오인식.' : 'あ한국어오인식문자열.');
                    const corruptSourceVote = app.voteExampleOcrSourceImageFamilies(
                      severeSourceWrong,
                      severeSourceWrong,
                      severeSourceWrong,
                      corruptSourceCandidate,
                      corruptSourceCandidate,
                      corruptSourceCandidate,
                      corruptSourceCandidate
                    );
                    const corruptSourceRejected = !app.isSafeExampleOcrSourceRefinement(
                      {text:severeSourceWrong, confidence:88},
                      corruptSourceVote.text,
                      92,
                      corruptSourceVote
                    );
                    const noSourceConsensus = app.selectExampleOcrSourceConsensus(isKr ? [
                      {line:'요즘 자주 잊어버려.', raw:'최근 기억이 흐려.'},
                      {line:'요새 자꾸 깜빡해.', raw:'요즘 정신이 없네.'},
                      {line:'방금도 또 잊었어.', raw:'최근 들어 잘 잊어.'}
                    ] : (isEn ? [
                      {line:'I forget things lately.', raw:'My memory feels hazy.'},
                      {line:'I keep missing details.', raw:'I have been absent-minded.'},
                      {line:'I forgot it again.', raw:'I lose track these days.'}
                    ] : [
                      {line:'最近よく忘れる。', raw:'この頃ぼんやりする。'},
                      {line:'最近うっかりしている。', raw:'よく物を忘れてしまう。'},
                      {line:'また忘れてしまった。', raw:'近頃記憶が曖昧だ。'}
                    ]));
                    const interestWrong = '借的钱放久了会直产生利息嘛。';
                    const interestCorrect = '借的钱放久了会一直产生利息嘛。';
                    const interestVote = app.voteExampleOcrTranslationImageFamilies(
                      interestWrong, interestWrong, interestWrong,
                      interestCorrect, interestCorrect, interestCorrect, interestCorrect
                    );
                    const severeChineseWrong = '含到皇约09.气一个对劲，他就悄悄溜走了。';
                    const severeChineseCorrect = '气氛一不对劲，他就悄悄溜走了。';
                    const severeChineseVote = app.voteExampleOcrTranslationImageFamilies(
                      severeChineseWrong,
                      '含到皇约09.气一个对劲，他就悄悄溜走了。',
                      '含到皇约09气一个对劲，他就悄悄溜走了。',
                      severeChineseCorrect,
                      '气氛不对劲，他就悄悄溜走了。',
                      severeChineseCorrect,
                      '气氛一不对劲他就悄悄溜走了。'
                    );
                    const severeChineseSafe = app.isSafeExampleOcrTranslationRefinement(
                      {text:severeChineseWrong, confidence:88},
                      severeChineseVote.text,
                      92,
                      severeChineseVote
                    );
                    const noConsensusVote = app.selectExampleOcrTranslationConsensus([
                      {line:'气氛不对劲，他便悄悄溜走了。', raw:'气氛不太对，他就悄悄地走了。'},
                      {line:'一看气氛不对，他就转身走了。', raw:'发现气氛不对劲，他马上离开了。'},
                      {line:'气氛变得不对劲，他悄悄离开了。', raw:'感觉情况不太对，他就先走了。'}
                    ]);
                    const reportedKoreanSource = isKr
                      ? '요즘 아침저녁으로 날씨가 썰렁하니까 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'It feels chilly in the morning and evening, so bring a jacket.' : '朝晩は肌寒いから、上着を一枚持っていって。');
                    const reportedCorruptSource = isKr
                      ? '铅习填·六 겉옷 하나 챙겨 다녀.'
                      : (isEn ? 'It feels 朝晩 chilly, so bring a jacket.' : '朝晩は한국어、上着を持っていって。');
                    const reportedSourceVariant = reportedKoreanSource.replace(/[。.]$/, '');
                    const reportedSourceVote = app.voteExampleOcrSourceImageFamilies(
                      reportedCorruptSource,
                      reportedCorruptSource,
                      reportedCorruptSource,
                      reportedKoreanSource,
                      reportedSourceVariant,
                      reportedSourceVariant,
                      reportedKoreanSource
                    );
                    const reportedChineseTranslation = '我讲了个玩笑，却没人笑，气氛一下冷了下来。';
                    const reportedChineseVariantOne = '我讲了个玩笑，却没人笑，气氛冷了下来。';
                    const reportedChineseVariantTwo = '我讲了个玩笑，却没人笑，气氛一下冷下来。';
                    const reportedChineseVariantThree = '我讲了个玩笑，却没人笑，气氛一下冷了下去。';
                    const reportedTranslationVote = app.voteExampleOcrTranslationImageFamilies(
                      '鹿弄刑弄。',
                      '鹿弄刑弄。',
                      '鹿弄刑弄。',
                      reportedChineseTranslation,
                      reportedChineseVariantOne,
                      reportedChineseVariantTwo,
                      reportedChineseVariantThree
                    );
                    const reportedTranslationSafe = app.isSafeExampleOcrTranslationRefinement(
                      {text:'鹿弄刑弄。', confidence:90},
                      reportedTranslationVote.text,
                      94,
                      reportedTranslationVote
                    );
                    const cleanPairAccepted = app.isSafeExampleOcrPairForDraft({
                      example:reportedKoreanSource,
                      trans:'最近早晚天气有点凉，带件外套吧。'
                    });
                    const mixedScriptPairRejected = !app.isSafeExampleOcrPairForDraft({
                      example:reportedCorruptSource,
                      trans:'最近早晚天气有点凉，带件外套吧。'
                    });
                    const catastrophicShortTranslationRejected = !app.isSafeExampleOcrPairForDraft({
                      example:reportedKoreanSource,
                      trans:'鹿弄。'
                    });
                    app.openWordModal();
                    const reviewFillCount = app.fillExampleOcrPairs([{
                      example:sourceOne,
                      trans:correctTransOne,
                      sourceReviewRequired:true,
                      translationReviewRequired:true
                    }]);
                    const reviewSourceInput = Array.from(document.querySelectorAll('.example-source-input')).find(input => input.value === sourceOne);
                    const reviewTranslationInput = Array.from(document.querySelectorAll('.example-translation-input')).find(input => input.value === correctTransOne);
                    const bothReviewFieldsMarked = reviewFillCount === 1
                      && reviewSourceInput?.classList.contains('ocr-review-required')
                      && reviewTranslationInput?.classList.contains('ocr-review-required')
                      && app._lastExampleOcrReviewCount === 2;
                    if (reviewSourceInput) {
                      reviewSourceInput.value += ' ';
                      reviewSourceInput.dispatchEvent(new Event('input', {bubbles:true}));
                    }
                    const sourceEditClearsOnlySourceReview = Boolean(reviewSourceInput && reviewTranslationInput)
                      && !reviewSourceInput.classList.contains('ocr-review-required')
                      && reviewTranslationInput.classList.contains('ocr-review-required');
                    if (reviewTranslationInput) {
                      reviewTranslationInput.value += ' ';
                      reviewTranslationInput.dispatchEvent(new Event('input', {bubbles:true}));
                    }
                    const translationEditClearsTranslationReview = Boolean(reviewTranslationInput)
                      && !reviewTranslationInput.classList.contains('ocr-review-required')
                      && !reviewTranslationInput.dataset.ocrReviewRequired;
                    app.createExampleOcrImageVariant = originalVariantFunction;
                    app.createExampleOcrLineCropImages = originalLineCropFunction;
                    done({
                      wrongChineseCorrected: refined.length === 2
                        && refined[0]?.example === sourceOne
                        && refined[0]?.trans === correctTransOne
                        && refined[1]?.example === sourceTwo
                        && refined[1]?.trans === correctTransTwo,
                      languageIsolationOrder: languageChanges.length === 3
                        && languageChanges[0] === app.EXAMPLE_OCR_LANGUAGES[0]
                        && languageChanges[1] === 'chi_sim'
                        && JSON.stringify(languageChanges[2]) === JSON.stringify(app.EXAMPLE_OCR_LANGUAGES),
                      imageFamilyCandidatesUsed: refined.length === 2
                        && refined[0]?.sourceReviewRequired === true
                        && refined[0]?.translationReviewRequired === true
                        && refined[0]?.example === sourceOne,
                      reportedKoreanFutureEndingRecovered: !isKr || (futureVote?.text === futureCorrect && futureVote?.reviewRequired === true),
                      reportedKoreanAdverbRecovered: !isKr || (performanceVote?.text === performanceCorrect && performanceVote?.reviewRequired === true),
                      reportedSevereSourceCorruptionRecovered: severeSourceVote?.text === severeSourceCorrect
                        && severeSourceVote?.strongConsensus === true
                        && severeSourceVote?.consensusFamilySupport >= 2
                        && severeSourceSafe === true,
                      sourceLanguageScriptQualityRejectsCorruption: corruptSourceVote?.strongConsensus === true
                        && corruptSourceRejected === true,
                      noSourceCrossFamilyConsensusStaysWeak: noSourceConsensus?.strongConsensus === false
                        && noSourceConsensus?.consensusFamilySupport === 1,
                      reportedChineseMissingCharacterRecovered: interestVote?.text === interestCorrect && interestVote?.reviewRequired === true,
                      reportedChineseSevereCorruptionRecovered: severeChineseVote?.text === severeChineseCorrect
                        && severeChineseVote?.strongConsensus === true
                        && severeChineseVote?.consensusFamilySupport === 2
                        && severeChineseSafe === true,
                      noCrossFamilyConsensusSafelyFallsBack: noConsensusVote?.strongConsensus === false
                        && noConsensusVote?.consensusFamilySupport === 1,
                      nearEquivalentCompleteSentenceConsensus: reportedSourceVote?.text === reportedKoreanSource
                        && reportedSourceVote?.strongConsensus === true
                        && reportedTranslationVote?.text === reportedChineseTranslation
                        && reportedTranslationVote?.strongConsensus === true
                        && reportedTranslationSafe === true,
                      unsafeSourceDoesNotDiscardSafeTranslation: isolatedFieldRefined.length === 1
                        && isolatedFieldRefined[0]?.example === sourceOne
                        && isolatedFieldRefined[0]?.trans === correctTransOne
                        && isolatedFieldRefined[0]?.sourceReviewRequired === true,
                      finalPairSafetyRejectsReportedCorruption: cleanPairAccepted
                        && mixedScriptPairRejected
                        && catastrophicShortTranslationRejected,
                      bothReviewFieldsMarked,
                      sourceEditClearsOnlySourceReview,
                      translationEditClearsTranslationReview,
                      standaloneLineImagesUsedWithoutRectangles: rectangleCalls.length === 24
                        && rectangleCalls.every(rectangle => rectangle === null),
                      modesRestored: parameterModes.filter(mode => mode === '7').length === 6
                        && parameterModes.filter(mode => mode === '13').length === 6
                        && parameterModes[parameterModes.length - 1] === '6',
                      ambiguousLayoutSafelySkipped: Array.isArray(ambiguous) && ambiguous.length === 0
                        && languageChanges.length === 3,
                      currentWordUniqueNearMatchCorrected,
                      currentWordUniqueMissingCharacterCorrected,
                      currentWordUniqueExtraCharacterCorrected,
                      ambiguousCurrentWordMatchPreserved,
                      ambiguousMissingCharacterPreserved,
                      twoSyllableHadaRootMissingCharacterCorrected,
                      twoSyllableHadaRootInflectionCorrected,
                      ambiguousTwoSyllableRootPreserved,
                      twoCharacterDifferencePreserved,
                      emptyCurrentWordPreserved
                    });
                  } catch (error) {
                    app.createExampleOcrImageVariant = originalVariantFunction;
                    app.createExampleOcrLineCropImages = originalLineCropFunction;
                    done({error:String(error?.message || error)});
                  }
                })();
            """)
            self.assert_true(
                bool(
                    example_ocr_single_language_refinement
                    and not example_ocr_single_language_refinement.get("error")
                    and all(value is True for value in example_ocr_single_language_refinement.values())
                ),
                f"[{lang_name}] 浏览器例句截图 OCR-全宽逐行复核、外文与中文跨图像家族共识、真实错漏回归与安全回退",
                f"独立实体行图、外文/中文跨家族共识、用户反馈错漏回归或安全回退未正确工作: {example_ocr_single_language_refinement}",
            )

            example_ocr_clipboard = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  app.openWordModal();
                  const modal = document.getElementById('wordModal');
                  const zone = document.getElementById('exampleImagePasteZone');
                  const ocrButton = document.getElementById('exampleImageOcrBtn');
                  const fileButton = document.getElementById('exampleImageFileBtn');
                  const textButton = document.getElementById('exampleTextPasteBtn');
                  const originalHandler = app.handleExampleOcrFiles;
                  const originalClipboard = navigator.clipboard;
                  const capturedBatches = [];
                  app.handleExampleOcrFiles = async source => {
                    const files = Array.from(source || []);
                    capturedBatches.push(files.map(file => ({name:file.name, type:file.type, size:file.size})));
                    return files.length > 0;
                  };
                  try {
                    const ocrRect = ocrButton?.getBoundingClientRect();
                    const fileRect = fileButton?.getBoundingClientRect();
                    const textRect = textButton?.getBoundingClientRect();
                    const compactButtonPresentation = !!ocrRect && !!fileRect && !!textRect
                      && Math.abs(ocrRect.width - fileRect.width) < 1
                      && Math.abs(ocrRect.height - fileRect.height) < 1
                      && Math.abs(ocrRect.width - 30) < 1
                      && Math.abs(ocrRect.height - 30) < 1
                      && ocrButton.children.length === 0
                      && !!textButton.querySelector('span')
                      && textRect.width > ocrRect.width;
                    const clipboardBlob = new Blob(['clipboard-image'], {type:'image/png'});
                    Object.defineProperty(navigator, 'clipboard', {
                      configurable: true,
                      value: {read: async () => [{types:['image/png'], getType: async () => clipboardBlob}]}
                    });
                    const directRead = await app.pasteExampleOcrImages();
                    const directReadConverted = directRead === true
                      && capturedBatches[0]?.length === 1
                      && capturedBatches[0][0].type === 'image/png'
                      && capturedBatches[0][0].name.endsWith('.png');

                    Object.defineProperty(navigator, 'clipboard', {
                      configurable: true,
                      value: {read: async () => { throw new Error('permission-denied'); }}
                    });
                    const fallbackResult = await app.pasteExampleOcrImages();
                    const permissionFallbackVisible = fallbackResult === false
                      && zone?.hidden === false
                      && document.activeElement === zone;

                    const pastedFile = new File(['pasted-image'], 'pasted.webp', {type:'image/webp'});
                    let imagePrevented = false;
                    const pastedByEvent = await app.handleExampleOcrPaste({
                      clipboardData: {items:[{kind:'file', type:'image/webp', getAsFile:() => pastedFile}]},
                      preventDefault: () => { imagePrevented = true; },
                      target: zone
                    });
                    const pasteEventConverted = pastedByEvent === true
                      && imagePrevented
                      && capturedBatches[1]?.[0]?.type === 'image/webp'
                      && capturedBatches[1]?.[0]?.name.startsWith('pasted_')
                      && capturedBatches[1]?.[0]?.name.endsWith('.webp');

                    let textPrevented = false;
                    const textPasteIgnored = await app.handleExampleOcrPaste({
                      clipboardData: {items:[{kind:'string', type:'text/plain', getAsFile:() => null}]},
                      preventDefault: () => { textPrevented = true; },
                      target: document.getElementById('inputMeaning')
                    }) === false && textPrevented === false;

                    const beforeModalPaste = capturedBatches.length;
                    const modalPasteEvent = new Event('paste', {bubbles:true, cancelable:true});
                    Object.defineProperty(modalPasteEvent, 'clipboardData', {
                      value: {items:[{kind:'file', type:'image/png', getAsFile:() => new File(['modal'], 'modal.png', {type:'image/png'})}]}
                    });
                    modal.dispatchEvent(modalPasteEvent);
                    await new Promise(resolve => setTimeout(resolve, 0));
                    const modalDirectPasteBound = capturedBatches.length === beforeModalPaste + 1
                      && capturedBatches[capturedBatches.length - 1]?.[0]?.type === 'image/png'
                      && capturedBatches[capturedBatches.length - 1]?.[0]?.name.startsWith('pasted_')
                      && capturedBatches[capturedBatches.length - 1]?.[0]?.name.endsWith('.png');

                    done({compactButtonPresentation, directReadConverted, permissionFallbackVisible, pasteEventConverted, textPasteIgnored, modalDirectPasteBound});
                  } catch (error) {
                    done({error:String(error?.message || error)});
                  } finally {
                    app.handleExampleOcrFiles = originalHandler;
                    try {
                      Object.defineProperty(navigator, 'clipboard', {configurable:true, value:originalClipboard});
                    } catch (error) {}
                    app.showExampleOcrPasteZone(false);
                    app.closeWordModal();
                  }
                })();
            """)
            self.assert_true(
                bool(
                    example_ocr_clipboard
                    and not example_ocr_clipboard.get("error")
                    and all(
                        example_ocr_clipboard.get(key) is True
                        for key in (
                            "compactButtonPresentation",
                            "directReadConverted",
                            "permissionFallbackVisible",
                            "pasteEventConverted",
                            "textPasteIgnored",
                            "modalDirectPasteBound",
                        )
                    )
                ),
                f"[{lang_name}] 浏览器例句 OCR-剪贴板直读、Ctrl+V、权限后备粘贴区与文本粘贴隔离",
                f"剪贴板图片快捷入口或后备粘贴流程失败: {example_ocr_clipboard}",
            )

            example_text_paste = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const isKr = ['kr', 'work'].includes(app.RESOURCE_LANGUAGE);
                  const isEn = app.RESOURCE_LANGUAGE === 'en';
                  const originalClipboard = navigator.clipboard;
                  app.openWordModal();
                  const textInput = document.getElementById('exampleTextPasteInput');
                  const existing = {
                    example:isKr ? '기존 예문입니다.' : (isEn ? 'This is an existing example.' : 'これは既存の例文です。'),
                    trans:'这是已有例句。'
                  };
                  const sources = isKr ? [
                    '일주일 내내 집에만 있었더니 너무 갑갑해.',
                    '상황은 점점 나빠지는데 내가 할 수 있는 게 없어서 갑갑해 죽겠어.',
                    '그 사람은 설명을 몇 번을 해도 못 알아들어서 같이 일하기가 좀 갑갑해.'
                  ] : (isEn ? [
                    'I stayed home all week, and now I feel completely cooped up.',
                    'The situation keeps getting worse, but there is nothing I can do, and it is driving me crazy.',
                    'No matter how many times I explain it, that person does not understand, so working together is frustrating.'
                  ] : [
                    '一週間ずっと家にいたので、息が詰まりそうだ。',
                    '状況はどんどん悪くなるのに、何もできなくてもどかしくてたまらない。',
                    '何度説明しても分かってくれないので、その人と一緒に働くのは少しもどかしい。'
                  ]);
                  const translations = [
                    '一整周都待在家里，真是闷得慌。',
                    '情况越来越糟，我却什么也做不了，真是急得憋屈。',
                    '那个人解释好几遍还是听不懂，跟他一起工作有点让人憋闷。'
                  ];
                  const readRows = () => Array.from(document.querySelectorAll('#examplePairsEditor .example-pair-row')).map(row => ({
                    example:row.querySelector('.example-source-input')?.value || '',
                    trans:row.querySelector('.example-translation-input')?.value || ''
                  }));
                  try {
                    app.addExamplePairRow(existing, false);
                    const validText = [
                      sources[0] + '\\\\', translations[0], '',
                      sources[1], translations[1], '   ',
                      sources[2], translations[2]
                    ].join('\\n');
                    const directHandled = app.handleExampleTextPaste(validText);
                    const afterDirect = readRows();
                    const directPairingExact = directHandled === true
                      && afterDirect.length === 4
                      && afterDirect[0].example === existing.example
                      && afterDirect[0].trans === existing.trans
                      && sources.every((source, index) => afterDirect[index + 1]?.example === source
                        && afterDirect[index + 1]?.trans === translations[index]);
                    const reverseSources = isKr ? [
                      '이 돈은 버리는 셈 치고 한번 해 보자.',
                      '이번엔 수업료를 낸 셈 치고 다시 시작했어.',
                      '이거 비싸지도 않으니까 버리는 셈 치고 새로 하나 사자.'
                    ] : sources;
                    const reverseTranslations = isKr ? [
                      '这笔钱就当扔了，试试也无妨。',
                      '我就当这次是交学费，重新开始了。',
                      '这东西也没多贵，就当扔了，买个新的吧。'
                    ] : translations;
                    const reversedText = [
                      reverseTranslations[0] + '\\\\', reverseSources[0], '',
                      reverseTranslations[1] + '\\\\', reverseSources[1], '',
                      reverseTranslations[2] + '\\\\', reverseSources[2]
                    ].join('\\n');
                    const reversedHandled = app.handleExampleTextPaste(reversedText);
                    const afterReversed = readRows();
                    const reversedPairingExact = reversedHandled === true
                      && afterReversed.length === 7
                      && reverseSources.every((source, index) => afterReversed[index + 4]?.example === source
                        && afterReversed[index + 4]?.trans === reverseTranslations[index]);
                    const beforeInvalid = JSON.stringify(afterReversed);
                    const oddLinesRejectedAtomically = app.handleExampleTextPaste(`${sources[0]}\n${translations[0]}\n${sources[1]}`) === false
                      && JSON.stringify(readRows()) === beforeInvalid;
                    const invalidLanguagesRejectedAtomically = app.handleExampleTextPaste(`${translations[0]}\n${translations[1]}`) === false
                      && JSON.stringify(readRows()) === beforeInvalid;

                    const directSource = isKr ? '창문을 열었더니 답답한 기분이 좀 나아졌어.'
                      : (isEn ? 'Opening the window made me feel a little less cooped up.' : '窓を開けたら、息苦しい気分が少し楽になった。');
                    const directTranslation = '打开窗户后，那种憋闷的感觉稍微好了一些。';
                    Object.defineProperty(navigator, 'clipboard', {
                      configurable:true,
                      value:{readText:async () => `- **${directSource}**\n  - ${directTranslation}`}
                    });
                    const directClipboardResult = await app.pasteExampleTextPairs();
                    const afterClipboard = readRows();
                    const directClipboardDecorationsRemoved = directClipboardResult === true
                      && afterClipboard.length === 8
                      && afterClipboard[7]?.example === directSource
                      && afterClipboard[7]?.trans === directTranslation;

                    Object.defineProperty(navigator, 'clipboard', {
                      configurable:true,
                      value:{readText:async () => { throw new Error('permission-denied'); }}
                    });
                    const fallbackResult = await app.pasteExampleTextPairs();
                    await new Promise(resolve => setTimeout(resolve, 30));
                    const fallbackTextareaFocused = fallbackResult === false
                      && textInput?.hidden === false
                      && document.activeElement === textInput;
                    const manualSource = isKr ? '가슴이 답답해서 잠깐 밖에 나가 바람을 쐬었어.'
                      : (isEn ? 'I felt stifled, so I stepped outside for some fresh air.' : '息苦しかったので、少し外に出て風に当たった。');
                    const manualTranslation = '心里憋得慌，所以出去吹了一会儿风。';
                    let manualPrevented = false;
                    const manualResult = await app.handleExampleOcrPaste({
                      target:textInput,
                      clipboardData:{getData:type => type === 'text/plain' ? `• ${manualSource}\n▪ ${manualTranslation}` : '', items:[]},
                      preventDefault:() => { manualPrevented = true; }
                    });
                    const afterManual = readRows();
                    const manualFallbackDecorationsRemoved = manualResult === true
                      && manualPrevented
                      && afterManual.length === 9
                      && afterManual[8]?.example === manualSource
                      && afterManual[8]?.trans === manualTranslation
                      && textInput?.hidden === true;
                    const literalMinus = isKr ? '-5도에서도 시스템은 정상적으로 동작합니다.'
                      : (isEn ? '-5 degrees is still within the supported range.' : '-5度でもシステムは正常に動作します。');
                    const noSpaceOption = isKr ? '-옵션 값은 그대로 유지해야 합니다.'
                      : (isEn ? '-option must remain part of the example text.' : '-オプションは例文の一部として残します。');
                    const noSpaceAsterisk = isKr ? '*값은 포인터 표기의 일부입니다.'
                      : (isEn ? '*pointer remains part of the example text.' : '*値はポインター表記の一部です。');
                    const quotedText = isKr ? '“괄호와 인용부호”는 그대로 둡니다.'
                      : (isEn ? '“Quotes and parentheses” stay unchanged.' : '「括弧と引用符」はそのまま残します。');
                    const inlineMarkup = isKr ? '문장 안의 **강조** 표시는 그대로 둡니다.'
                      : (isEn ? 'Keep **emphasis** inside the sentence unchanged.' : '文中の**強調**記号はそのまま残します。');
                    const unbalancedMarkup = isKr ? '**닫히지 않은 표시는 그대로 둡니다.'
                      : (isEn ? '**Unbalanced markup stays unchanged.' : '**閉じていない記号はそのまま残します。');
                    const unknownSymbol = isKr ? '● 알 수 없는 기호는 그대로 둡니다.'
                      : (isEn ? '● Unknown symbols stay unchanged.' : '● 未知の記号はそのまま残します。');
                    const preservedInputs = [
                      literalMinus,
                      noSpaceOption,
                      noSpaceAsterisk,
                      quotedText,
                      inlineMarkup,
                      unbalancedMarkup,
                      unknownSymbol,
                      '__init__'
                    ];
                    const supportedMarkers = ['-', '+', '*', '•', '◦', '▪', '▫', '‣', '⁃'];
                    const decoratedOnce = app.stripExampleTextPasteDecorations(`- **${directSource}**`);
                    const multipleDecoratedPairs = app.parseExampleTextPairs([
                      `- **${sources[0]}**`,
                      `  - ${translations[0]}`,
                      `- **${sources[1]}**`,
                      `  - ${translations[1]}`
                    ].join('\\n'));
                    const multipleDecoratedPairsNormalized = multipleDecoratedPairs.length === 2
                      && multipleDecoratedPairs[0]?.example === sources[0]
                      && multipleDecoratedPairs[0]?.trans === translations[0]
                      && multipleDecoratedPairs[1]?.example === sources[1]
                      && multipleDecoratedPairs[1]?.trans === translations[1];
                    const decoratorSafetyAndIdempotence = decoratedOnce === directSource
                      && app.stripExampleTextPasteDecorations(decoratedOnce) === directSource
                      && supportedMarkers.every(marker => app.stripExampleTextPasteDecorations(`${marker} ${directSource}`) === directSource)
                      && preservedInputs.every(value => app.stripExampleTextPasteDecorations(value) === value);
                    const statusReportsAppend = document.getElementById('exampleImageOcrStatus')?.textContent.includes('已有例句保持不变');
                    const markdownSource = isKr ? '서로 가식적으로 대하지 말고 솔직하게 얘기하자.'
                      : (isEn ? "Let's stop pretending with each other and talk honestly." : 'お互いに取り繕わず、率直に話そう。');
                    const markdownTranslation = '别彼此虚情假意了，坦诚地聊聊吧。';
                    const markdownText = [
                      `|   | ${markdownSource} → ${markdownTranslation} |`,
                      '| - | --------------------------------------------- |',
                      '',
                      '&#x20;',
                      '\\\\',
                      '| → |',
                      '| - |'
                    ].join('\\n');
                    const markdownHandled = app.handleExampleTextPaste(markdownText);
                    const afterMarkdown = readRows();
                    const markdownTableNoiseExtractedExactly = markdownHandled === true
                      && afterMarkdown.length === 10
                      && afterMarkdown[9]?.example === markdownSource
                      && afterMarkdown[9]?.trans === markdownTranslation
                      && !/[|→\\\\]/.test(afterMarkdown[9]?.example || '')
                      && !/[|→\\\\]/.test(afterMarkdown[9]?.trans || '');

                    const twoCellSource = isKr ? '오늘은 서로 숨김없이 솔직하게 이야기해 보자.'
                      : (isEn ? 'Let us speak openly and honestly with each other today.' : '今日はお互いに隠し事をせず、率直に話してみよう。');
                    const twoCellTranslation = '今天彼此都别隐瞒，坦诚地聊一聊吧。';
                    const twoCellTable = [
                      '| 外文原句 | 中文翻译 |',
                      '| --- | --- |',
                      `| ${twoCellSource} | ${twoCellTranslation} |`
                    ].join('\\n');
                    const twoCellHandled = app.handleExampleTextPaste(twoCellTable);
                    const afterTwoCell = readRows();
                    const markdownTwoCellAndHeaderHandled = twoCellHandled === true
                      && afterTwoCell.length === 11
                      && afterTwoCell[10]?.example === twoCellSource
                      && afterTwoCell[10]?.trans === twoCellTranslation;

                    const arrowColumnSource = sources[0];
                    const arrowColumnTranslation = translations[0];
                    const arrowColumnTable = [
                      `| ${arrowColumnSource} | → | ${arrowColumnTranslation} |`,
                      '| --- | --- | --- |'
                    ].join('\\n');
                    const arrowColumnHandled = app.handleExampleTextPaste(arrowColumnTable);
                    const afterArrowColumn = readRows();
                    const markdownArrowColumnHandled = arrowColumnHandled === true
                      && afterArrowColumn.length === 12
                      && afterArrowColumn[11]?.example === arrowColumnSource
                      && afterArrowColumn[11]?.trans === arrowColumnTranslation;

                    const parenthesizedSource = isKr ? '그는 아픈 어머니를 지극정성으로 돌봤다.'
                      : (isEn ? 'He devotedly cared for his sick mother.' : '彼は病気の母親を献身的に介護した。');
                    const parenthesizedTranslation = '他无微不至地照顾生病的母亲。';
                    const fullWidthParenthesizedHandled = app.handleExampleTextPaste(`${parenthesizedSource}（${parenthesizedTranslation}）`);
                    const afterFullWidthParenthesized = readRows();
                    const fullWidthParenthesizedPairExtracted = fullWidthParenthesizedHandled === true
                      && afterFullWidthParenthesized.length === 13
                      && afterFullWidthParenthesized[12]?.example === parenthesizedSource
                      && afterFullWidthParenthesized[12]?.trans === parenthesizedTranslation
                      && !/[（）]/.test(afterFullWidthParenthesized[12]?.trans || '');

                    const internalParenthesisSource = isKr ? '그는 (어제도) 아픈 어머니를 돌봤다.'
                      : (isEn ? 'He (again yesterday) cared for his sick mother.' : '彼は（昨日も）病気の母親を介護した。');
                    const internalParenthesisTranslation = '他昨天也照顾了生病的母亲。';
                    const halfWidthParenthesizedHandled = app.handleExampleTextPaste(`${internalParenthesisSource}(${internalParenthesisTranslation})`);
                    const afterHalfWidthParenthesized = readRows();
                    const halfWidthParenthesizedPairAndSourcePunctuationPreserved = halfWidthParenthesizedHandled === true
                      && afterHalfWidthParenthesized.length === 14
                      && afterHalfWidthParenthesized[13]?.example === internalParenthesisSource
                      && afterHalfWidthParenthesized[13]?.trans === internalParenthesisTranslation;

                    const beforeUnsafeParentheses = JSON.stringify(afterHalfWidthParenthesized);
                    const unsafeParenthesesRejectedWithoutMutation = [
                      `${parenthesizedSource}（${parenthesizedTranslation}（补充））`,
                      `${parenthesizedSource}（${parenthesizedTranslation}(补充)）`,
                      `${parenthesizedSource}(${parenthesizedTranslation}（补充）)`,
                      `${parenthesizedSource}（${parenthesizedTranslation}`,
                      `${parenthesizedSource}（${parenthesizedTranslation}）尾随文字`,
                      `${parenthesizedTranslation}（${parenthesizedSource}）`
                    ].every(value => app.handleExampleTextPaste(value) === false
                      && JSON.stringify(readRows()) === beforeUnsafeParentheses);

                    const beforeUnknownText = JSON.stringify(afterHalfWidthParenthesized);
                    const unknownTextRejectedAtomically = app.handleExampleTextPaste([
                      `| ${markdownSource} → ${markdownTranslation} |`,
                      '这是一行无法解释的额外说明'
                    ].join('\\n')) === false
                      && JSON.stringify(readRows()) === beforeUnknownText;
                    const structureOnlyRejectedWithoutMutation = app.handleExampleTextPaste([
                      '&#x20;', '\\\\', '| → |', '| - |'
                    ].join('\\n')) === false
                      && JSON.stringify(readRows()) === beforeUnknownText;
                    done({
                      directPairingExact,
                      reversedPairingExact,
                      oddLinesRejectedAtomically,
                      invalidLanguagesRejectedAtomically,
                      directClipboardDecorationsRemoved,
                      fallbackTextareaFocused,
                      manualFallbackDecorationsRemoved,
                      multipleDecoratedPairsNormalized,
                      decoratorSafetyAndIdempotence,
                      markdownTableNoiseExtractedExactly,
                      markdownTwoCellAndHeaderHandled,
                      markdownArrowColumnHandled,
                      fullWidthParenthesizedPairExtracted,
                      halfWidthParenthesizedPairAndSourcePunctuationPreserved,
                      unsafeParenthesesRejectedWithoutMutation,
                      unknownTextRejectedAtomically,
                      structureOnlyRejectedWithoutMutation,
                      statusReportsAppend
                    });
                  } catch (error) {
                    done({error:String(error?.message || error)});
                  } finally {
                    try {
                      Object.defineProperty(navigator, 'clipboard', {configurable:true, value:originalClipboard});
                    } catch (error) {}
                    app.showExampleTextPasteInput(false);
                    app.closeWordModal();
                  }
                })();
            """)
            self.assert_true(
                bool(
                    example_text_paste
                    and not example_text_paste.get("error")
                    and all(value is True for value in example_text_paste.values())
                ),
                f"[{lang_name}] 浏览器例句纯文本粘贴-正反顺序严格配对、整批拒绝、剪贴板直读与无覆盖追加",
                f"例句纯文本粘贴或安全追加失败: {example_text_paste}",
            )

            similar_search_profile = driver.execute_script("""
                const languageCode = String(arguments[0]);
                const configuredSecondaryField = String(arguments[1] || '');
                const app = window.app;
                const searchInput = document.getElementById('searchInput');
                if (!app || !searchInput) return null;
                const nonce = `${Date.now()}${Math.floor(Math.random() * 100000)}`;
                const source = {
                  id: `similar-search-source-${nonce}`,
                  word: `검색기준어${nonce}`,
                  reading: '',
                  meaning: '候选搜索来源词',
                  partOfSpeech: '名词',
                  tags: [],
                  examples: [],
                  manualSimilarWordIds: [],
                  hiddenSimilarWordIds: [],
                  autoSimilarWordIds: [],
                  mastered: false,
                  rating: 0,
                  createdAt: Date.now() + 1
                };
                const target = {
                  id: `similar-search-target-${nonce}`,
                  word: `검색후보어${nonce}`,
                  reading: '',
                  meaning: '普通候选释义',
                  krMeaning: '',
                  enMeaning: '',
                  partOfSpeech: '',
                  tags: [],
                  examples: [],
                  example: '',
                  exampleTrans: '',
                  userNote: '',
                  pronunciationNote: '',
                  manualSimilarWordIds: [],
                  hiddenSimilarWordIds: [],
                  autoSimilarWordIds: [],
                  mastered: false,
                  rating: 0,
                  createdAt: Date.now() + 2
                };
                const originalWords = app.words;
                const originalState = {
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  searchMainFilterBeforeSearch: app.searchMainFilterBeforeSearch,
                  searchPageBeforeSearch: app.searchPageBeforeSearch,
                  selectedTags: Array.from(app.selectedTags || []),
                  selectedPartOfSpeech: Array.from(app.selectedPartOfSpeech || []),
                  ratingSort: app.ratingSort,
                  currentPage: app.currentPage,
                  inputValue: searchInput.value
                };
                const containsTarget = root => Array.from(root?.querySelectorAll('.similar-word-search-result strong') || [])
                  .some(element => element.textContent === target.word);
                const runPanelSearch = query => {
                  const host = document.createElement('div');
                  host.innerHTML = '<input><div class="similar-word-search-results"></div>';
                  const input = host.querySelector('input');
                  input.value = query;
                  document.body.appendChild(host);
                  app.searchSimilarWordOptions(input, source.id);
                  const matched = containsTarget(host);
                  host.remove();
                  return matched;
                };
                try {
                  app.words = [...originalWords, source, target];
                  app.openWordModal(source);
                  const modalInput = document.getElementById('modalSimilarSearchInput');
                  if (!modalInput) return null;
                  const runModalSearch = query => {
                    modalInput.value = query;
                    app.searchModalSimilarWordOptions(modalInput);
                    return containsTarget(document.getElementById('modalSimilarSearchResults'));
                  };

                  const baseValue = `PrefixBaseMeaningNeedleXYZ${nonce}Suffix`;
                  const baseQuery = `bAsEmEaNiNgNeEdLeXyZ${nonce}`;
                  target.meaning = baseValue;
                  const baseDetailMatched = runPanelSearch(baseQuery);
                  const baseModalMatched = runModalSearch(baseQuery);
                  target.meaning = '普通候选释义';

                  const secondaryValue = `PrefixEnglishMeaningNeedleXYZ${nonce}Suffix`;
                  const secondaryQuery = `eNgLiShMeAnInGnEeDlExYz${nonce}`;
                  if (languageCode === 'work') target.enMeaning = secondaryValue;
                  else if (languageCode === 'jp' || languageCode === 'en') target.krMeaning = secondaryValue;
                  else {
                    target.krMeaning = secondaryValue;
                    target.enMeaning = secondaryValue;
                  }
                  const secondaryDetailMatched = runPanelSearch(secondaryQuery);
                  const secondaryModalMatched = runModalSearch(secondaryQuery);
                  const shouldMatchSimilarSecondary = languageCode === 'work';

                  app.currentFilter = 'all';
                  app.subFilter = 'all';
                  app.selectedTags = new Set();
                  app.selectedPartOfSpeech = new Set();
                  app.ratingSort = 'createdDesc';
                  app.currentPage = 1;
                  app.searchQuery = secondaryQuery.toLowerCase();
                  searchInput.value = secondaryQuery;
                  const mainSecondaryMatched = app.getSearchFilteredWords()
                    .some(word => String(word.id) === String(target.id));
                  app.renderWordList();
                  const mainSecondaryRendered = Boolean(document.querySelector(`#wordList .word-card[data-id="${target.id}"]`));
                  const shouldMatchMainSecondary = languageCode !== 'kr';

                  target.krMeaning = '';
                  target.enMeaning = '';
                  app.searchQuery = '';
                  const auxiliaryFields = ['examples', 'example', 'exampleTrans', 'tags', 'userNote', 'pronunciationNote', 'partOfSpeech'];
                  let detailAuxiliaryFieldsExcluded = true;
                  let modalAuxiliaryFieldsExcluded = true;
                  auxiliaryFields.forEach(field => {
                    target.examples = [];
                    target.example = '';
                    target.exampleTrans = '';
                    target.tags = [];
                    target.userNote = '';
                    target.pronunciationNote = '';
                    target.partOfSpeech = '';
                    const token = `Auxiliary${field}Needle${nonce}`;
                    if (field === 'examples') target.examples = [{ example: token, trans: '' }];
                    else if (field === 'tags') target.tags = [token];
                    else target[field] = token;
                    detailAuxiliaryFieldsExcluded = detailAuxiliaryFieldsExcluded && !runPanelSearch(token);
                    modalAuxiliaryFieldsExcluded = modalAuxiliaryFieldsExcluded && !runModalSearch(token);
                  });

                  const expectedProfileSecondary = languageCode === 'work' ? 'enMeaning' : null;
                  return {
                    profileSecondaryFieldCorrect: app.SIMILAR_SEARCH_SECONDARY_FIELD === expectedProfileSecondary,
                    configuredContractFieldCorrect: configuredSecondaryField === (languageCode === 'work' ? 'enMeaning' : (languageCode === 'jp' || languageCode === 'en' ? 'krMeaning' : '')),
                    baseDetailMatched,
                    baseModalMatched,
                    detailSecondaryPolicyCorrect: secondaryDetailMatched === shouldMatchSimilarSecondary,
                    modalSecondaryPolicyCorrect: secondaryModalMatched === shouldMatchSimilarSecondary,
                    mainSecondaryPolicyCorrect: mainSecondaryMatched === shouldMatchMainSecondary,
                    mainSecondaryRenderPolicyCorrect: mainSecondaryRendered === shouldMatchMainSecondary,
                    detailAuxiliaryFieldsExcluded,
                    modalAuxiliaryFieldsExcluded
                  };
                } finally {
                  app.closeWordModal();
                  app.words = originalWords;
                  app.currentFilter = originalState.currentFilter;
                  app.subFilter = originalState.subFilter;
                  app.searchQuery = originalState.searchQuery;
                  app.searchMainFilterBeforeSearch = originalState.searchMainFilterBeforeSearch;
                  app.searchPageBeforeSearch = originalState.searchPageBeforeSearch;
                  app.selectedTags = new Set(originalState.selectedTags);
                  app.selectedPartOfSpeech = new Set(originalState.selectedPartOfSpeech);
                  app.ratingSort = originalState.ratingSort;
                  app.currentPage = originalState.currentPage;
                  searchInput.value = originalState.inputValue;
                  app.renderWordList();
                  app.updateStats();
                }
            """, lang_code, secondary_field or '')
            self.assert_true(
                bool(similar_search_profile and all(value is True for value in similar_search_profile.values())),
                f"[{lang_name}] 浏览器相近表达搜索-profile 第二释义、忽略大小写子串及辅助字段隔离",
                f"相近表达候选搜索字段策略或两入口行为失败: {similar_search_profile}",
            )

            if has_secondary_meaning:
                secondary_meaning_lifecycle = driver.execute_async_script("""
                    const secondaryField = arguments[0];
                    const secondaryInputId = arguments[1];
                    const listBadgeSelector = arguments[2];
                    const detailBadgeSelector = arguments[3];
                    const done = arguments[arguments.length - 1];
                    (async () => {
                    const app = window.app;
                    const word = app.words.find(item => item && item[secondaryField] && app.getParsedExamples(item).length >= 3);
                    if (!word) {
                      done(null);
                      return;
                    }
                    const wordId = word.id;
                    const wordIndex = app.words.findIndex(item => String(item.id) === String(wordId));
                    const originalWord = JSON.parse(JSON.stringify(word));
                    const originalState = {
                      currentFilter: app.currentFilter,
                      searchQuery: app.searchQuery,
                      currentPage: app.currentPage
                    };
                    const originalTags = JSON.stringify(word.tags || []);
                    app.openWordModal(word);
                    const meaningGroup = document.getElementById('inputMeaning')?.closest('.form-group');
                    const secondaryInput = document.getElementById(secondaryInputId);
                    const fieldImmediatelyBelowMeaning = meaningGroup?.nextElementSibling?.querySelector(`#${secondaryInputId}`) === secondaryInput;
                    const existingValueLoaded = secondaryInput?.value === word[secondaryField];
                    const editedValue = 'Edited profile secondary meaning';
                    if (secondaryInput) secondaryInput.value = editedValue;
                    const saveSucceeded = await app.commitWordModalDraftAndSave();
                    const savedWord = app.words.find(item => String(item.id) === String(wordId));
                    const saved = savedWord?.[secondaryField] === editedValue;
                    const tagsPreserved = JSON.stringify(savedWord?.tags || []) === originalTags;
                    const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(item => String(item.id) === String(wordId));
                    const persisted = storedWord?.[secondaryField] === editedValue;

                    app.currentFilter = 'all';
                    app.searchQuery = String(savedWord.word || '').toLowerCase();
                    app.currentPage = 1;
                    app.renderWordList();
                    const listCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(wordId));
                    const listBadgeUpdated = listCard?.querySelector(listBadgeSelector)?.textContent === editedValue;
                    app.showDetailModal(wordId);
                    const detailBadgeUpdated = document.querySelector(`#detailMeaning ${detailBadgeSelector}`)?.textContent === editedValue;

                    app.words[wordIndex] = originalWord;
                    app.currentFilter = originalState.currentFilter;
                    app.searchQuery = originalState.searchQuery;
                    app.currentPage = originalState.currentPage;
                    app.saveData();
                    app.renderWordList();
                    app.closeWordModal();
                    app.closeDetailModal();
                    done({
                      fieldImmediatelyBelowMeaning, existingValueLoaded, saved,
                      tagsPreserved, persisted, listBadgeUpdated, detailBadgeUpdated, saveSucceeded
                    });
                    })().catch(error => done({error:String(error?.message || error)}));
                """, secondary_field, secondary_input_id, f".{profile['secondary_badges'][0]}", f".{profile['secondary_badges'][1]}")
                self.assert_true(
                    bool(secondary_meaning_lifecycle and all(secondary_meaning_lifecycle.values())),
                    f"[{lang_name}专属] 浏览器编辑弹窗-{secondary_title}回填、保存、持久化及 Badge 联动",
                    f"{lang_name}{secondary_title}编辑全流程失败: {secondary_meaning_lifecycle}",
                )

            taxonomy_label_and_custom_tags = driver.execute_script("""
                const app = window.app;
                const word = app.words.find(item => item && item.partOfSpeech);
                if (!word) return null;
                const wordId = word.id;
                const wordIndex = app.words.findIndex(item => String(item.id) === String(wordId));
                const partOfSpeech = String(word.partOfSpeech);
                const customTag = '删除测试Tag';
                const originalWord = JSON.parse(JSON.stringify(word));
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex
                };
                word.tags = [...new Set([...(word.tags || []), customTag])];
                app.saveData();
                app.currentFilter = 'all';
                app.searchQuery = String(word.word || '').toLowerCase();
                app.currentPage = 1;
                app.renderWordList();
                const listCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(wordId));
                const findTag = root => Array.from(root?.querySelectorAll('.tag-badge') || []).find(tag => tag.textContent.replace('×', '').trim() === `#${customTag}`);
                const listTag = findTag(listCard);
                const listLabelSeparated = listCard?.querySelector('.word-meaning .part-of-speech-label')?.textContent === partOfSpeech
                  && !Array.from(listCard?.querySelectorAll('.word-tags .tag-badge') || []).some(tag => tag.textContent.includes(partOfSpeech))
                  && !!listTag?.querySelector('.remove-tag-x');
                app.showDetailModal(wordId);
                const detailLabelSeparated = document.querySelector('#detailMeaning .part-of-speech-label')?.textContent === partOfSpeech
                  && !Array.from(document.querySelectorAll('#detailTags .tag-badge')).some(tag => tag.textContent.includes(partOfSpeech))
                  && !!findTag(document.getElementById('detailTags'))?.querySelector('.remove-tag-x');
                app.reviewList = [word];
                app.currentReviewIndex = 0;
                app.renderCurrentCard();
                const reviewLabelSeparated = document.querySelector('#cardBackMeaning .part-of-speech-label')?.textContent === partOfSpeech
                  && !Array.from(document.querySelectorAll('#cardBackTags .tag-badge')).some(tag => tag.textContent.includes(partOfSpeech))
                  && !!findTag(document.getElementById('cardBackTags'))?.querySelector('.remove-tag-x');
                const similarProbe = document.createElement('div');
                similarProbe.innerHTML = app.renderSimilarBlockHtml([word], { id: 'taxonomy_probe_target', word: 'probe' });
                const similarLabelSeparated = similarProbe.querySelector('.similar-word-meaning .part-of-speech-label')?.textContent === partOfSpeech;
                listTag?.querySelector('.remove-tag-x')?.click();
                const updatedWord = app.words.find(item => String(item.id) === String(wordId));
                const customTagRemoved = !updatedWord.tags.includes(customTag) && updatedWord.partOfSpeech === partOfSpeech;
                const storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(item => String(item.id) === String(wordId));
                const persistedSeparately = !!storedWord && storedWord.partOfSpeech === partOfSpeech
                  && !storedWord.tags.includes(customTag) && !storedWord.tags.includes(partOfSpeech);

                app.words[wordIndex] = originalWord;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.saveData();
                app.renderWordList();
                app.closeDetailModal();
                return { listLabelSeparated, detailLabelSeparated, reviewLabelSeparated, similarLabelSeparated, customTagRemoved, persistedSeparately };
            """)
            self.assert_true(
                bool(taxonomy_label_and_custom_tags and all(taxonomy_label_and_custom_tags.values())),
                f"[{lang_name}] 浏览器词性/Tag-三视图独立显示且自定义 Tag 可删除持久化",
                f"词性 Label 与自定义 Tag 分离全流程失败: {taxonomy_label_and_custom_tags}",
            )

            similar_pronunciation_note_result = driver.execute_script("""
                const app = window.app;
                if (!Array.isArray(app.words) || app.words.length < 2) return null;
                const targetIndex = 0;
                const similarIndex = 1;
                const originalTarget = app.words[targetIndex];
                const originalSimilar = app.words[similarIndex];
                const originalReviewList = app.reviewList;
                const originalReviewIndex = app.currentReviewIndex;
                const noteText = '“发音”备注 <测试>：这是为了验证末尾备注优先缩短并显示省略号的很长文字';
                const layoutWord = '거들떠보다';
                try {
                  const target = JSON.parse(JSON.stringify(originalTarget));
                  const similar = JSON.parse(JSON.stringify(originalSimilar));
                  target.manualSimilarWordIds = [String(similar.id)];
                  target.hiddenSimilarWordIds = [];
                  target.autoSimilarWordIds = [];
                  similar.word = layoutWord;
                  similar.reading = '[거들떠보다]';
                  similar.pronunciationNote = noteText;
                  app.words[targetIndex] = target;
                  app.words[similarIndex] = similar;

                  const inspectPanel = host => {
                    const reading = host?.querySelector('.similar-word-reading');
                    const note = host?.querySelector('.similar-word-pronunciation-note');
                    const title = note?.closest('.similar-word-title');
                    const wordText = title?.querySelector('.similar-word-text');
                    const bottomEdges = [wordText, reading, note]
                      .filter(Boolean)
                      .map(element => {
                        const textRange = document.createRange();
                        textRange.selectNodeContents(element);
                        const firstLineRect = textRange.getClientRects()[0];
                        return firstLineRect ? firstLineRect.bottom : element.getBoundingClientRect().bottom;
                      });
                    const bottomSpread = bottomEdges.length === 3
                      ? Math.max(...bottomEdges) - Math.min(...bottomEdges)
                      : Number.POSITIVE_INFINITY;
                    const contentValid = !!reading && !!note
                      && !!title && !!wordText
                      && reading.nextElementSibling === note
                      && note.textContent === noteText
                      && note.tagName === 'SPAN'
                      && !note.hasAttribute('onclick')
                      && !note.querySelector('button, input, textarea')
                      && host.innerHTML.includes('&lt;测试&gt;');
                    return {
                      contentValid,
                      baselineAligned: !!title && getComputedStyle(title).alignItems === 'baseline',
                      bottomAligned: bottomSpread <= 4,
                      bottomSpread
                    };
                  };

                  const inspectNarrowLayout = host => {
                    const title = host?.querySelector('.similar-word-title');
                    const wordText = title?.querySelector('.similar-word-text');
                    const reading = title?.querySelector('.similar-word-reading');
                    const note = title?.querySelector('.similar-word-pronunciation-note');
                    if (!title || !wordText || !reading || !note) return {};
                    const textLineRects = element => {
                      const range = document.createRange();
                      range.selectNodeContents(element);
                      return Array.from(range.getClientRects());
                    };
                    const titleRect = title.getBoundingClientRect();
                    const wordRect = wordText.getBoundingClientRect();
                    const readingRect = reading.getBoundingClientRect();
                    const wordStyle = getComputedStyle(wordText);
                    const readingStyle = getComputedStyle(reading);
                    const noteStyle = getComputedStyle(note);
                    return {
                      wordSingleLine: textLineRects(wordText).length === 1 && wordStyle.whiteSpace === 'nowrap',
                      wordFullyVisible: wordText.textContent === layoutWord
                        && wordText.scrollWidth <= wordText.clientWidth + 1
                        && wordRect.left >= titleRect.left - 1
                        && wordRect.right <= titleRect.right + 1,
                      readingSingleLine: textLineRects(reading).length === 1 && readingStyle.whiteSpace === 'nowrap',
                      readingFullyVisible: reading.scrollWidth <= reading.clientWidth + 1
                        && readingRect.left >= titleRect.left - 1
                        && readingRect.right <= titleRect.right + 1,
                      fixedWordAndReading: wordStyle.flexShrink === '0' && readingStyle.flexShrink === '0',
                      noteActuallyShortened: note.clientWidth > 0 && note.scrollWidth > note.clientWidth + 1,
                      noteUsesEllipsis: noteStyle.flexShrink === '1'
                        && noteStyle.overflow === 'hidden'
                        && noteStyle.textOverflow === 'ellipsis'
                        && noteStyle.whiteSpace === 'nowrap'
                    };
                  };

                  app.showDetailModal(target.id);
                  const detailInspection = inspectPanel(document.getElementById('detailSimilarBlock'));

                  app.reviewList = [target];
                  app.currentReviewIndex = 0;
                  app.renderCurrentCard();
                  const reviewInspection = inspectPanel(document.getElementById('cardBackSimilarBlock'));

                  const narrowProbe = document.createElement('div');
                  narrowProbe.style.cssText = 'position:fixed;left:-10000px;top:0;width:440px;';
                  narrowProbe.innerHTML = app.renderSimilarBlockHtml([similar], target);
                  document.body.appendChild(narrowProbe);
                  const narrowLayout = inspectNarrowLayout(narrowProbe);
                  narrowProbe.remove();

                  const emptyProbe = document.createElement('div');
                  emptyProbe.innerHTML = app.renderSimilarBlockHtml([{...similar, pronunciationNote:'   '}], target);
                  const emptyNoteOmitted = !emptyProbe.querySelector('.similar-word-pronunciation-note');
                  return {
                    detailVisible: detailInspection.contentValid,
                    detailBaselineAligned: detailInspection.baselineAligned,
                    detailBottomAligned: detailInspection.bottomAligned,
                    detailBottomSpread: detailInspection.bottomSpread,
                    reviewVisible: reviewInspection.contentValid,
                    reviewBaselineAligned: reviewInspection.baselineAligned,
                    reviewBottomAligned: reviewInspection.bottomAligned,
                    reviewBottomSpread: reviewInspection.bottomSpread,
                    narrowWordSingleLine: narrowLayout.wordSingleLine,
                    narrowWordFullyVisible: narrowLayout.wordFullyVisible,
                    narrowReadingSingleLine: narrowLayout.readingSingleLine,
                    narrowReadingFullyVisible: narrowLayout.readingFullyVisible,
                    narrowFixedWordAndReading: narrowLayout.fixedWordAndReading,
                    narrowNoteActuallyShortened: narrowLayout.noteActuallyShortened,
                    narrowNoteUsesEllipsis: narrowLayout.noteUsesEllipsis,
                    emptyNoteOmitted
                  };
                } finally {
                  app.words[targetIndex] = originalTarget;
                  app.words[similarIndex] = originalSimilar;
                  app.reviewList = originalReviewList;
                  app.currentReviewIndex = originalReviewIndex;
                  app.closeDetailModal();
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(similar_pronunciation_note_result and all(
                    value for key, value in similar_pronunciation_note_result.items()
                    if not key.endswith("BottomSpread")
                )),
                f"[{lang_name}] 浏览器相近表达-完整词条单行优先且末尾发音备注安全缩短",
                f"相近表达发音备注的位置、转义、空值、只读展示或窄宽度收缩优先级异常：{similar_pronunciation_note_result}",
            )

            similar_manual_crud = driver.execute_script("""
                const app = window.app;
                const source = app.words[0];
                const candidates = app.words.filter(word => word && source && word.id !== source.id).slice(0, 8);
                if (!source || candidates.length < 7) return null;
                const originalAuto = source.autoSimilarWordIds;
                const originalManual = source.manualSimilarWordIds;
                const originalHidden = source.hiddenSimilarWordIds;
                const reverseOriginalState = words => words.map(word => ({
                  word,
                  manual: word.manualSimilarWordIds,
                  hidden: word.hiddenSimilarWordIds
                }));
                source.autoSimilarWordIds = candidates.slice(0, 3).map(word => String(word.id));
                source.manualSimilarWordIds = [];
                source.hiddenSimilarWordIds = [];
                const initial = candidates[0];
                const addTargets = candidates.slice(3, 7);
                const scrollQuery = 'similar-scroll-regression';
                const originalMeanings = candidates.map(word => ({word, meaning: word.meaning}));
                candidates.forEach(word => { word.meaning = `${word.meaning || ''} ${scrollQuery}`; });
                const reverseOriginal = reverseOriginalState([initial].concat(addTargets));
                const automaticSnapshotIgnored = app.getSimilarWords(source, 3).length === 0;
                app.addSimilarWord(source.id, initial.id);
                app.showDetailModal(source.id);
                const panel = document.querySelector('#detailSimilarBlock .similar-words-container');
                const addButton = panel && panel.querySelector('.similar-panel-add-btn');
                const removeButton = panel && panel.querySelector('.similar-word-remove-btn');
                if (!panel || !addButton || !removeButton) return null;
                addButton.click();
                const picker = panel.querySelector('.similar-word-picker');
                const input = panel.querySelector('.similar-word-search-input');
                input.value = addTargets[0].word;
                input.dispatchEvent(new Event('input', { bubbles: true }));
                const hasLibraryResult = Array.from(panel.querySelectorAll('.similar-word-search-result strong')).some(node => node.textContent === addTargets[0].word);
                input.value = initial.word;
                input.dispatchEvent(new Event('input', { bubbles: true }));
                const existingResultButton = Array.from(panel.querySelectorAll('.similar-word-search-result')).find(button => button.querySelector('strong')?.textContent === initial.word);
                const existingResultDisabled = !!existingResultButton && existingResultButton.disabled && existingResultButton.getAttribute('aria-disabled') === 'true';
                const existingResultLabeled = !!existingResultButton && existingResultButton.querySelector('.similar-word-added-badge')?.textContent === '已添加';
                const beforeDeleteCount = app.getSimilarWords(source, 3).length;
                app.removeSimilarWord(source.id, initial.id);
                const afterDeleteIds = app.getSimilarWords(source, 3).map(word => String(word.id));
                const afterRepeatedReadIds = app.getSimilarWords(source, 3).map(word => String(word.id));
                const deleteLeavesGap = beforeDeleteCount === 1 && afterDeleteIds.length === 0;
                const noAutomaticRefill = JSON.stringify(afterDeleteIds) === JSON.stringify(afterRepeatedReadIds) && !afterDeleteIds.includes(String(initial.id));
                const initialDeleteRemovedReverse = !app.getSimilarWords(initial, 3).some(item => item.id === source.id);
                const initialDeleteHiddenBothWays = (source.hiddenSimilarWordIds || []).map(String).includes(String(initial.id))
                  && (initial.hiddenSimilarWordIds || []).map(String).includes(String(source.id));
                const freshPanel = document.querySelector('#detailSimilarBlock .similar-words-container');
                const freshAddButton = freshPanel?.querySelector('.similar-panel-add-btn');
                freshAddButton?.click();
                const firstInput = freshPanel?.querySelector('.similar-word-search-input');
                if (firstInput) {
                  firstInput.value = scrollQuery;
                  firstInput.dispatchEvent(new Event('input', { bubbles: true }));
                }
                const firstResults = freshPanel?.querySelector('.similar-word-search-results');
                if (firstResults) firstResults.scrollTop = Math.min(60, Math.max(0, firstResults.scrollHeight - firstResults.clientHeight));
                const firstScrollBefore = firstResults?.scrollTop || 0;
                const firstResultButton = Array.from(freshPanel?.querySelectorAll('.similar-word-search-result') || []).find(button => button.querySelector('strong')?.textContent === addTargets[0].word);
                firstResultButton?.click();
                const panelAfterFirst = document.querySelector('#detailSimilarBlock .similar-words-container');
                const pickerAfterFirst = panelAfterFirst?.querySelector('.similar-word-picker');
                const inputAfterFirst = panelAfterFirst?.querySelector('.similar-word-search-input');
                const firstResultsAfter = panelAfterFirst?.querySelector('.similar-word-search-results');
                const firstSelectionKeptScroll = firstScrollBefore > 0 && firstResultsAfter?.scrollTop === firstScrollBefore;
                const firstSelectionStayedOpen = !!pickerAfterFirst
                  && pickerAfterFirst.classList.contains('active')
                  && inputAfterFirst?.value === scrollQuery
                  && !!panelAfterFirst.querySelector('.similar-word-search-result.is-added[disabled]');
                if (firstResultsAfter) firstResultsAfter.scrollTop = Math.min(90, Math.max(0, firstResultsAfter.scrollHeight - firstResultsAfter.clientHeight));
                const secondScrollBefore = firstResultsAfter?.scrollTop || 0;
                const secondResultButton = Array.from(panelAfterFirst?.querySelectorAll('.similar-word-search-result') || []).find(button => button.querySelector('strong')?.textContent === addTargets[1].word);
                secondResultButton?.click();
                const panelAfterSecond = document.querySelector('#detailSimilarBlock .similar-words-container');
                const pickerAfterSecond = panelAfterSecond?.querySelector('.similar-word-picker');
                const inputAfterSecond = panelAfterSecond?.querySelector('.similar-word-search-input');
                const secondResultsAfter = panelAfterSecond?.querySelector('.similar-word-search-results');
                const secondSelectionKeptScroll = secondScrollBefore > 0 && secondResultsAfter?.scrollTop === secondScrollBefore;
                const secondSelectionStayedOpen = !!pickerAfterSecond
                  && pickerAfterSecond.classList.contains('active')
                  && inputAfterSecond?.value === scrollQuery
                  && (source.manualSimilarWordIds || []).map(String).includes(String(addTargets[0].id))
                  && (source.manualSimilarWordIds || []).map(String).includes(String(addTargets[1].id));
                const continuousMultiSelect = firstSelectionStayedOpen && secondSelectionStayedOpen && firstSelectionKeptScroll && secondSelectionKeptScroll;
                addTargets.slice(2).forEach(word => app.addSimilarWord(source.id, word.id));
                const afterUnlimitedAdd = app.getSimilarWords(source, 3);
                const addedPersisted = addTargets.every(word => (source.manualSimilarWordIds || []).map(String).includes(String(word.id)));
                const addedVisible = addTargets.every(word => afterUnlimitedAdd.some(item => item.id === word.id));
                const manualUnlimited = afterUnlimitedAdd.length === 4;
                const reversePersisted = addTargets.every(word => (word.manualSimilarWordIds || []).map(String).includes(String(source.id)));
                const reverseVisible = addTargets.every(word => app.getSimilarWords(word, 3).some(item => item.id === source.id));
                const hiddenPersisted = (source.hiddenSimilarWordIds || []).map(String).includes(String(initial.id));
                app.removeSimilarWord(source.id, addTargets[0].id);
                const bidirectionalDeleteRemovedReverse = !app.getSimilarWords(addTargets[0], 3).some(item => item.id === source.id);
                const bidirectionalDeleteHiddenBothWays = (source.hiddenSimilarWordIds || []).map(String).includes(String(addTargets[0].id))
                  && (addTargets[0].hiddenSimilarWordIds || []).map(String).includes(String(source.id));
                if (originalAuto === undefined) delete source.autoSimilarWordIds; else source.autoSimilarWordIds = originalAuto;
                if (originalManual === undefined) delete source.manualSimilarWordIds; else source.manualSimilarWordIds = originalManual;
                if (originalHidden === undefined) delete source.hiddenSimilarWordIds; else source.hiddenSimilarWordIds = originalHidden;
                reverseOriginal.forEach(({word, manual, hidden}) => {
                  if (manual === undefined) delete word.manualSimilarWordIds; else word.manualSimilarWordIds = manual;
                  if (hidden === undefined) delete word.hiddenSimilarWordIds; else word.hiddenSimilarWordIds = hidden;
                });
                originalMeanings.forEach(({word, meaning}) => { word.meaning = meaning; });
                app.saveData();
                app.refreshSimilarWordPanels(source.id);
                return {
                  pickerOpened: !!picker && picker.classList.contains('active'),
                  automaticSnapshotIgnored,
                  continuousMultiSelect,
                  hasLibraryResult,
                  existingResultDisabled,
                  existingResultLabeled,
                  deleteLeavesGap,
                  noAutomaticRefill,
                  initialDeleteRemovedReverse,
                  initialDeleteHiddenBothWays,
                  addedPersisted,
                  addedVisible,
                  manualUnlimited,
                  reversePersisted,
                  reverseVisible,
                  bidirectionalDeleteRemovedReverse,
                  bidirectionalDeleteHiddenBothWays,
                  hiddenPersisted,
                };
            """)
            self.assert_true(
                bool(similar_manual_crud and all(similar_manual_crud.values())),
                f"[{lang_name}] 浏览器相近表达-自动快照失效、删除留空、＋库内搜索及人工添加不限量全流程",
                f"相近表达手动增删真实交互失败: {similar_manual_crud}",
            )

            similar_word_durable_runtime = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const source = app?.words?.[0];
                  const existingIds = new Set(source ? app.getSimilarWords(source, Number.POSITIVE_INFINITY).map(word => String(word.id)) : []);
                  const target = app?.words?.find(word => source && word && String(word.id) !== String(source.id) && !existingIds.has(String(word.id)));
                  if (!app || !source || !target) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const sourceId = String(source.id);
                  const targetId = String(target.id);
                  const originalWordsJson = JSON.stringify(app.words);
                  const originalStorage = localStorage.getItem(app.STORAGE_KEY);
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                  const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  let result = null;
                  try {
                    storagePrototype.setItem = function(key, value) {
                      if (key === app.STORAGE_KEY || key === app.PENDING_CLOUD_KEY) {
                        throw new DOMException('模拟相近表达 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };
                    const toast = document.getElementById('toast');
                    if (toast) toast.textContent = '';
                    const fallbackPromise = app.addSimilarWord(sourceId, targetId);
                    const guardedDuringFallback = app._similarWordMutationInFlight === true;
                    const repeatedMutationBlocked = app.addSimilarWord(sourceId, targetId) === false;
                    const fallbackSaved = await Promise.resolve(fallbackPromise) === true;
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const durableSource = durableSnapshot?.words?.find(word => String(word.id) === sourceId);
                    const durableTarget = durableSnapshot?.words?.find(word => String(word.id) === targetId);
                    const indexedDbConfirmed = durableSource?.manualSimilarWordIds?.map(String).includes(targetId)
                      && durableTarget?.manualSimilarWordIds?.map(String).includes(sourceId);
                    const noFalseFailureToast = !String(toast?.textContent || '').includes('保存失败');
                    const guardReleased = app._similarWordMutationInFlight !== true;

                    app.words = JSON.parse(originalWordsJson);
                    SafeStorage.setItem(app.STORAGE_KEY, originalWordsJson);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    const wordsBeforeDoubleFailure = JSON.stringify(app.words);
                    const pendingBeforeDoubleFailure = JSON.stringify(app.getPendingCloudChanges());
                    app.queueDurableSnapshot = () => Promise.resolve(false);
                    if (toast) toast.textContent = '';
                    const doubleFailureRejected = await Promise.resolve(app.addSimilarWord(sourceId, targetId)) === false;
                    const doubleFailureRolledBack = JSON.stringify(app.words) === wordsBeforeDoubleFailure
                      && JSON.stringify(app.getPendingCloudChanges()) === pendingBeforeDoubleFailure;
                    const doubleFailureReported = String(toast?.textContent || '').includes('localStorage 与 IndexedDB 均未能持久保存');
                    result = {
                      guardedDuringFallback,
                      repeatedMutationBlocked,
                      fallbackSaved,
                      indexedDbConfirmed,
                      noFalseFailureToast,
                      guardReleased,
                      doubleFailureRejected,
                      doubleFailureRolledBack,
                      doubleFailureReported,
                    };
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    app._similarWordMutationInFlight = false;
                    app.words = JSON.parse(originalWordsJson);
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.renderWordList();
                    app.updateStats();
                    app.closeDetailModal();
                  }
                  done(result);
                })().catch(error => done({ error: String(error?.message || error) }));
            """)
            self.assert_true(
                bool(similar_word_durable_runtime and not similar_word_durable_runtime.get("error") and all(similar_word_durable_runtime.values())),
                f"[{lang_name}] 浏览器相近表达＋-localStorage 失败等待 IndexedDB 且双层失败原子回滚",
                f"相近表达直接变更的备用保存、防重复或失败回滚异常: {similar_word_durable_runtime}",
            )

            similar_card_sort = driver.execute_script("""
                const app = window.app;
                const source = app.words[0];
                const candidates = app.words.filter(word => word && source && word.id !== source.id).slice(0, 3);
                if (!source || candidates.length < 3) return null;
                const snapshots = [source, ...candidates].map(word => ({word, data:JSON.parse(JSON.stringify(word))}));
                const originalReviewList = app.reviewList;
                const originalReviewIndex = app.currentReviewIndex;
                const restoreWord = ({word, data}) => {
                  Object.keys(word).forEach(key => delete word[key]);
                  Object.assign(word, data);
                };
                try {
                  source.manualSimilarWordIds = candidates.map(word => String(word.id));
                  source.hiddenSimilarWordIds = [];
                  candidates.forEach(word => {
                    word.manualSimilarWordIds = [...new Set([...(word.manualSimilarWordIds || []).map(String), String(source.id)])];
                    word.hiddenSimilarWordIds = (word.hiddenSimilarWordIds || []).map(String).filter(id => id !== String(source.id));
                  });
                  app.saveData();
                  const reverseOrderBefore = candidates.map(word => JSON.stringify(word.manualSimilarWordIds || []));
                  app.showDetailModal(source.id);
                  const detailList = document.querySelector('#detailSimilarBlock .similar-word-list');
                  const initialCards = Array.from(detailList?.querySelectorAll('.similar-word-chip') || []);
                  if (!detailList || initialCards.length !== 3) return null;
                  detailList.scrollIntoView({block:'center'});
                  const first = initialCards[0];
                  const second = initialCards[1];
                  const firstRect = first.getBoundingClientRect();
                  const secondRect = second.getBoundingClientRect();
                  const directCardWiring = first.getAttribute('onpointerdown')?.includes('startSimilarWordSort')
                    && first.getAttribute('ontouchstart')?.includes('startSimilarWordTouchSort')
                    && !detailList.querySelector('.similar-word-drag-handle, .similar-drag-handle');
                  first.dispatchEvent(new PointerEvent('pointerdown', {
                    bubbles:true, pointerId:731, pointerType:'mouse', button:0, buttons:1,
                    clientX:firstRect.left + Math.min(24, firstRect.width / 2), clientY:firstRect.top + Math.min(24, firstRect.height / 2)
                  }));
                  const pointerStateCreated = !!app._similarWordSortState && app._similarWordSortState.card === first;
                  const pointerMoved = app.moveSimilarWordSort({
                    pointerId:731,
                    clientX:secondRect.left + Math.min(24, secondRect.width / 2),
                    clientY:secondRect.bottom - 2,
                    preventDefault(){}, stopPropagation(){}
                  });
                  const pointerFinished = app.finishSimilarWordSort({pointerId:731});
                  const expectedDetailOrder = [String(candidates[1].id), String(candidates[0].id), String(candidates[2].id)];
                  const detailOrder = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).map(card => String(card.dataset.similarWordId));
                  const detailDragPersisted = pointerStateCreated && pointerMoved && pointerFinished
                    && JSON.stringify(detailOrder) === JSON.stringify(expectedDetailOrder)
                    && JSON.stringify((source.manualSimilarWordIds || []).map(String)) === JSON.stringify(expectedDetailOrder);

                  const storedAfterDetail = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  const localStoragePersisted = JSON.stringify((storedAfterDetail?.manualSimilarWordIds || []).map(String)) === JSON.stringify(expectedDetailOrder);
                  const refreshedDetailKeptOrder = JSON.stringify(app.getSimilarWords(source).map(word => String(word.id))) === JSON.stringify(expectedDetailOrder);
                  const detailStatusButton = document.querySelector('#detailSimilarBlock .similar-word-status-btn');
                  const statusCard = detailStatusButton?.closest('.similar-word-chip');
                  const internalControlBlocked = !!detailStatusButton && app.startSimilarWordSort({
                    target:detailStatusButton, currentTarget:statusCard, pointerType:'mouse', button:0,
                    preventDefault(){}, stopPropagation(){}
                  }, source.id) === false && !app._similarWordSortState;

                  const touchCard = document.querySelector('#detailSimilarBlock .similar-word-chip');
                  const touchStarted = !!touchCard && app.startSimilarWordTouchSort({
                    target:touchCard.querySelector('.similar-word-text'), currentTarget:touchCard,
                    touches:[{identifier:912, clientX:10, clientY:10}]
                  }, source.id) === true && app._similarWordSortState?.inputType === 'touch';
                  app.finishSimilarWordSort(null, true);
                  const touchCancelledCleanly = !app._similarWordSortState;

                  app.reviewList = [source];
                  app.currentReviewIndex = 0;
                  app.renderCurrentCard();
                  const reviewList = document.querySelector('#cardBackSimilarBlock .similar-word-list');
                  const reviewBefore = Array.from(reviewList?.querySelectorAll('.similar-word-chip') || []).map(card => String(card.dataset.similarWordId));
                  const reviewFirst = reviewList?.querySelector('.similar-word-chip');
                  reviewFirst?.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowDown', bubbles:true, cancelable:true}));
                  const expectedReviewOrder = [String(candidates[0].id), String(candidates[1].id), String(candidates[2].id)];
                  const reviewAfter = Array.from(document.querySelectorAll('#cardBackSimilarBlock .similar-word-chip')).map(card => String(card.dataset.similarWordId));
                  const detailAfterReview = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).map(card => String(card.dataset.similarWordId));
                  const reviewAndDetailSynchronized = JSON.stringify(reviewBefore) === JSON.stringify(expectedDetailOrder)
                    && JSON.stringify(reviewAfter) === JSON.stringify(expectedReviewOrder)
                    && JSON.stringify(detailAfterReview) === JSON.stringify(expectedReviewOrder)
                    && JSON.stringify((source.manualSimilarWordIds || []).map(String)) === JSON.stringify(expectedReviewOrder);
                  const reverseOrderIndependent = candidates.every((word, index) => JSON.stringify(word.manualSimilarWordIds || []) === reverseOrderBefore[index]);
                  return {
                    directCardWiring:!!directCardWiring,
                    pointerStateCreated,
                    detailDragPersisted,
                    localStoragePersisted,
                    refreshedDetailKeptOrder,
                    internalControlBlocked,
                    touchStarted,
                    touchCancelledCleanly,
                    reviewAndDetailSynchronized,
                    reverseOrderIndependent
                  };
                } finally {
                  snapshots.forEach(restoreWord);
                  app.reviewList = originalReviewList;
                  app.currentReviewIndex = originalReviewIndex;
                  app.finishSimilarWordSort(null, true);
                  app.saveData();
                  app.closeDetailModal();
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(similar_card_sort and all(similar_card_sort.values())),
                f"[{lang_name}] 浏览器相近表达排序-详情整卡拖动、复习重排、持久化与双视图同步",
                f"相近表达整卡排序全流程失败: {similar_card_sort}",
            )

            modal_similar_card_sort = driver.execute_script("""
                const app = window.app;
                const source = app.words[0];
                const candidates = app.words.filter(word => word && source && word.id !== source.id).slice(0, 3);
                if (!source || candidates.length < 3) return null;
                const originalWords = JSON.parse(JSON.stringify(app.words));
                const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                try {
                  source.manualSimilarWordIds = candidates.map(word => String(word.id));
                  source.hiddenSimilarWordIds = [];
                  candidates.forEach(word => {
                    word.manualSimilarWordIds = [...new Set([...(word.manualSimilarWordIds || []).map(String), String(source.id)])];
                    word.hiddenSimilarWordIds = (word.hiddenSimilarWordIds || []).map(String).filter(id => id !== String(source.id));
                  });
                  app.saveData();
                  app.savePendingCloudChanges({});
                  const originalOrder = candidates.map(word => String(word.id));
                  const reverseOrderBefore = candidates.map(word => JSON.stringify(word.manualSimilarWordIds || []));
                  const storedBeforeDraft = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));

                  app.openWordModal(source);
                  const list = document.getElementById('modalSelectedSimilarWords');
                  const initialCards = Array.from(list?.querySelectorAll('.modal-draft-selected-word') || []);
                  if (!list || initialCards.length !== 3) return null;
                  list.scrollIntoView({block:'center'});
                  const first = initialCards[0];
                  const second = initialCards[1];
                  const firstRect = first.getBoundingClientRect();
                  const secondRect = second.getBoundingClientRect();
                  const directCardWiring = first.getAttribute('onpointerdown')?.includes('startModalSimilarWordSort')
                    && first.getAttribute('ontouchstart')?.includes('startModalSimilarWordTouchSort')
                    && first.getAttribute('onkeydown')?.includes('handleModalSimilarWordSortKey')
                    && !list.querySelector('.modal-similar-word-drag-handle, .similar-word-drag-handle');

                  first.dispatchEvent(new PointerEvent('pointerdown', {
                    bubbles:true, pointerId:831, pointerType:'mouse', button:0, buttons:1,
                    clientX:firstRect.left + Math.min(24, firstRect.width / 2), clientY:firstRect.top + Math.min(24, firstRect.height / 2)
                  }));
                  const pointerStateCreated = app._similarWordSortState?.mode === 'modal-draft'
                    && app._similarWordSortState?.card === first;
                  const pointerMoved = app.moveSimilarWordSort({
                    pointerId:831,
                    clientX:secondRect.left + Math.min(24, secondRect.width / 2),
                    clientY:secondRect.bottom - 2,
                    preventDefault(){}, stopPropagation(){}
                  });
                  const pointerFinished = app.finishSimilarWordSort({pointerId:831});
                  const expectedPointerOrder = [String(candidates[1].id), String(candidates[0].id), String(candidates[2].id)];
                  const pointerDomOrder = Array.from(list.querySelectorAll('.modal-draft-selected-word')).map(card => String(card.dataset.similarWordId));
                  const pointerDraftUpdated = pointerStateCreated && pointerMoved && pointerFinished
                    && JSON.stringify(pointerDomOrder) === JSON.stringify(expectedPointerOrder)
                    && JSON.stringify((app.editingModalSimilarWordIds || []).map(String)) === JSON.stringify(expectedPointerOrder);
                  const sourceUnchangedBeforeSave = JSON.stringify((source.manualSimilarWordIds || []).map(String)) === JSON.stringify(originalOrder);
                  const storedDuringDraft = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  const storageUnchangedBeforeSave = JSON.stringify((storedBeforeDraft?.manualSimilarWordIds || []).map(String)) === JSON.stringify(originalOrder)
                    && JSON.stringify((storedDuringDraft?.manualSimilarWordIds || []).map(String)) === JSON.stringify(originalOrder)
                    && JSON.stringify(app.getPendingCloudChanges()) === JSON.stringify({});

                  const removeButton = list.querySelector('.similar-word-remove-btn');
                  const removeCard = removeButton?.closest('.modal-draft-selected-word');
                  const internalControlBlocked = !!removeButton && app.startModalSimilarWordSort({
                    target:removeButton, currentTarget:removeCard, pointerType:'mouse', button:0,
                    preventDefault(){}, stopPropagation(){}
                  }) === false && !app._similarWordSortState;

                  const touchCard = list.querySelector('.modal-draft-selected-word');
                  const touchStarted = !!touchCard && app.startModalSimilarWordTouchSort({
                    target:touchCard.querySelector('.modal-draft-selected-word-title'), currentTarget:touchCard,
                    touches:[{identifier:913, clientX:10, clientY:10}]
                  }) === true && app._similarWordSortState?.mode === 'modal-draft'
                    && app._similarWordSortState?.inputType === 'touch';
                  app.finishSimilarWordSort(null, true);
                  const touchCancelledCleanly = !app._similarWordSortState;

                  const keyboardCard = list.querySelectorAll('.modal-draft-selected-word')[2];
                  keyboardCard?.dispatchEvent(new KeyboardEvent('keydown', {key:'ArrowUp', bubbles:true, cancelable:true}));
                  const expectedFinalOrder = [String(candidates[1].id), String(candidates[2].id), String(candidates[0].id)];
                  const keyboardDomOrder = Array.from(list.querySelectorAll('.modal-draft-selected-word')).map(card => String(card.dataset.similarWordId));
                  const keyboardDraftUpdated = JSON.stringify(keyboardDomOrder) === JSON.stringify(expectedFinalOrder)
                    && JSON.stringify((app.editingModalSimilarWordIds || []).map(String)) === JSON.stringify(expectedFinalOrder)
                    && JSON.stringify((source.manualSimilarWordIds || []).map(String)) === JSON.stringify(originalOrder);

                  document.getElementById('saveWordBtn')?.click();
                  const savedSource = app.words.find(word => String(word.id) === String(source.id));
                  const storedAfterSave = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  const saveCommittedDraft = document.getElementById('wordModal')?.classList.contains('active') === false
                    && JSON.stringify((savedSource?.manualSimilarWordIds || []).map(String)) === JSON.stringify(expectedFinalOrder)
                    && JSON.stringify((storedAfterSave?.manualSimilarWordIds || []).map(String)) === JSON.stringify(expectedFinalOrder);
                  const reverseOrderIndependent = candidates.every((word, index) => JSON.stringify(word.manualSimilarWordIds || []) === reverseOrderBefore[index]);

                  return {
                    directCardWiring:!!directCardWiring,
                    pointerStateCreated,
                    pointerDraftUpdated,
                    sourceUnchangedBeforeSave,
                    storageUnchangedBeforeSave,
                    internalControlBlocked,
                    touchStarted,
                    touchCancelledCleanly,
                    keyboardDraftUpdated,
                    saveCommittedDraft,
                    reverseOrderIndependent
                  };
                } finally {
                  app.finishSimilarWordSort(null, true);
                  app.words = originalWords;
                  app.saveData();
                  app.savePendingCloudChanges(originalPending);
                  app.closeWordModal();
                  app.renderWordList();
                }
            """)
            self.assert_true(
                bool(modal_similar_card_sort and all(modal_similar_card_sort.values())),
                f"[{lang_name}] 浏览器相近表达排序-编辑弹窗整卡拖动先改草稿并在保存后持久化",
                f"编辑弹窗相近表达整卡排序全流程失败: {modal_similar_card_sort}",
            )

            backspace_search_guard = None
            try:
                backspace_setup = driver.execute_script("""
                    const app = window.app;
                    const source = app.words[0];
                    const candidate = app.words.find(word => source && word.id !== source.id);
                    if (!source || !candidate) return null;
                    app.showDetailModal(source.id);
                    const addButton = document.querySelector('#detailSimilarBlock .similar-panel-add-btn');
                    addButton?.click();
                    const input = document.querySelector('#detailSimilarBlock .similar-word-search-input');
                    if (!input) return null;
                    input.value = String(candidate.word || '搜索测试');
                    input.dispatchEvent(new Event('input', { bubbles: true }));
                    input.focus();
                    input.select();
                    window.__similarBackspaceBubbleHit = false;
                    window.__similarBackspaceBubbleProbe = event => {
                      if (event.key !== 'Backspace') return;
                      window.__similarBackspaceBubbleHit = true;
                      app.closeDetailModal();
                    };
                    document.addEventListener('keydown', window.__similarBackspaceBubbleProbe);
                    return {
                      modalOpen: document.getElementById('detailModal')?.classList.contains('active') === true,
                      pickerOpen: input.closest('.similar-word-picker')?.classList.contains('active') === true,
                      allSelected: input.selectionStart === 0 && input.selectionEnd === input.value.length && input.value.length > 0
                    };
                """)
                if backspace_setup and all(backspace_setup.values()):
                    detail_search_input = driver.find_element(By.CSS_SELECTOR, '#detailSimilarBlock .similar-word-search-input')
                    detail_search_input.send_keys(Keys.BACKSPACE)
                    backspace_search_guard = driver.execute_script("""
                        const input = document.querySelector('#detailSimilarBlock .similar-word-search-input');
                        const detailModal = document.getElementById('detailModal');
                        return {
                          textCleared: input?.value === '',
                          modalStayedOpen: detailModal?.classList.contains('active') === true,
                          pickerStayedOpen: input?.closest('.similar-word-picker')?.classList.contains('active') === true,
                          focusStayedInSearch: document.activeElement === input,
                          bubbleBlocked: window.__similarBackspaceBubbleHit === false,
                          emptyHintShown: !!input?.parentElement?.querySelector('.similar-word-search-hint')
                        };
                    """)
            finally:
                driver.execute_script("""
                    if (window.__similarBackspaceBubbleProbe) {
                      document.removeEventListener('keydown', window.__similarBackspaceBubbleProbe);
                    }
                    delete window.__similarBackspaceBubbleProbe;
                    delete window.__similarBackspaceBubbleHit;
                    window.app?.closeDetailModal();
                """)
            self.assert_true(
                bool(backspace_search_guard and all(backspace_search_guard.values())),
                f"[{lang_name}] 浏览器相近表达搜索-鼠标全选文字后 Backspace 只清空且弹窗/下拉/焦点保持",
                f"相近表达搜索 Backspace 防误关闭失败: {backspace_search_guard}",
            )

            similar_status_toggle = driver.execute_script("""
                const app = window.app;
                const source = app.words[0];
                const target = app.words.find(word => source && word.id !== source.id);
                if (!source || !target) return null;
                const originalSourceManual = source.manualSimilarWordIds;
                const originalSourceHidden = source.hiddenSimilarWordIds;
                const originalTargetManual = target.manualSimilarWordIds;
                const originalTargetHidden = target.hiddenSimilarWordIds;
                app.addSimilarWord(source.id, target.id);
                const initialMastered = Boolean(target.mastered);
                app.showDetailModal(source.id);
                const chip = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).find(node =>
                  node.querySelector('.similar-word-text')?.textContent === target.word
                );
                const statusButton = chip && chip.querySelector('.similar-word-status-btn');
                const rating = chip && chip.querySelector('.similar-word-rating');
                if (!chip || !statusButton || !rating) return null;
                const statusBeforeRating = statusButton.nextElementSibling === rating;
                const currentDetailBefore = app.currentDetailWordId;
                statusButton.click();
                const toggled = Boolean(target.mastered) === !initialMastered;
                const textUpdated = statusButton.textContent.trim() === (target.mastered ? '✅ 已掌握' : '🔄 学习中');
                const ariaUpdated = statusButton.getAttribute('aria-pressed') === (target.mastered ? 'true' : 'false');
                const clickStayedOnSource = app.currentDetailWordId === currentDetailBefore;
                const storedWords = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]');
                const storedTarget = storedWords.find(word => String(word.id) === String(target.id));
                const persisted = storedTarget && Boolean(storedTarget.mastered) === Boolean(target.mastered);
                statusButton.click();
                const restored = Boolean(target.mastered) === initialMastered;
                if (originalSourceManual === undefined) delete source.manualSimilarWordIds; else source.manualSimilarWordIds = originalSourceManual;
                if (originalSourceHidden === undefined) delete source.hiddenSimilarWordIds; else source.hiddenSimilarWordIds = originalSourceHidden;
                if (originalTargetManual === undefined) delete target.manualSimilarWordIds; else target.manualSimilarWordIds = originalTargetManual;
                if (originalTargetHidden === undefined) delete target.hiddenSimilarWordIds; else target.hiddenSimilarWordIds = originalTargetHidden;
                app.saveData();
                return {statusBeforeRating, toggled, textUpdated, ariaUpdated, clickStayedOnSource, persisted, restored};
            """)
            self.assert_true(
                bool(similar_status_toggle and all(similar_status_toggle.values())),
                f"[{lang_name}] 浏览器相近表达-状态按钮位于星级左侧且点击切换、持久化与原位同步完整",
                f"相近表达状态切换真实交互失败: {similar_status_toggle}",
            )

            mastered_status_durable_runtime = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const target = app?.words?.[0];
                  if (!app || !target) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const targetId = String(target.id);
                  const originalMastered = Boolean(target.mastered);
                  const originalWordsJson = JSON.stringify(app.words);
                  const originalStorage = localStorage.getItem(app.STORAGE_KEY);
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                  const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  let result = null;
                  try {
                    app.showDetailModal(targetId);
                    const detailButton = document.getElementById('detailMasteredBtn');
                    storagePrototype.setItem = function(key, value) {
                      if (key === app.STORAGE_KEY || key === app.PENDING_CLOUD_KEY) {
                        throw new DOMException('模拟学习状态 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };
                    const toast = document.getElementById('toast');
                    if (toast) toast.textContent = '';
                    const fallbackPromise = app.toggleMastered(targetId);
                    const guardActive = app._masteredMutationInFlight === true;
                    const controlsLocked = detailButton?.disabled === true && detailButton?.getAttribute('aria-busy') === 'true';
                    const repeatedToggleBlocked = app.toggleMastered(targetId) === false;
                    const fallbackSaved = await Promise.resolve(fallbackPromise) === true;
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const durableWord = durableSnapshot?.words?.find(word => String(word.id) === targetId);
                    const indexedDbConfirmed = Boolean(durableWord?.mastered) === !originalMastered;
                    const refreshedWord = app.words.find(word => String(word.id) === targetId);
                    const refreshedDetailButton = document.getElementById('detailMasteredBtn');
                    const viewsSynchronized = Boolean(refreshedWord?.mastered) === !originalMastered
                      && refreshedDetailButton?.getAttribute('aria-pressed') === (!originalMastered ? 'true' : 'false')
                      && refreshedDetailButton?.disabled === false
                      && !refreshedDetailButton?.hasAttribute('aria-busy');
                    const noFalseFailureToast = !String(toast?.textContent || '').includes('保存失败');
                    const guardReleased = app._masteredMutationInFlight !== true;

                    app.words = JSON.parse(originalWordsJson);
                    SafeStorage.setItem(app.STORAGE_KEY, originalWordsJson);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    app.syncMasteredWidgets(targetId);
                    const wordsBeforeDoubleFailure = JSON.stringify(app.words);
                    const pendingBeforeDoubleFailure = JSON.stringify(app.getPendingCloudChanges());
                    app.queueDurableSnapshot = () => Promise.resolve(false);
                    if (toast) toast.textContent = '';
                    const doubleFailureRejected = await Promise.resolve(app.toggleMastered(targetId)) === false;
                    const rolledBackWord = app.words.find(word => String(word.id) === targetId);
                    const doubleFailureRolledBack = JSON.stringify(app.words) === wordsBeforeDoubleFailure
                      && JSON.stringify(app.getPendingCloudChanges()) === pendingBeforeDoubleFailure
                      && Boolean(rolledBackWord?.mastered) === originalMastered;
                    const doubleFailureReported = String(toast?.textContent || '').includes('localStorage 与 IndexedDB 均未能持久保存');
                    result = {
                      guardActive,
                      controlsLocked,
                      repeatedToggleBlocked,
                      fallbackSaved,
                      indexedDbConfirmed,
                      viewsSynchronized,
                      noFalseFailureToast,
                      guardReleased,
                      doubleFailureRejected,
                      doubleFailureRolledBack,
                      doubleFailureReported,
                    };
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    app._masteredMutationInFlight = false;
                    app.words = JSON.parse(originalWordsJson);
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.renderWordList();
                    app.updateStats();
                    app.closeDetailModal();
                  }
                  done(result);
                })().catch(error => done({ error: String(error?.message || error) }));
            """)
            self.assert_true(
                bool(mastered_status_durable_runtime and not mastered_status_durable_runtime.get("error") and all(mastered_status_durable_runtime.values())),
                f"[{lang_name}] 浏览器学习状态-localStorage 失败等待 IndexedDB 且双层失败原子回滚",
                f"学习中/已掌握切换的备用保存、控件同步、防重复或失败回滚异常: {mastered_status_durable_runtime}",
            )

            user_note_lifecycle = driver.execute_script("""
                const app = window.app;
                const source = app.words[0];
                const target = app.words.find(word => source && word.id !== source.id);
                if (!source || !target) return null;
                const sourceId = source.id;
                const targetId = target.id;
                const originalSource = JSON.parse(JSON.stringify(source));
                const originalTarget = JSON.parse(JSON.stringify(target));
                const originalState = {
                  currentFilter: app.currentFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  ratingSort: app.ratingSort,
                  reviewList: app.reviewList,
                  currentReviewIndex: app.currentReviewIndex
                };
                app.addSimilarWord(source.id, target.id);
                const verticalGap = (upper, lower) => {
                  if (!upper || !lower) return Infinity;
                  return Math.max(0, lower.getBoundingClientRect().top - upper.getBoundingClientRect().bottom);
                };
                const isCompactNote = row => {
                  const display = row && row.querySelector('.user-note-display');
                  const text = row && row.querySelector('.user-note-text');
                  if (!row || !display || !text) return false;
                  const style = getComputedStyle(display);
                  const before = getComputedStyle(text, '::before').content;
                  const after = getComputedStyle(text, '::after').content;
                  const transparent = style.backgroundColor === 'rgba(0, 0, 0, 0)' || style.backgroundColor === 'transparent';
                  return transparent
                    && parseFloat(style.paddingTop) === 0
                    && parseFloat(style.paddingRight) === 0
                    && parseFloat(style.borderTopWidth) === 0
                    && row.getBoundingClientRect().height <= 22
                    && before.includes('【')
                    && after.includes('】');
                };
                source.userNote = '';
                source.pronunciationNote = '';
                source.tags = [];
                target.userNote = '';
                target.pronunciationNote = '';
                app.currentFilter = 'all';
                app.searchQuery = String(source.word || '').toLowerCase();
                app.currentPage = 1;
                app.renderWordList();

                const blankListCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(sourceId));
                const blankListCollapsed = !!blankListCard && !blankListCard.querySelector('.user-note-row');
                app.showDetailModal(sourceId);
                const detailSlot = document.getElementById('detailUserNote');
                const blankDetailCollapsed = detailSlot?.innerHTML === '' && getComputedStyle(detailSlot).display === 'none';
                const blankSimilarChip = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).find(chip =>
                  chip.querySelector('.similar-word-text')?.textContent === target.word
                );
                const blankSimilarCollapsed = !!blankSimilarChip && !blankSimilarChip.querySelector('.user-note-row');
                app.reviewList = [source];
                app.currentReviewIndex = 0;
                app.renderCurrentCard();
                const reviewSlot = document.getElementById('cardBackUserNote');
                const blankReviewCollapsed = reviewSlot?.innerHTML === '' && getComputedStyle(reviewSlot).display === 'none';
                const blankAddButton = blankListCard?.querySelector('.word-card-pronunciation-note-add-btn');
                const blankReading = blankListCard?.querySelector('.word-reading');
                const detailPronunciationControls = document.getElementById('detailPronunciationNoteControls');
                const detailPronunciationAddButton = detailPronunciationControls?.querySelector('.word-card-pronunciation-note-add-btn');
                const detailPronunciationRow = document.querySelector('#detailModal .detail-pronunciation-row');
                const detailTitleGroup = document.querySelector('#detailModal .detail-title-group');
                const inlineControlsScoped = !!blankAddButton
                  && blankReading?.nextElementSibling === blankAddButton
                  && !blankListCard.querySelector('.pronunciation-note-display, .pronunciation-note-delete-btn, .word-card-pronunciation-note-inline-input')
                  && document.getElementById('detailReading')?.nextElementSibling === detailPronunciationControls
                  && document.getElementById('detailReading')?.parentElement === detailPronunciationRow
                  && detailPronunciationControls?.parentElement === detailPronunciationRow
                  && !detailTitleGroup?.contains(document.getElementById('detailReading'))
                  && !!detailPronunciationAddButton
                  && !detailPronunciationControls?.querySelector('.pronunciation-note-display, .pronunciation-note-delete-btn, .word-card-pronunciation-note-inline-input')
                  && !document.querySelector('#flashcard .word-card-pronunciation-note-add-btn, .similar-word-chip .word-card-pronunciation-note-add-btn');

                app.showDetailModal(sourceId);
                document.getElementById('detailEditBtn')?.click();
                const noteInput = document.getElementById('inputUserNote');
                const editorOpenedBlank = document.getElementById('wordModal')?.classList.contains('active') === true && noteInput?.value === '';
                if (noteInput) noteInput.value = '我的自定义说明';
                app.saveWordFromForm();
                const savedSource = app.words.find(word => String(word.id) === String(sourceId));
                const savedViaModal = savedSource?.userNote === '我的自定义说明' && document.getElementById('wordModal')?.classList.contains('active') === false;
                const storedSource = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(sourceId));
                const persisted = storedSource?.userNote === '我的自定义说明';

                const listCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(sourceId));
                const listMeaning = listCard && listCard.querySelector('.word-meaning');
                const listRow = listCard && listCard.querySelector('.user-note-row');
                const listDisplayed = listMeaning?.nextElementSibling === listRow && listRow?.querySelector('.user-note-text')?.textContent === '我的自定义说明';
                const listExample = listCard && listCard.querySelector('.word-example-preview');
                const listNoteText = listRow && listRow.querySelector('.user-note-text');
                const listColorMatchesMeaning = !!listMeaning && !!listNoteText
                  && getComputedStyle(listMeaning).color === getComputedStyle(listNoteText).color;
                const meaningToNoteGap = verticalGap(listMeaning, listRow);
                const noteToExampleGap = listExample ? verticalGap(listRow, listExample) : 10;
                const listComfortableSpacing = isCompactNote(listRow)
                  && meaningToNoteGap >= 7 && meaningToNoteGap <= 9
                  && noteToExampleGap >= 9 && noteToExampleGap <= 11;
                const listFooter = listCard && listCard.querySelector('.word-footer');
                const listFooterStyle = listFooter && getComputedStyle(listFooter);
                const listAddTag = listFooter && listFooter.querySelector('.add-tag-btn');
                const listAction = listFooter && listFooter.querySelector('.action-btn');
                const listFooterCompact = !!listFooter && !!listFooterStyle && !!listAddTag && !!listAction
                  && listFooter.getBoundingClientRect().height <= 27
                  && Math.abs(parseFloat(listFooterStyle.marginTop || '0') - 6) <= 0.5
                  && Math.abs(parseFloat(listFooterStyle.paddingTop || '0') - 4) <= 0.5
                  && listAddTag.getBoundingClientRect().height <= 19
                  && listAction.getBoundingClientRect().height <= 22;
                app.showDetailModal(sourceId);
                const detailRow = detailSlot && detailSlot.querySelector('.user-note-row');
                const detailDisplayed = document.getElementById('detailMeaning')?.nextElementSibling === detailSlot && detailRow?.querySelector('.user-note-text')?.textContent === '我的自定义说明';
                const detailHeader = document.querySelector('#detailModal .modal-header');
                const detailMeaning = document.getElementById('detailMeaning');
                const detailCompact = isCompactNote(detailRow)
                  && verticalGap(detailHeader, detailMeaning) <= 12
                  && verticalGap(detailMeaning, detailRow) <= 8;
                app.reviewList = [savedSource];
                app.currentReviewIndex = 0;
                app.renderCurrentCard();
                const reviewRow = reviewSlot && reviewSlot.querySelector('.user-note-row');
                const reviewDisplayed = document.getElementById('cardBackMeaning')?.nextElementSibling === reviewSlot && reviewRow?.querySelector('.user-note-text')?.textContent === '我的自定义说明';
                const reviewCompact = isCompactNote(reviewRow);

                app.openWordModal(app.words.find(word => String(word.id) === String(targetId)));
                const targetInput = document.getElementById('inputUserNote');
                if (targetInput) targetInput.value = '相近词自定义说明';
                app.saveWordFromForm();
                app.showDetailModal(sourceId);
                const similarChip = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).find(chip =>
                  chip.querySelector('.similar-word-text')?.textContent === target.word
                );
                const similarMeaning = similarChip && similarChip.querySelector('.similar-word-meaning');
                const similarRow = similarChip && similarChip.querySelector('.user-note-row');
                const similarDisplayed = similarMeaning?.nextElementSibling === similarRow && similarRow?.querySelector('.user-note-text')?.textContent === '相近词自定义说明';
                const similarExample = similarChip && similarChip.querySelector('.similar-word-example');
                const similarNoteText = similarRow && similarRow.querySelector('.user-note-text');
                const similarColorMatchesMeaning = !!similarMeaning && !!similarNoteText
                  && getComputedStyle(similarMeaning).color === getComputedStyle(similarNoteText).color;
                const similarCompact = isCompactNote(similarRow)
                  && verticalGap(similarMeaning, similarRow) <= 6
                  && (!similarExample || verticalGap(similarRow, similarExample) <= 6);

                const inspectSelectableNote = (row, parent, expectedText) => {
                  const text = row?.querySelector('.user-note-text');
                  if (!row || !parent || !text) return { ok: false, missingNode: true };
                  const style = getComputedStyle(text);
                  const selection = window.getSelection();
                  const range = document.createRange();
                  selection.removeAllRanges();
                  range.selectNodeContents(text);
                  selection.addRange(range);
                  const selectedText = selection.toString();
                  const selectedExactly = selectedText === expectedText;
                  const parentEvents = { pointerdown: 0, touchstart: 0, click: 0 };
                  const listeners = {};
                  Object.keys(parentEvents).forEach(type => {
                    listeners[type] = () => { parentEvents[type] += 1; };
                    parent.addEventListener(type, listeners[type]);
                  });
                  const pointerEvent = typeof PointerEvent === 'function'
                    ? new PointerEvent('pointerdown', { bubbles: true, cancelable: true, pointerId: 401 })
                    : new Event('pointerdown', { bubbles: true, cancelable: true });
                  const defaultsPreserved = text.dispatchEvent(pointerEvent)
                    && text.dispatchEvent(new Event('touchstart', { bubbles: true, cancelable: true }))
                    && text.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
                  Object.keys(parentEvents).forEach(type => parent.removeEventListener(type, listeners[type]));
                  selection.removeAllRanges();
                  const ok = selectedExactly
                    && style.userSelect === 'text'
                    && style.webkitUserSelect === 'text'
                    && defaultsPreserved
                    && Object.values(parentEvents).every(count => count === 0);
                  return {
                    ok,
                    selectedExactly,
                    selectedText,
                    expectedText,
                    userSelect: style.userSelect,
                    webkitUserSelect: style.webkitUserSelect,
                    defaultsPreserved,
                    parentEvents,
                    rowConnected: row.isConnected,
                    parentContainsRow: parent.contains(row)
                  };
                };
                const verifySelectableNote = (row, parent, expectedText) => inspectSelectableNote(row, parent, expectedText).ok;
                const currentListCard = Array.from(document.querySelectorAll('#wordList .word-card')).find(card => String(card.dataset.id) === String(sourceId));
                const listSelectableWithoutParentAction = verifySelectableNote(
                  currentListCard?.querySelector('.user-note-row'),
                  currentListCard,
                  '我的自定义说明'
                );
                const currentDetailRow = document.querySelector('#detailUserNote .user-note-row');
                const detailSelectableWithoutParentAction = verifySelectableNote(
                  currentDetailRow,
                  document.querySelector('#detailModal .detail-sheet'),
                  '我的自定义说明'
                );
                const flashcard = document.getElementById('flashcard');
                const reviewView = document.getElementById('tab-review');
                const reviewViewOriginallyActive = reviewView?.classList.contains('active');
                const reviewOriginallyFlipped = flashcard?.classList.contains('is-flipped');
                const reviewOriginalTransition = flashcard?.style.transition || '';
                reviewView?.classList.add('active');
                if (flashcard) flashcard.style.transition = 'none';
                flashcard?.classList.add('is-flipped');
                if (reviewView) void reviewView.offsetWidth;
                const reviewFlipBeforeSelection = flashcard?.classList.contains('is-flipped');
                const reviewSelectionDiagnostics = inspectSelectableNote(
                  document.querySelector('#cardBackUserNote .user-note-row'),
                  document.getElementById('flashcardScene'),
                  '我的自定义说明'
                );
                const reviewSelectableWithoutFlip = reviewSelectionDiagnostics.ok
                  && flashcard?.classList.contains('is-flipped') === reviewFlipBeforeSelection;
                if (!reviewOriginallyFlipped) flashcard?.classList.remove('is-flipped');
                if (flashcard) flashcard.style.transition = reviewOriginalTransition;
                if (!reviewViewOriginallyActive) reviewView?.classList.remove('active');
                const detailIdBeforeSimilarSelection = String(app.currentDetailWordId || '');
                const similarSelectableWithoutNavigationOrSort = verifySelectableNote(
                  similarRow,
                  similarChip,
                  '相近词自定义说明'
                ) && String(app.currentDetailWordId || '') === detailIdBeforeSimilarSelection
                  && !app._similarWordSortState;

                app.openWordModal(app.words.find(word => String(word.id) === String(sourceId)));
                const clearSourceInput = document.getElementById('inputUserNote');
                const existingNotePreloaded = clearSourceInput?.value === '我的自定义说明';
                if (clearSourceInput) clearSourceInput.value = '';
                app.saveWordFromForm();
                const sourceCleared = app.words.find(word => String(word.id) === String(sourceId))?.userNote === '';
                app.openWordModal(app.words.find(word => String(word.id) === String(targetId)));
                const clearTargetInput = document.getElementById('inputUserNote');
                if (clearTargetInput) clearTargetInput.value = '';
                app.saveWordFromForm();
                app.showDetailModal(sourceId);
                const clearedDetailCollapsed = detailSlot?.innerHTML === '' && getComputedStyle(detailSlot).display === 'none';
                const clearedSimilarChip = Array.from(document.querySelectorAll('#detailSimilarBlock .similar-word-chip')).find(chip =>
                  chip.querySelector('.similar-word-text')?.textContent === target.word
                );
                const clearedSimilarCollapsed = !!clearedSimilarChip && !clearedSimilarChip.querySelector('.user-note-row');

                const sourceIndex = app.words.findIndex(word => String(word.id) === String(sourceId));
                const targetIndex = app.words.findIndex(word => String(word.id) === String(targetId));
                if (sourceIndex >= 0) app.words[sourceIndex] = originalSource;
                if (targetIndex >= 0) app.words[targetIndex] = originalTarget;
                app.currentFilter = originalState.currentFilter;
                app.searchQuery = originalState.searchQuery;
                app.currentPage = originalState.currentPage;
                app.ratingSort = originalState.ratingSort;
                app.reviewList = originalState.reviewList;
                app.currentReviewIndex = originalState.currentReviewIndex;
                app.saveData();
                app.renderWordList();
                app.closeWordModal();
                app.closeDetailModal();
                return {
                  blankListCollapsed, blankDetailCollapsed, blankSimilarCollapsed, blankReviewCollapsed,
                  inlineControlsScoped, editorOpenedBlank, savedViaModal, persisted,
                  listDisplayed, detailDisplayed, reviewDisplayed, similarDisplayed,
                  existingNotePreloaded, sourceCleared, clearedDetailCollapsed, clearedSimilarCollapsed,
                  listComfortableSpacing, listFooterCompact, detailCompact, reviewCompact, similarCompact,
                  listColorMatchesMeaning, similarColorMatchesMeaning,
                  listSelectableWithoutParentAction, detailSelectableWithoutParentAction,
                  reviewSelectableWithoutFlip, similarSelectableWithoutNavigationOrSort,
                  reviewSelectionDiagnostics
                };
            """)
            self.assert_true(
                bool(user_note_lifecycle and all(user_note_lifecycle.values())),
                f"[{lang_name}] 浏览器内容说明-编辑弹窗与四视图条件展示及清空零占位全流程",
                f"内容说明弹窗兼容或条件展示失败: {user_note_lifecycle}",
            )
            note_layout_keys = ('listComfortableSpacing', 'listFooterCompact', 'detailCompact', 'reviewCompact', 'similarCompact')
            self.assert_true(
                bool(user_note_lifecycle and all(user_note_lifecycle.get(key) for key in note_layout_keys)),
                f"[{lang_name}] 浏览器列表卡片-阅读间距舒展且低频Tag底栏紧凑",
                f"列表释义、说明、例句间距或底栏基础高度不符合新层级: {user_note_lifecycle}",
            )
            note_color_keys = ('listColorMatchesMeaning', 'similarColorMatchesMeaning')
            self.assert_true(
                bool(user_note_lifecycle and all(user_note_lifecycle.get(key) for key in note_color_keys)),
                f"[{lang_name}] 浏览器自定义说明-实际文字颜色与中文释义灰色完全一致",
                f"自定义说明与中文释义的计算后颜色不一致: {user_note_lifecycle}",
            )
            note_selection_keys = (
                'listSelectableWithoutParentAction',
                'detailSelectableWithoutParentAction',
                'reviewSelectableWithoutFlip',
                'similarSelectableWithoutNavigationOrSort',
            )
            self.assert_true(
                bool(user_note_lifecycle and all(user_note_lifecycle.get(key) for key in note_selection_keys)),
                f"[{lang_name}] 浏览器自定义说明-四视图正文可选择且不触发父卡片动作",
                f"说明文本选择、默认浏览器行为或父级详情/翻卡/排序隔离失败: {user_note_lifecycle}",
            )

            pronunciation_note_crud = driver.execute_script("""
                const app = window.app;
                const source = app.words.find(word => word && word.id && word.reading) || app.words[0];
                if (!source) return null;
                const originalWord = JSON.parse(JSON.stringify(source));
                const originalState = {
                  currentFilter: app.currentFilter,
                  subFilter: app.subFilter,
                  searchQuery: app.searchQuery,
                  currentPage: app.currentPage,
                  selectedPartOfSpeech: Array.from(app.selectedPartOfSpeech || []),
                  selectedTags: Array.from(app.selectedTags || []),
                  pendingCloudChanges: JSON.parse(JSON.stringify(app.getPendingCloudChanges()))
                };
                const dispatchPointerDown = element => element?.dispatchEvent(new PointerEvent('pointerdown', {
                  bubbles:true, cancelable:true, pointerId:846, pointerType:'mouse', button:0, buttons:1
                }));
                try {
                  app.closeWordModal();
                  app.closeDetailModal();
                  const contentNote = '下方内容解释备注';
                  source.userNote = contentNote;
                  source.pronunciationNote = '已有发音备注迁移测试';
                  source.tags = (Array.isArray(source.tags) ? source.tags : []).filter(tag => String(tag).replace(/^#/, '').trim() !== '发音');
                  app.savePendingCloudChanges({});
                  app.refreshWordFingerprints();
                  const backfilledPronunciationTagIds = app.backfillPronunciationNoteTags([source], {trackCloud:true});
                  const backfillPendingMeta = app.getPendingCloudMeta(app.getPendingCloudChanges()[String(source.id)]);
                  const existingPronunciationTagBackfilled = backfilledPronunciationTagIds.includes(String(source.id))
                    && source.tags.includes('发音')
                    && Number(source.fieldUpdatedAt?.tags || 0) > 0
                    && backfillPendingMeta.fields.includes('tags');
                  source.pronunciationNote = '';
                  source.tags = source.tags.filter(tag => tag !== '发音');
                  app.saveData();
                  app.savePendingCloudChanges({});
                  app.refreshWordFingerprints();
                  app.currentFilter = 'all';
                  app.subFilter = 'all';
                  app.selectedPartOfSpeech = new Set();
                  app.selectedTags = new Set();
                  app.searchQuery = String(source.word || '').toLowerCase();
                  app.currentPage = 1;
                  app.renderWordList();

                  let card = app.findWordCardById(source.id);
                  const reading = card?.querySelector('.word-reading');
                  let addButton = card?.querySelector('.word-card-pronunciation-note-add-btn');
                  const addImmediatelyAfterReading = !!reading && reading.nextElementSibling === addButton;
                  const pronunciationRow = card?.querySelector('.word-pronunciation-row');
                  const cardHeader = card?.querySelector('.word-header');
                  const cardMeaning = card?.querySelector('.word-meaning');
                  const pronunciationRowRect = pronunciationRow?.getBoundingClientRect();
                  const cardHeaderRect = cardHeader?.getBoundingClientRect();
                  const cardMeaningRect = cardMeaning?.getBoundingClientRect();
                  const listPronunciationRowSeparated = !!pronunciationRowRect && !!cardHeaderRect && !!cardMeaningRect
                    && reading?.parentElement === pronunciationRow
                    && addButton?.parentElement === pronunciationRow
                    && cardHeaderRect.bottom <= pronunciationRowRect.top + 1
                    && pronunciationRowRect.bottom <= cardMeaningRect.top + 1
                    && Math.abs(pronunciationRowRect.left - cardHeaderRect.left) <= 1
                    && Math.abs(pronunciationRowRect.right - cardHeaderRect.right) <= 1;
                  const addStyle = addButton ? getComputedStyle(addButton) : null;
                  const addButtonCompact = !!addStyle && parseFloat(addStyle.width) <= 16 && parseFloat(addStyle.height) <= 16;
                  dispatchPointerDown(addButton);
                  const addPointerDownKeptTarget = !!addButton?.isConnected
                    && !card?.querySelector('.word-card-pronunciation-note-inline-input')
                    && !document.getElementById('detailModal')?.classList.contains('active');
                  addButton?.click();
                  let input = card?.querySelector('.word-card-pronunciation-note-inline-input');
                  const inputRect = input?.getBoundingClientRect();
                  const readingRect = reading?.getBoundingClientRect();
                  const openAddRect = addButton?.getBoundingClientRect();
                  const inputStaysOnPronunciationRow = !!inputRect && !!readingRect
                    && input?.closest('.word-pronunciation-row') === reading?.closest('.word-pronunciation-row')
                    && Math.abs((inputRect.top + inputRect.height / 2) - (readingRect.top + readingRect.height / 2)) <= 6;
                  const editorBottomAlignedWithinPronunciationRow = !!inputRect && !!readingRect && !!openAddRect
                    && Math.max(inputRect.bottom, readingRect.bottom, openAddRect.bottom)
                      - Math.min(inputRect.bottom, readingRect.bottom, openAddRect.bottom) <= 1;
                  const inlineOpened = !!input && input.maxLength === 500 && input.value === ''
                    && input.getAttribute('placeholder') === null
                    && !document.getElementById('detailModal')?.classList.contains('active');
                  const inputSlot = input?.closest('.word-card-pronunciation-note-editor-slot');
                  const editorPronunciationRow = input?.closest('.word-pronunciation-row');
                  const editorRect = input?.getBoundingClientRect();
                  const editorPronunciationRowRect = editorPronunciationRow?.getBoundingClientRect();
                  const inputSlotStyle = inputSlot ? getComputedStyle(inputSlot) : null;
                  const editorUsesAvailableWidth = !!editorRect && !!editorPronunciationRowRect && !!inputSlotStyle
                    && Math.abs(editorRect.right - editorPronunciationRowRect.right) <= 2
                    && parseFloat(inputSlotStyle.flexGrow || '0') >= 1
                    && inputSlotStyle.maxWidth === 'none';
                  let editorAutoGrowsWithoutScrollbars = false;
                  if (input) {
                    const initialEditorHeight = input.getBoundingClientRect().height;
                    input.value = 'wrap-visible-text-'.repeat(18);
                    input.dispatchEvent(new Event('input', {bubbles:true}));
                    const grownStyle = getComputedStyle(input);
                    const grownRect = input.getBoundingClientRect();
                    editorAutoGrowsWithoutScrollbars = grownRect.height > initialEditorHeight + 5
                      && input.clientHeight >= input.scrollHeight - 1
                      && grownStyle.overflowX === 'hidden'
                      && grownStyle.overflowY === 'hidden'
                      && grownStyle.whiteSpace === 'pre-wrap'
                      && grownStyle.scrollbarWidth === 'none';
                    input.value = '';
                    input.dispatchEvent(new Event('input', {bubbles:true}));
                  }
                  if (input) input.value = '容易混淆：记忆方法 A';
                  input?.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true}));

                  let storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  let pronunciationDisplay = card?.querySelector('.pronunciation-note-display');
                  let deleteButton = pronunciationDisplay?.querySelector('.pronunciation-note-delete-btn');
                  let contentRow = card?.querySelector('.user-note-row');
                  const pronunciationText = pronunciationDisplay?.querySelector('.pronunciation-note-text');
                  const contentNoteText = contentRow?.querySelector('.user-note-text');
                  const currentReading = card?.querySelector('.word-reading');
                  const pronunciationTagVisible = [...(card?.querySelectorAll('.word-tags .tag-badge') || [])]
                    .some(tag => tag.textContent.replace('×', '').replace(/^#/, '').trim() === '发音');
                  const pronunciationColorDistinct = !!pronunciationText && !!contentNoteText && !!currentReading
                    && getComputedStyle(pronunciationText).color !== getComputedStyle(contentNoteText).color
                    && getComputedStyle(pronunciationText).color !== getComputedStyle(currentReading).color;
                  const enterSaved = source.pronunciationNote === '容易混淆：记忆方法 A'
                    && storedWord?.pronunciationNote === '容易混淆：记忆方法 A'
                    && pronunciationDisplay?.querySelector('.pronunciation-note-text')?.textContent === '容易混淆：记忆方法 A'
                    && source.tags.includes('发音')
                    && storedWord?.tags?.includes('发音')
                    && pronunciationTagVisible
                    && source.userNote === contentNote
                    && storedWord?.userNote === contentNote
                    && contentRow?.querySelector('.user-note-text')?.textContent === contentNote
                    && !contentRow?.querySelector('.pronunciation-note-delete-btn')
                    && !!deleteButton
                    && !card?.querySelector('.word-card-pronunciation-note-inline-input');

                  addButton = card?.querySelector('.word-card-pronunciation-note-add-btn');
                  dispatchPointerDown(addButton);
                  addButton?.click();
                  input = app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input');
                  const existingNoteInputBlank = input?.value === '' && input.getAttribute('placeholder') === null;
                  input?.dispatchEvent(new Event('blur', {bubbles:false}));
                  const emptyBlurPreserved = source.pronunciationNote === '容易混淆：记忆方法 A'
                    && source.userNote === contentNote
                    && app.findWordCardById(source.id)?.querySelector('.pronunciation-note-text')?.textContent === '容易混淆：记忆方法 A';
                  card = app.findWordCardById(source.id);
                  addButton = card?.querySelector('.word-card-pronunciation-note-add-btn');
                  dispatchPointerDown(addButton);
                  addButton?.click();
                  input = app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input');
                  if (input) input.value = '容易混淆：记忆方法 B';
                  input?.dispatchEvent(new Event('blur', {bubbles:false}));
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  const appendedNote = '容易混淆：记忆方法 A\\n容易混淆：记忆方法 B';
                  const blurModified = source.pronunciationNote === appendedNote
                    && storedWord?.pronunciationNote === appendedNote
                    && source.userNote === contentNote
                    && storedWord?.userNote === contentNote;

                  card = app.findWordCardById(source.id);
                  const editButton = card?.querySelector('.pronunciation-note-edit-btn');
                  dispatchPointerDown(editButton);
                  const editPointerDownKeptTarget = !!editButton?.isConnected
                    && !app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input')
                    && !document.getElementById('detailModal')?.classList.contains('active');
                  editButton?.click();
                  input = app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input');
                  const editPrefilled = input?.value === appendedNote
                    && input?.dataset.noteEditMode === 'replace'
                    && !document.getElementById('detailModal')?.classList.contains('active');
                  const editedNote = '修改后的发音备注';
                  if (input) input.value = editedNote;
                  input?.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true}));
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  const existingClickReplaced = source.pronunciationNote === editedNote
                    && storedWord?.pronunciationNote === editedNote
                    && card?.querySelector('.pronunciation-note-text')?.textContent === editedNote
                    && source.userNote === contentNote
                    && storedWord?.userNote === contentNote;

                  const longLayoutNote = '这是用于验证黄色发音备注能够一直延伸到列表卡片右边的长内容'.repeat(4);
                  source.pronunciationNote = longLayoutNote;
                  app.renderWordList();
                  card = app.findWordCardById(source.id);
                  pronunciationDisplay = card?.querySelector('.pronunciation-note-display');
                  const longPronunciationText = pronunciationDisplay?.querySelector('.pronunciation-note-text');
                  const cardHeaderActions = card?.querySelector('.word-header-actions');
                  const longPronunciationRow = card?.querySelector('.word-pronunciation-row');
                  const wideDisplayRect = pronunciationDisplay?.getBoundingClientRect();
                  const cardActionsRect = cardHeaderActions?.getBoundingClientRect();
                  const longPronunciationRowRect = longPronunciationRow?.getBoundingClientRect();
                  const wideDisplayStyle = pronunciationDisplay ? getComputedStyle(pronunciationDisplay) : null;
                  const wideTextStyle = longPronunciationText ? getComputedStyle(longPronunciationText) : null;
                  const listNoteHasVisibleWidth = !!wideDisplayRect && wideDisplayRect.width > 0;
                  const listNoteDoesNotOverlapActions = !!wideDisplayRect && !!cardActionsRect && !!longPronunciationRowRect
                    && longPronunciationRowRect.top >= cardActionsRect.bottom - 1;
                  const listNoteReachesAvailableEdge = !!wideDisplayRect && !!longPronunciationRowRect
                    && Math.abs(wideDisplayRect.right - longPronunciationRowRect.right) <= 2;
                  const listDisplayHasNoFixedCap = wideDisplayStyle?.maxWidth !== '132px';
                  const listTextHasNoFixedCap = wideTextStyle?.maxWidth === 'none';
                  const listLongTextActuallyEllipsizes = !!longPronunciationText && longPronunciationText.scrollWidth > longPronunciationText.clientWidth;
                  const listNoteUsesAvailableWidth = listNoteHasVisibleWidth
                    && listNoteDoesNotOverlapActions
                    && listNoteReachesAvailableEdge
                    && listDisplayHasNoFixedCap
                    && listTextHasNoFixedCap
                    && listLongTextActuallyEllipsizes;
                  source.pronunciationNote = editedNote;
                  app.renderWordList();

                  app.showDetailModal(source.id);
                  let detailControls = document.getElementById('detailPronunciationNoteControls');
                  const detailReading = document.getElementById('detailReading');
                  const detailOpenedWithSyncedNote = document.getElementById('detailModal')?.classList.contains('active') === true
                    && detailReading?.nextElementSibling === detailControls
                    && detailControls?.querySelector('.pronunciation-note-text')?.textContent === editedNote
                    && !!detailControls?.querySelector('.word-card-pronunciation-note-add-btn');

                  source.pronunciationNote = longLayoutNote;
                  app.refreshWordCardPronunciationNote(source.id);
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  const detailPronunciationDisplay = detailControls?.querySelector('.pronunciation-note-display');
                  const detailLongText = detailPronunciationDisplay?.querySelector('.pronunciation-note-text');
                  const detailHeader = document.querySelector('#detailModal .modal-header');
                  const detailTitleRow = document.querySelector('#detailModal .detail-title-row');
                  const detailPronunciationRow = document.querySelector('#detailModal .detail-pronunciation-row');
                  const detailMeaning = document.getElementById('detailMeaning');
                  const detailDisplayRect = detailPronunciationDisplay?.getBoundingClientRect();
                  const detailHeaderRect = detailHeader?.getBoundingClientRect();
                  const detailTitleRowRect = detailTitleRow?.getBoundingClientRect();
                  const detailPronunciationRowRect = detailPronunciationRow?.getBoundingClientRect();
                  const detailMeaningRect = detailMeaning?.getBoundingClientRect();
                  const detailNoteUsesAvailableWidth = !!detailDisplayRect && !!detailHeaderRect
                    && !!detailTitleRowRect && !!detailPronunciationRowRect && !!detailMeaningRect
                    && detailDisplayRect.width > 0
                    && document.getElementById('detailReading')?.parentElement === detailPronunciationRow
                    && detailControls?.parentElement === detailPronunciationRow
                    && detailTitleRowRect.bottom <= detailPronunciationRowRect.top + 1
                    && detailPronunciationRowRect.bottom <= detailMeaningRect.top + 12
                    && Math.abs(detailPronunciationRowRect.left - detailHeaderRect.left) <= 2
                    && Math.abs(detailPronunciationRowRect.right - detailHeaderRect.right) <= 2
                    && Math.abs(detailDisplayRect.right - detailPronunciationRowRect.right) <= 2
                    && getComputedStyle(detailPronunciationDisplay).maxWidth !== '132px'
                    && getComputedStyle(detailLongText).maxWidth === 'none'
                    && detailLongText.scrollWidth > detailLongText.clientWidth;
                  source.pronunciationNote = editedNote;
                  app.refreshWordCardPronunciationNote(source.id);
                  detailControls = document.getElementById('detailPronunciationNoteControls');

                  let detailEditButton = detailControls?.querySelector('.pronunciation-note-edit-btn');
                  dispatchPointerDown(detailEditButton);
                  const detailEditPointerDownKeptTarget = !!detailEditButton?.isConnected
                    && !detailControls?.querySelector('.word-card-pronunciation-note-inline-input')
                    && document.getElementById('detailModal')?.classList.contains('active') === true;
                  detailEditButton?.click();
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  input = detailControls?.querySelector('.word-card-pronunciation-note-inline-input');
                  const detailEditPrefilled = input?.value === editedNote
                    && input?.dataset.noteEditMode === 'replace'
                    && input?.closest('.detail-pronunciation-note-controls') === detailControls;
                  const detailEditorRect = input?.getBoundingClientRect();
                  const detailControlsRect = detailControls?.getBoundingClientRect();
                  const detailInputSlot = input?.closest('.word-card-pronunciation-note-editor-slot');
                  const detailInputSlotStyle = detailInputSlot ? getComputedStyle(detailInputSlot) : null;
                  const detailEditorUsesAvailableWidth = !!detailEditorRect && !!detailControlsRect && !!detailInputSlotStyle
                    && Math.abs(detailEditorRect.right - detailControlsRect.right) <= 2
                    && parseFloat(detailInputSlotStyle.flexGrow || '0') >= 1
                    && detailInputSlotStyle.maxWidth === 'none';
                  const detailEditedNote = '详情修改后的发音备注';
                  if (input) input.value = detailEditedNote;
                  input?.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true}));
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  const detailEditSavedAndSynced = source.pronunciationNote === detailEditedNote
                    && storedWord?.pronunciationNote === detailEditedNote
                    && card?.querySelector('.pronunciation-note-text')?.textContent === detailEditedNote
                    && detailControls?.querySelector('.pronunciation-note-text')?.textContent === detailEditedNote
                    && document.getElementById('detailModal')?.classList.contains('active') === true;

                  let detailDeleteButton = detailControls?.querySelector('.pronunciation-note-delete-btn');
                  dispatchPointerDown(detailDeleteButton);
                  const detailDeletePointerDownKeptTarget = !!detailDeleteButton?.isConnected
                    && source.pronunciationNote === detailEditedNote;
                  detailDeleteButton?.click();
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  const detailDeleteSynced = source.pronunciationNote === ''
                    && storedWord?.pronunciationNote === ''
                    && !card?.querySelector('.pronunciation-note-display')
                    && !detailControls?.querySelector('.pronunciation-note-display')
                    && document.getElementById('detailModal')?.classList.contains('active') === true
                    && source.userNote === contentNote;

                  const detailAddButton = detailControls?.querySelector('.word-card-pronunciation-note-add-btn');
                  dispatchPointerDown(detailAddButton);
                  detailAddButton?.click();
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  input = detailControls?.querySelector('.word-card-pronunciation-note-inline-input');
                  const detailAddOpenedBlank = input?.value === ''
                    && input?.dataset.noteEditMode === 'append'
                    && document.getElementById('detailModal')?.classList.contains('active') === true;
                  const detailCreatedNote = '详情新建发音备注';
                  if (input) input.value = detailCreatedNote;
                  input?.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true, cancelable:true}));
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  detailControls = document.getElementById('detailPronunciationNoteControls');
                  const detailCreateSavedAndSynced = source.pronunciationNote === detailCreatedNote
                    && storedWord?.pronunciationNote === detailCreatedNote
                    && card?.querySelector('.pronunciation-note-text')?.textContent === detailCreatedNote
                    && detailControls?.querySelector('.pronunciation-note-text')?.textContent === detailCreatedNote
                    && document.getElementById('detailModal')?.classList.contains('active') === true;
                  app.closeDetailModal();

                  card = app.findWordCardById(source.id);
                  addButton = card?.querySelector('.word-card-pronunciation-note-add-btn');
                  dispatchPointerDown(addButton);
                  addButton?.click();
                  input = app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input');
                  if (input) input.value = '这段内容应被取消';
                  input?.dispatchEvent(new KeyboardEvent('keydown', {key:'Escape', bubbles:true, cancelable:true}));
                  const escapeCancelled = source.pronunciationNote === detailCreatedNote
                    && source.userNote === contentNote
                    && !app.findWordCardById(source.id)?.querySelector('.word-card-pronunciation-note-inline-input');

                  card = app.findWordCardById(source.id);
                  deleteButton = card?.querySelector('.pronunciation-note-delete-btn');
                  dispatchPointerDown(deleteButton);
                  const deletePointerDownKeptTarget = !!deleteButton?.isConnected
                    && source.pronunciationNote === detailCreatedNote
                    && !document.getElementById('detailModal')?.classList.contains('active');
                  deleteButton?.click();
                  storedWord = JSON.parse(localStorage.getItem(app.STORAGE_KEY) || '[]').find(word => String(word.id) === String(source.id));
                  card = app.findWordCardById(source.id);
                  contentRow = card?.querySelector('.user-note-row');
                  const deletedInline = source.pronunciationNote === '' && storedWord?.pronunciationNote === ''
                    && !card?.querySelector('.pronunciation-note-display, .pronunciation-note-delete-btn')
                    && source.tags.includes('发音')
                    && storedWord?.tags?.includes('发音');
                  const contentNoteUnaffected = source.userNote === contentNote
                    && storedWord?.userNote === contentNote
                    && contentRow?.querySelector('.user-note-text')?.textContent === contentNote;
                  const pendingMeta = app.getPendingCloudMeta(app.getPendingCloudChanges()[String(source.id)]);
                  const cloudFieldTracked = pendingMeta.fields.includes('pronunciationNote')
                    && pendingMeta.fields.includes('tags')
                    && !pendingMeta.fields.includes('userNote')
                    && Number(source.fieldUpdatedAt?.pronunciationNote || 0) > 0
                    && Number(source.fieldUpdatedAt?.tags || 0) > 0;
                  const controlsDoNotOpenDetail = !document.getElementById('detailModal')?.classList.contains('active');
                  card?.querySelector('.word-meaning')?.click();
                  const otherCardAreaOpensDetail = document.getElementById('detailModal')?.classList.contains('active') === true;
                  return {
                    addImmediatelyAfterReading,
                    addButtonCompact,
                    addPointerDownKeptTarget,
                    existingPronunciationTagBackfilled,
                    listPronunciationRowSeparated,
                    inlineOpened,
                    inputStaysOnPronunciationRow,
                    editorBottomAlignedWithinPronunciationRow,
                    editorUsesAvailableWidth,
                    editorAutoGrowsWithoutScrollbars,
                    enterSaved,
                    pronunciationColorDistinct,
                    existingNoteInputBlank,
                    emptyBlurPreserved,
                    blurModified,
                    editPointerDownKeptTarget,
                    editPrefilled,
                    existingClickReplaced,
                    listNoteUsesAvailableWidth,
                    listNoteHasVisibleWidth,
                    listNoteDoesNotOverlapActions,
                    listNoteReachesAvailableEdge,
                    listDisplayHasNoFixedCap,
                    listTextHasNoFixedCap,
                    listLongTextActuallyEllipsizes,
                    detailOpenedWithSyncedNote,
                    detailNoteUsesAvailableWidth,
                    detailEditPointerDownKeptTarget,
                    detailEditPrefilled,
                    detailEditorUsesAvailableWidth,
                    detailEditSavedAndSynced,
                    detailDeletePointerDownKeptTarget,
                    detailDeleteSynced,
                    detailAddOpenedBlank,
                    detailCreateSavedAndSynced,
                    escapeCancelled,
                    deletePointerDownKeptTarget,
                    deletedInline,
                    contentNoteUnaffected,
                    cloudFieldTracked,
                    controlsDoNotOpenDetail,
                    otherCardAreaOpensDetail
                  };
                } finally {
                  Object.keys(source).forEach(key => delete source[key]);
                  Object.assign(source, originalWord);
                  app.currentFilter = originalState.currentFilter;
                  app.subFilter = originalState.subFilter;
                  app.searchQuery = originalState.searchQuery;
                  app.currentPage = originalState.currentPage;
                  app.selectedPartOfSpeech = new Set(originalState.selectedPartOfSpeech);
                  app.selectedTags = new Set(originalState.selectedTags);
                  app.saveData();
                  app.savePendingCloudChanges(originalState.pendingCloudChanges);
                  app.refreshWordFingerprints();
                  app.renderWordList();
                  app.closeDetailModal();
                }
            """)
            self.assert_true(
                bool(
                    pronunciation_note_crud
                    and pronunciation_note_crud.get('addPointerDownKeptTarget')
                    and pronunciation_note_crud.get('inlineOpened')
                ),
                f"[{lang_name}] 浏览器发音备注＋-按下不改 DOM 且点击只打开原位编辑器",
                f"发音备注＋仍在 pointerdown 阶段改变 DOM，或 click 穿透打开详情弹窗: {pronunciation_note_crud}",
            )
            list_pronunciation_row_keys = (
                'listPronunciationRowSeparated',
                'inputStaysOnPronunciationRow',
                'editorBottomAlignedWithinPronunciationRow',
                'editorUsesAvailableWidth',
                'listNoteUsesAvailableWidth',
            )
            self.assert_true(
                bool(pronunciation_note_crud and all(pronunciation_note_crud.get(key) for key in list_pronunciation_row_keys)),
                f"[{lang_name}] 浏览器列表卡片-红色读音与黄色备注独占标题下方整宽第二排",
                f"列表发音排分行、底边对齐或横向空间利用不符合要求: {pronunciation_note_crud}",
            )
            self.assert_true(
                bool(pronunciation_note_crud and all(pronunciation_note_crud.values())),
                f"[{lang_name}] 浏览器发音备注-空白追加、点击已有文字回填替换、取消、删除及云同步字段追踪",
                f"发音备注与内容说明隔离流程失败: {pronunciation_note_crud}",
            )

            pronunciation_note_durable_fallback = driver.execute_async_script("""
                const done = arguments[arguments.length - 1];
                (async () => {
                  const app = window.app;
                  const source = app?.words?.find(word => word && word.id && word.reading) || app?.words?.[0];
                  if (!app || !source) {
                    done(null);
                    return;
                  }
                  if (app._durableSnapshotQueue) await app._durableSnapshotQueue.catch(() => false);
                  const sourceId = String(source.id);
                  const originalWord = JSON.parse(JSON.stringify(source));
                  const originalStorage = localStorage.getItem(app.STORAGE_KEY);
                  const originalPending = JSON.parse(JSON.stringify(app.getPendingCloudChanges()));
                  const originalViewState = {
                    currentFilter: app.currentFilter,
                    subFilter: app.subFilter,
                    searchQuery: app.searchQuery,
                    currentPage: app.currentPage,
                    selectedPartOfSpeech: Array.from(app.selectedPartOfSpeech || []),
                    selectedTags: Array.from(app.selectedTags || []),
                  };
                  const originalQueueDurableSnapshot = app.queueDurableSnapshot;
                  const storagePrototype = Object.getPrototypeOf(localStorage);
                  const originalSetItem = storagePrototype.setItem;
                  const durableNote = `IndexedDB发音备注兜底_${Date.now()}`;
                  let result = null;
                  try {
                    source.pronunciationNote = '';
                    source.tags = (Array.isArray(source.tags) ? source.tags : []).filter(tag => tag !== '发音');
                    app.currentFilter = 'all';
                    app.subFilter = 'all';
                    app.searchQuery = String(source.word || '').toLowerCase();
                    app.currentPage = 1;
                    app.selectedPartOfSpeech = new Set();
                    app.selectedTags = new Set();
                    app.renderWordList();
                    app.showDetailModal(sourceId);
                    const controls = document.getElementById('detailPronunciationNoteControls');
                    const addButton = controls?.querySelector('.word-card-pronunciation-note-add-btn');
                    const originalSaveData = app.saveData;
                    let activationSaveCalls = 0;
                    app.saveData = function(...args) {
                      activationSaveCalls += 1;
                      return originalSaveData.apply(this, args);
                    };
                    addButton?.click();
                    app.saveData = originalSaveData;
                    let input = controls?.querySelector('.word-card-pronunciation-note-inline-input');
                    const plusOnlyOpenedBlank = activationSaveCalls === 0
                      && input?.value === ''
                      && !document.getElementById('toast')?.textContent.includes('保存失败');

                    storagePrototype.setItem = function(key, value) {
                      if (key === app.STORAGE_KEY || key === app.PENDING_CLOUD_KEY) {
                        throw new DOMException('模拟 localStorage 容量受限', 'QuotaExceededError');
                      }
                      return originalSetItem.call(this, key, value);
                    };
                    if (input) input.value = durableNote;
                    const fallbackSaved = await app.saveWordCardPronunciationNote(input, sourceId) === true;
                    const durableSnapshot = await DurableStorage.getItem(app.STORAGE_KEY);
                    const durableWord = durableSnapshot?.words?.find(word => String(word.id) === sourceId);
                    const refreshedControls = document.getElementById('detailPronunciationNoteControls');
                    const indexedDbConfirmed = durableWord?.pronunciationNote === durableNote;
                    const viewsRefreshed = source.pronunciationNote === durableNote
                      && refreshedControls?.querySelector('.pronunciation-note-text')?.textContent === durableNote
                      && app.findWordCardById(sourceId)?.querySelector('.pronunciation-note-text')?.textContent === durableNote;
                    const noFalseFailureToast = !document.getElementById('toast')?.textContent.includes('保存失败');

                    const retryAddButton = refreshedControls?.querySelector('.word-card-pronunciation-note-add-btn');
                    retryAddButton?.click();
                    input = refreshedControls?.querySelector('.word-card-pronunciation-note-inline-input');
                    if (input) input.value = '双层失败时应保留的草稿';
                    const pendingBeforeFailure = JSON.stringify(app.getPendingCloudChanges());
                    app.queueDurableSnapshot = () => null;
                    const failedSaveRejected = await app.saveWordCardPronunciationNote(input, sourceId) === false;
                    const failedSaveKeptDraft = input?.isConnected === true
                      && input?.value === '双层失败时应保留的草稿'
                      && input?.dataset.committed !== 'true';
                    const failedSaveRolledBack = source.pronunciationNote === durableNote
                      && JSON.stringify(app.getPendingCloudChanges()) === pendingBeforeFailure;
                    const failedSaveReportedOnce = document.getElementById('toast')?.textContent.includes('localStorage 与 IndexedDB 均未能持久保存') === true;
                    result = {
                      plusOnlyOpenedBlank,
                      fallbackSaved,
                      indexedDbConfirmed,
                      viewsRefreshed,
                      noFalseFailureToast,
                      failedSaveRejected,
                      failedSaveKeptDraft,
                      failedSaveRolledBack,
                      failedSaveReportedOnce,
                    };
                  } finally {
                    storagePrototype.setItem = originalSetItem;
                    app.queueDurableSnapshot = originalQueueDurableSnapshot;
                    Object.keys(source).forEach(key => delete source[key]);
                    Object.assign(source, originalWord);
                    if (originalStorage === null) SafeStorage.removeItem(app.STORAGE_KEY);
                    else SafeStorage.setItem(app.STORAGE_KEY, originalStorage);
                    app.savePendingCloudChanges(originalPending);
                    app.refreshWordFingerprints();
                    await app.persistDurableSnapshot();
                    app.currentFilter = originalViewState.currentFilter;
                    app.subFilter = originalViewState.subFilter;
                    app.searchQuery = originalViewState.searchQuery;
                    app.currentPage = originalViewState.currentPage;
                    app.selectedPartOfSpeech = new Set(originalViewState.selectedPartOfSpeech);
                    app.selectedTags = new Set(originalViewState.selectedTags);
                    app.renderWordList();
                    app.closeDetailModal();
                  }
                  done(result);
                })().catch(error => done({error: String(error && error.message || error)}));
            """)
            self.assert_true(
                bool(
                    pronunciation_note_durable_fallback
                    and not pronunciation_note_durable_fallback.get('error')
                    and all(pronunciation_note_durable_fallback.values())
                ),
                f"[{lang_name}] 浏览器发音备注＋-空白激活零写入且 localStorage 失败后等待 IndexedDB",
                f"发音备注＋仍会误触保存、IndexedDB 兜底前误报，或双层失败未回滚保留草稿: {pronunciation_note_durable_fallback}",
            )

            detail_scroll_reset = driver.execute_script("""
                const app = window.app;
                const source = app.words.find(word => app.getSimilarWords(word, 1).length > 0) || app.words[0];
                const target = (source && app.getSimilarWords(source, 1)[0]) || app.words.find(word => source && word.id !== source.id);
                const modal = document.getElementById('detailModal');
                const scroller = modal && modal.querySelector('.detail-scroll-content');
                if (!source || !target || !scroller) return null;
                const oldHeight = scroller.style.height;
                const oldMaxHeight = scroller.style.maxHeight;
                scroller.style.height = '120px';
                scroller.style.maxHeight = '120px';
                app.showDetailModal(source.id);
                scroller.scrollTop = scroller.scrollHeight;
                const wasScrolled = scroller.scrollTop > 0;
                app.showDetailModal(target.id);
                const resetToTop = scroller.scrollTop === 0;
                const switchedWord = app.currentDetailWordId === target.id;
                scroller.style.height = oldHeight;
                scroller.style.maxHeight = oldMaxHeight;
                app.closeDetailModal();
                return {wasScrolled, resetToTop, switchedWord};
            """)
            self.assert_true(
                bool(detail_scroll_reset and detail_scroll_reset.get('wasScrolled') and detail_scroll_reset.get('resetToTop') and detail_scroll_reset.get('switchedWord')),
                f"[{lang_name}] 浏览器相近表达跳转-旧滚动位置清零并从新词条顶部展示",
                "详情弹窗滚动到底部后切换相近表达，.detail-scroll-content 仍保留旧 scrollTop",
            )
            driver.execute_script("document.getElementById('detailModal')?.classList.remove('active')")

            review_tab = driver.find_element(By.CSS_SELECTOR, '.nav-item[data-tab="tab-review"]')
            driver.execute_script('arguments[0].scrollIntoView({block: "center"})', review_tab)
            review_tab.click()
            time.sleep(0.2)
            review_active = 'active' in driver.find_element(By.ID, 'tab-review').get_attribute('class').split()
            self.assert_true(
                review_active,
                f"[{lang_name}] 浏览器真实点击-底部卡片复习 Tab 切换生效",
                "点击复习 Tab 后 #tab-review 未进入 active 状态",
            )
            review_bottom_gap = driver.execute_script("""
                const actions = document.querySelector('#tab-review .review-actions');
                const nav = document.querySelector('.bottom-nav');
                if (!actions || !nav) return null;
                const actionsRect = actions.getBoundingClientRect();
                const navRect = nav.getBoundingClientRect();
                return navRect.top - actionsRect.bottom;
            """)
            self.assert_true(
                review_bottom_gap is not None and 0 <= review_bottom_gap <= 16,
                f"[{lang_name}] 浏览器复习页-易忘/记住了按钮紧贴底部 Tab 且不重叠",
                f"复习按钮与底部 Tab 的实际间距应为 0~16px，当前为 {review_bottom_gap}",
            )
        except Exception as err:
            self.assert_true(
                False,
                f"[{lang_name}] 浏览器真实交互测试可执行",
                f"Selenium/Chrome 执行失败: {type(err).__name__}: {err}",
            )
        finally:
            if driver:
                driver.quit()
            if browser_profile:
                browser_profile.cleanup()

    def test_supabase_schema(self):
        """检查部署所需的 Supabase 表、RLS 与最小权限 SQL。"""
        print("\n  >>> [Supabase] 数据库结构与权限测试...")
        exists = os.path.exists(SUPABASE_SQL_FILE)
        self.assert_true(exists, "[Supabase] 一次性建表 SQL 文件存在", "缺少 supabase_vocab_sync.sql")
        if not exists:
            return
        with open(SUPABASE_SQL_FILE, 'r', encoding='utf-8') as sql_file:
            sql = sql_file.read()
        schema_fields = all(field in sql for field in ('user_id uuid', 'language text', 'word_id text', 'payload jsonb', 'updated_at bigint', 'deleted_at bigint'))
        self.assert_true(schema_fields, "[Supabase] vocab_items 逐词条同步字段完整", "建表 SQL 缺少身份、语言、payload、更新时间或删除时间字段")
        primary_key = 'primary key (user_id, language, word_id)' in sql
        self.assert_true(primary_key, "[Supabase] 用户+语言+词条复合主键防重复", "vocab_items 缺少与前端 on_conflict 对齐的复合主键")
        rls_enabled = 'enable row level security' in sql and sql.count('(select auth.uid()) = user_id') >= 4
        self.assert_true(rls_enabled, "[Supabase] RLS 启用且增删改查均按用户隔离", "RLS 未启用或四类操作权限未完整限制为 auth.uid()")
        anon_revoked = 'revoke all on table public.vocab_items from anon' in sql and 'to authenticated' in sql
        self.assert_true(anon_revoked, "[Supabase] 匿名访问撤销，仅登录用户可同步", "anon 仍可能直接访问私人词库数据")

        resource_schema = all(token in sql for token in (
            'create table if not exists public.resource_files',
            "language text not null default 'jp'", "language in ('kr', 'jp', 'en', 'work')",
            'resource_id text not null', 'mime_type text', 'size bigint', 'sha256 text',
            'sort_order bigint not null default 0', 'order_updated_at bigint not null default 0',
            'add column if not exists sort_order', 'add column if not exists order_updated_at',
            'add column if not exists language text', "set language = 'jp'",
            'resource_files_user_language_sort_idx',
            'storage_path text', 'primary key (user_id, language, resource_id)',
            'revoke all on table public.resource_files from anon',
        ))
        self.assert_true(resource_schema, "[Supabase] resource_files 私有元数据表与复合主键完整", "学习资料元数据表字段、主键或匿名权限限制不完整")

        resource_bucket = all(token in sql for token in (
            "insert into storage.buckets", "'vocab-resources'", 'false', '52428800',
            'allowed_mime_types', "bucket_id = 'vocab-resources'",
            "(storage.foldername(name))[1] = (select auth.uid()::text)",
        ))
        self.assert_true(resource_bucket, "[Supabase] vocab-resources 私有 Bucket 限额与用户目录 RLS 完整", "资料 Bucket 不是私有、缺少 50MB/MIME 限制或用户目录隔离")

        storage_policies = all(
            f'Users can {action} their own resource objects' in sql
            for action in ('read', 'insert', 'update', 'delete')
        )
        self.assert_true(storage_policies, "[Supabase] Storage 对象增删改查策略完整", "Storage 对象缺少登录用户自己的增删改查策略")


    def run_all(self):
        print("\n[INIT] 启动单词本应用全量自动化测试流程...")
        self.test_file(KR_FILE, "韩语")
        self.test_file(JP_FILE, "日语")
        self.test_file(EN_FILE, "英语")
        self.test_file(WORK_FILE, "工作术语")
        self.test_supabase_schema()
        self.test_browser_interactions(KR_FILE, "韩语")
        self.test_browser_interactions(JP_FILE, "日语")
        self.test_browser_interactions(EN_FILE, "英语")
        self.test_browser_interactions(WORK_FILE, "工作术语")

        print("\n==================================================")
        print(f"[RESULT] 测试总结: 通过 {self.passed_count} 项 | 失败 {self.failed_count} 项")
        print("==================================================")

        if self.failed_count > 0:
            print("\n[FAIL] 发现以下问题需要修复:")
            for err in self.errors:
                print(err)
            sys.exit(1)
        else:
            print("\n[SUCCESS] 所有自动化测试点全部通过！系统状态完美健全！")
            sys.exit(0)

if __name__ == "__main__":
    tester = VocabAppTester()
    tester.run_all()
