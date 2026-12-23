# ADR-025：新增 WORK 韩语 IT 术语单词本并扩展四端镜像契约

- 状态：Accepted
- 日期：2026-12-18
- 修订：2026-12-23（WORK 相近表达候选搜索支持英文释义）

## 背景

项目现有 KR、JP 与 EN 三个单文件单词本。用户需要第四个独立的 WORK 单词本，用于记录韩语 IT 术语。WORK 的主词条、读音与例句仍然是韩语，但每个词条需要像 JP 保存韩文对应表达一样，额外保存独立的英文对应术语。直接复制 JP 页面并继续使用 `krMeaning`、`language=jp` 或 JP 存储键，会造成字段语义错误和跨应用串库；直接复制 KR 数据又会把普通韩语词带入专用 IT 词库。

## 决策

1. 新增 `standalone_work_vocab.html`，把它纳入 `config/quality-contract.json` 的镜像应用集合。使用 `scripts/build_work_vocab.py` 从 JP 页面结构基线确定性生成 WORK 页面：复用 JP 的双释义 DOM 与交互结构，但生成时转换为韩语内容管线、独立 `enMeaning` 字段、`work` 存储/云端分区和 intentional-empty 初始数据，严禁人工维护另一套漂移结构或复制 JP 词条。KR、JP、EN、WORK 四个应用共享相同 DOM ID、CSS、交互、复习、Excel、学习资料、OCR、持久化和云同步协议，仅保留质量契约声明的语言与第二释义字段差异。
2. WORK 使用 `WorkVocabApp`、独立语言代码 `work`、独立 `evie_work_*` 本地存储键、独立 IndexedDB 逻辑分区、独立学习资料分区和云端 `language=work` 行，不读取、迁移或覆盖 KR、JP、EN 数据。
3. WORK 的内容语言继承 KR：语音区域为 `ko-KR`，例句截图 OCR 使用 `kor + chi_sim`，韩文文字校验、韩语词干与 `하다` 短词根锚点继续适用；例句保持“韩语原句 + 中文翻译”。
4. WORK 的双释义交互继承 JP，但使用独立字段 `enMeaning` 保存英文对应术语。`meaning` 只保存中文释义，`enMeaning` 只保存英文对应表达；列表、详情、复习、编辑器、主搜索、逐字段云同步、耐久回滚和 Badge 均不得复用 `krMeaning`。WORK 的相近表达候选搜索额外匹配 `enMeaning`，使英文术语可定位对应韩语词条；KR/JP/EN 仍只匹配 `word`、`reading`、`meaning`，JP/EN 的 `krMeaning` 不参与。完整编辑器、详情弹窗和复习背面必须共用该 profile 策略，且不得扩张到任何辅助字段。
5. WORK 的 Excel 使用九个可选列：单词、词性、中文释义、英文释义、韩中例句、发音、发音备注、说明、相近词汇，默认勾选前五列。`meaning` 与 `enMeaning` 必须分列导入导出；相近词汇仍只输出“单词：中文释义”，不得附加 `enMeaning`。
6. WORK 初始内置词库为空，不复制 KR 或 JP 样本。静态卡片、静态统计、运行时 `samples` 和失效保护 `fallbackWords` 均为空；`builtInWordCount=0` 是质量契约明确允许的 intentional-empty profile，不触发普通语言的样本自动回填。
7. `supabase_vocab_sync.sql` 的词条与学习资料语言约束扩展为 `kr|jp|en|work`；旧无语言资料仍只迁移归入 JP。四端共享物理学习资料 IndexedDB，但任何端读取或归一化记录时都必须识别并保留 `work`，不得把 WORK 记录降级迁移为 JP。
8. 自动化测试、质量契约验证和完整质量门禁覆盖四端，并通过语言 profile 验证第二释义字段、标题、语音、OCR、存储、搜索、Excel 和云端分区。邮件附件范围及首页 Hub 不在本决策范围内，保持现状。

## 后果

- WORK 可通过稳定路径 `standalone_work_vocab.html` 独立打开和部署。
- 新安装首次打开 WORK 时显示明确空状态，用户可自行新增韩语 IT 术语及英文对应表达。
- 启用 WORK 云同步前，线上 Supabase 项目必须应用最新版 `supabase_vocab_sync.sql`，使数据库接受 `language=work`。
- 后续通用功能和样式变更必须同时评估并验证四端；WORK 的韩语内容规则与 `enMeaning` 特例由质量契约 profile 明确声明。

## 回滚

删除 WORK 页面及生成脚本，并从质量契约、测试、文档和 SQL 允许值中移除 `work`。WORK 使用独立存储与云端分区，回滚不得删除或改写 KR、JP、EN 数据；如云端已有 WORK 数据，应先导出备份，再决定是否保留独立分区记录。
