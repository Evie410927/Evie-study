# 变更影响分析：WORK 韩语 IT 术语单词本

## 问题与完成标准

- 问题：现有 KR、JP、EN 单词本不能在不串库的前提下同时保存“韩语 IT 术语 + 中文释义 + 英文对应术语”。
- 用户可观察结果：`scripts/build_work_vocab.py` 从 JP 结构基线确定性生成独立的 `standalone_work_vocab.html`；页面标题为 WORK，主词条和例句使用韩语，编辑器提供独立英文释义字段，首次打开为空库。
- 明确不在范围内：不复制 KR/JP/EN 现有词条；不预置未经用户确认的 IT 术语；不修改邮件附件范围；不调整首页 Hub。
- 完成标准：WORK 使用 `WorkVocabApp`、`language=work`、`ko-KR`、`kor+chi_sim` 和 `enMeaning`；本地、资料库、云端、Excel、搜索和耐久回滚均隔离；四端测试、质量门禁和线上页面验证全部通过。

## 影响范围

- [x] KR 应用
- [x] JP 应用
- [x] EN 应用
- [x] WORK 应用
- [x] 数据字段或缓存迁移
- [x] localStorage / IndexedDB
- [x] 云端 payload / RLS / 版本协议
- [x] 列表 / 详情 / 复习 / 相近表达
- [x] 移动端与空状态
- [x] 现有规则或 ADR

说明：KR/JP/EN 只需识别并保留共享资料库中的 `language=work`，不得读取 WORK 分区；WORK 不迁移任何旧语言词条。`enMeaning` 进入 WORK 的逐字段 payload，但不进入其他语言的可见字段。

## 风险与回滚

- 数据兼容风险：若沿用 `krMeaning` 会造成英文对应表达语义错误；若资料语言白名单遗漏 `work`，其他页面可能把 WORK 资料误归 JP；若 SQL 未升级，云同步会被约束拒绝。
- 并发或跨设备风险：WORK 必须使用独立语言分区、待上传队列、云端 revision 与同步前历史，不能复用 KR/JP/EN 基线。
- 安全与隐私风险：沿用现有用户 RLS 和私有 Storage 路径，新增 `work` 只扩展允许语言，不扩大跨账号访问范围。
- 回滚方法：按 ADR-025 移除 WORK 页面、生成脚本、契约 profile、测试和 SQL 允许值；已有 WORK 云端数据在回滚前导出，KR/JP/EN 数据不做任何删除或重写。

## 验证计划

- 新增或更新的测试：四端身份与资料隔离；WORK 空状态；韩语 TTS/OCR；`enMeaning` 编辑、搜索、首次点击保存、IndexedDB 兜底、列表/详情/复习 Badge、Excel 九列导入导出、云端逐字段待办；Supabase 四语言约束。
- 必须运行的质量门禁：`python scripts/run_quality_gate.py`
- 部署后验证：确认远端 `main` 与本地提交一致；访问 `standalone_work_vocab.html?deploy=<commit>` 返回 200，并验证 WORK 标题、`WorkVocabApp`、`language=work`、空库状态与 `enMeaning` 编辑入口。
