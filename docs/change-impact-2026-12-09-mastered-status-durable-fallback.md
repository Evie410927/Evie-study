# 学习状态切换双层耐久影响分析

## 问题与完成标准

- 问题：列表、详情、复习及相近表达共用的 `toggleMastered()` 仍同步判断 localStorage；localStorage 受限时，即使 IndexedDB 可以保存，也会提前提示失败。
- 用户可观察结果：切换“学习中/已掌握”时，localStorage 可用则立即完成；不可用则等待 IndexedDB，成功后所有视图统一更新且不误报。
- 完成标准：KR/JP/EN 三端状态切换均执行双层耐久确认；两层失败时完整回滚；等待期间拒绝重复切换。
- 不在范围内：不改变 `mastered` 字段、SRS 四级评分规则、云端数据结构或筛选语义。

## 影响范围

- [x] 列表、详情、复习与相近表达状态控件
- [x] KR / JP / EN 镜像逻辑
- [x] localStorage / IndexedDB 与待上传状态
- [ ] 数据迁移、Supabase 表或 RLS

## 风险与回滚

- 异步风险：备用存储确认期间可能重复点击；使用全局状态事务守卫并临时禁用同词条控件。
- 数据风险：双层失败按变更前完整词库和待上传快照回滚，避免内存状态与持久化状态不一致。
- 回滚方法：回退本次提交；字段和存量数据无需迁移。

## 验证计划

- 静态契约：三端 `toggleMastered()` 使用直接词库变更快照、双层确认、失败回滚和 in-flight 守卫。
- Selenium：模拟 localStorage 失败但 IndexedDB 成功，验证状态持久化、控件同步及无假失败；模拟双层失败，验证状态和待办原子回滚。
- 完整运行 `python test_vocab_apps.py` 与 `python scripts/run_quality_gate.py`。
- 部署后确认三端 GitHub Pages 已包含新的状态事务逻辑。
