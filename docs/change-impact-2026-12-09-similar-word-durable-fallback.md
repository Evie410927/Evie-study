# 相近表达直接变更双层耐久影响分析

## 问题与完成标准

- 问题：详情/复习的相近表达新增、删除和排序仍同步判断 localStorage；手机浏览器 localStorage 受容量或权限限制时，尚未等待已排队的 IndexedDB 快照就提前提示保存失败。
- 用户可观察结果：点击相近表达 `+` 后，localStorage 可用时立即完成；不可用时等待 IndexedDB，成功则正常显示关联且不出现假失败。
- 完成标准：KR/JP/EN 三端直接关系变更都执行双层耐久确认；两层都失败时恢复变更前状态；等待期间不启动重复关系事务。
- 不在范围内：不改变相近表达字段结构、自动推荐规则、云端协议、词库数据或新增/编辑弹窗草稿行为。

## 影响范围

- [x] KR / JP / EN 应用镜像逻辑
- [x] `manualSimilarWordIds` / `hiddenSimilarWordIds` 直接变更
- [x] localStorage / IndexedDB 耐久确认
- [x] 云同步待上传状态回滚
- [ ] 数据迁移或字段变更
- [ ] Supabase 表结构、RLS 或资源库

## 风险与回滚

- 异步风险：localStorage 失败后存在短暂等待期；使用 in-flight 守卫防止重复事务。
- 数据风险：两层失败时按变更前完整词库与待上传快照回滚，避免单向关联或内存脏状态。
- 回滚方法：回退本次提交即可恢复旧同步判定；无数据迁移。

## 验证计划

- 静态契约：三端包含直接关系变更快照、IndexedDB 等待、失败回滚和 in-flight 守卫。
- Selenium：三端模拟 localStorage 拒绝但 IndexedDB 成功，验证 `+` 添加关系成功且无假失败；再模拟双层失败并验证关系和待办零变化。
- 完整运行 `python test_vocab_apps.py` 与 `python scripts/run_quality_gate.py`。
- 部署后验证三端 GitHub Pages 包含新耐久方法及契约文案。
