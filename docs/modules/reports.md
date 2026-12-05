# 额度与用量报表

模块标识：`reports`。返回 [项目结构](../项目结构文档.md)。日志与设置见 [日志与设置](logs-settings.md)。

报表只读本地账号、额度快照与签到记录，不触发平台请求。

## 周期

`POST /reports/quota` 的 `days` 控制统计窗口：`7` 为最近 7 天，`30` 为最近 30 天，`null` 为全部时间。窗口按 `datetime.utcnow()` 计算，与库内 naive UTC 口径一致。

平台概览与账号明细取各账号最新一批快照，不受周期限制；本期消耗与签到摘要按周期统计。

## 报表内容

| 块 | 数据来源 | 口径 |
| --- | --- | --- |
| 平台概览 | `accounts` + `quota_snapshots` | 账号总数、已刷新账号数、可求和账号的剩余合计与单位、最近刷新 |
| 额度明细 | `quota_snapshots` 最新批次 | 每个账号按 `quota_type` 展开；剩余、总量、已用、单位、最近刷新 |
| 本期消耗 | 周期内快照 | 取每个账号/分组最早与最新快照的 `used` 差值；不足两个快照或 `used` 缺失时为空；最新小于最早按周期内重置处理，取最新 `used` |
| 用量趋势 | `POST /quotas/history` | 单账号按 `fetched_at` 升序的 `remaining_total` 序列；有效点不足两个时提示快照不足 |
| 签到奖励 | `checkin_records` | 尝试、成功、已签、失败与 `reward_value` 合计；不补平台单位 |

## 边界

- 额度快照只在手动刷新时写入，趋势点与「本期消耗」的精度取决于刷新频率；报表不主动查询平台。
- 到期/重置时间暂不展示：WorkBuddy / TRAE 没有可靠字段，Qoder 的逐包到期时间尚未写入快照。
- 没有 Token、请求数、模型级用量，报表不展示这些维度。
- 删除账号后快照仍保留 `account_id`，但无法关联平台，平台概览与趋势中归入「未知平台」。
- 报表不导出；日志 CSV 导出属于 [日志与设置](logs-settings.md)。

## 实现位置

| 层 | 文件 |
| --- | --- |
| 报表接口 | `backend/src/agent_manager/api/reports.py` |
| 报表聚合 | `backend/src/agent_manager/services/reports.py` |
| Schema | `backend/src/agent_manager/schemas/reports.py` |
| 历史接口 | `backend/src/agent_manager/api/quotas.py`、`services/quotas.py` |
| 页面 | `frontend/src/pages/reports/ReportsView.vue` |
| 请求与类型 | `frontend/src/api/reports.ts`、`api/quotas.ts`、`types/report.ts`、`types/quota.ts` |
