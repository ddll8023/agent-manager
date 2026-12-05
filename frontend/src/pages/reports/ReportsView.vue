<!--
  额度与用量报表：只读本地账号与额度快照，不请求平台。

  平台概览与账号明细取最新一批快照；本期消耗按所选周期内最早与最新 used
  的差值估算，快照不足两次时显示「—」。趋势按账号展示剩余合计随时间的变化。
-->
<template>
  <div class="reports">
    <div class="toolbar">
      <h2>额度与用量</h2>
      <span class="note">数据来自本地账号、额度快照与签到记录</span>
      <div class="toolbar-actions">
        <el-radio-group v-model="period" @change="loadReport">
          <el-radio-button :value="7">近 7 天</el-radio-button>
          <el-radio-button :value="30">近 30 天</el-radio-button>
          <el-radio-button :value="0">全部</el-radio-button>
        </el-radio-group>
        <el-select v-model="platformFilter" class="filter" placeholder="全部平台" clearable @change="onPlatformChange">
          <el-option
            v-for="item in platformOptions"
            :key="item.platform"
            :label="platformMeta(item.platform).label"
            :value="item.platform"
          />
        </el-select>
        <el-select v-model="accountFilter" class="filter filter--wide" placeholder="全部账号" clearable>
          <el-option
            v-for="item in accountOptions"
            :key="item.account_id"
            :label="item.account_name"
            :value="item.account_id"
          />
        </el-select>
        <button class="am-btn" :disabled="loading" @click="loadReport">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M21 12a9 9 0 1 1-3-6.7" />
            <path d="M21 3v6h-6" />
          </svg>
          {{ loading ? '刷新中' : '刷新' }}
        </button>
      </div>
    </div>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="loadReport">重试</button>
    </p>

    <p v-if="report" class="generated">
      {{ periodLabel }} · 统计时间 {{ toLocalMinute(report.generated_at) }}
    </p>

    <section v-if="report" class="platform-grid">
      <article v-for="item in report.platforms" :key="item.platform" class="platform-card am-card">
        <header class="platform-head">
          <span class="plat-badge" :class="`plat-badge--${platformMeta(item.platform).tone}`">
            {{ platformMeta(item.platform).badge }}
          </span>
          <div>
            <p class="platform-name">{{ platformMeta(item.platform).label }}</p>
            <p class="platform-sub">账号 {{ item.accounts }} · 已刷新 {{ item.refreshed_accounts }}</p>
          </div>
        </header>
        <div class="platform-remaining">
          <strong>{{ formatQuota(item.remaining_total) }}</strong>
          <span>{{ item.unit ? `剩余合计 · ${quotaUnitLabel(item.unit)}` : '剩余合计' }}</span>
        </div>
        <p class="platform-foot">最近刷新 {{ toLocalMinute(item.refreshed_at) || '—' }}</p>
      </article>
    </section>

    <section v-if="report" class="panel am-card">
      <header class="panel-head">
        <h3>额度明细</h3>
        <span class="panel-note">本期消耗按快照差值估算；不足两个快照时显示「—」</span>
      </header>

      <table v-if="tableRows.length" class="am-table">
        <thead>
          <tr>
            <th>平台 / 账号</th>
            <th>额度分组</th>
            <th>剩余 / 总量</th>
            <th>已用</th>
            <th>本期消耗</th>
            <th>最近刷新</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in tableRows" :key="row.key">
            <td>
              <div class="account-cell">
                <span class="plat-badge" :class="`plat-badge--${platformMeta(row.account.platform).tone}`">
                  {{ platformMeta(row.account.platform).badge }}
                </span>
                <div>
                  <p class="account-name">{{ row.account.account_name }}</p>
                  <p class="account-sub">
                    {{ platformMeta(row.account.platform).label }}
                    <span v-if="!row.account.enabled" class="am-tag am-tag--mute">停用</span>
                  </p>
                </div>
              </div>
            </td>
            <td>{{ row.group ? quotaTypeLabel(row.group.quota_type) : '—' }}</td>
            <td>
              <template v-if="row.group">
                {{ formatQuota(row.group.remaining) }} / {{ formatQuota(row.group.total) }}
                <span class="unit">{{ quotaUnitLabel(row.group.unit) }}</span>
              </template>
              <span v-else class="muted">未刷新</span>
            </td>
            <td>{{ formatQuota(row.group?.used) }}</td>
            <td>{{ formatQuota(row.group?.period_used) }}</td>
            <td>{{ toLocalMinute(row.account.refreshed_at) || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="empty-inline">没有可展示的账号</p>
    </section>

    <section v-if="report" class="panel am-card">
      <header class="panel-head">
        <h3>用量趋势</h3>
        <el-select
          v-model="trendAccountId"
          class="filter filter--wide"
          placeholder="选择已刷新的账号"
          clearable
          @change="loadHistory"
        >
          <el-option
            v-for="item in refreshedAccounts"
            :key="item.account_id"
            :label="item.account_name"
            :value="item.account_id"
          />
        </el-select>
      </header>

      <p v-if="!trendAccountId" class="empty-inline">选择一个已刷新的账号查看剩余额度趋势</p>
      <p v-else-if="historyLoading" class="empty-inline">加载中…</p>
      <p v-else-if="trendPoints.length < 2" class="empty-inline">
        所选周期内有效快照不足两个，暂不能绘制趋势
      </p>
      <div v-else class="chart-wrap">
        <svg
          class="chart"
          viewBox="0 0 640 180"
          role="img"
          :aria-label="`${trendAccountName} 剩余额度趋势`"
        >
          <line
            v-for="y in gridLines"
            :key="y"
            :x1="chart.padX"
            :x2="chart.width - chart.padX"
            :y1="y"
            :y2="y"
            class="grid"
          />
          <polyline :points="trendLine" class="trend-line" />
          <circle v-for="point in trendPoints" :key="point.time" :cx="point.x" :cy="point.y" r="3.5" class="trend-dot" />
        </svg>
        <div class="chart-labels">
          <span>{{ trendStartLabel }}</span>
          <span class="chart-range">
            最低 {{ formatQuota(trendMin) }} · 最高 {{ formatQuota(trendMax) }}
          </span>
          <span>{{ trendEndLabel }}</span>
        </div>
      </div>
    </section>

    <section v-if="report" class="checkin-card am-card">
      <header class="panel-head">
        <h3>签到奖励</h3>
        <span class="panel-note">{{ periodLabel }}</span>
      </header>
      <div class="toolbar-stats">
        <div><strong>{{ report.checkins.total }}</strong><span>尝试</span></div>
        <div><strong>{{ report.checkins.success }}</strong><span>成功</span></div>
        <div><strong>{{ report.checkins.already }}</strong><span>已签</span></div>
        <div><strong class="is-err">{{ report.checkins.failed }}</strong><span>失败</span></div>
        <div><strong>{{ formatQuota(report.checkins.reward_total) }}</strong><span>奖励合计</span></div>
      </div>
    </section>

    <section v-else-if="!loading && !error" class="empty am-card">
      <p class="empty-title">暂无额度数据</p>
      <p class="empty-desc">先创建账号并在额度管理中刷新，报表才会出现可用的快照。</p>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { getQuotaReport } from '../../api/reports';
import { getQuotaHistory } from '../../api/quotas';
import { getPlatformMeta } from '../../types/account';
import { formatQuota, quotaTypeLabel, quotaUnitLabel, type QuotaHistoryBatch } from '../../types/quota';
import type { AccountQuotaReport, QuotaGroupReport, QuotaReportSummary } from '../../types/report';
import { toLocalMinute } from '../../utils/datetime';

/** 0 表示全部时间。 */
const period = ref<7 | 30 | 0>(7);
const report = ref<QuotaReportSummary | null>(null);
const loading = ref(false);
const error = ref('');

const platformFilter = ref('');
const accountFilter = ref('');

const trendAccountId = ref('');
const history = ref<QuotaHistoryBatch[]>([]);
const historyLoading = ref(false);

const chart = { width: 640, height: 180, padX: 36, padY: 20 };
const gridLines = [36, 90, 144];

const periodLabel = computed(() => (period.value === 0 ? '全部时间' : `最近 ${period.value} 天`));

const platformOptions = computed(() => report.value?.platforms ?? []);

const accountOptions = computed(() =>
  (report.value?.accounts ?? []).filter(
    (account) => !platformFilter.value || account.platform === platformFilter.value,
  ),
);

const refreshedAccounts = computed(() =>
  (report.value?.accounts ?? []).filter((account) => account.groups.length > 0),
);

const visibleAccounts = computed(() =>
  accountOptions.value.filter(
    (account) => !accountFilter.value || account.account_id === accountFilter.value,
  ),
);

interface TableRow {
  key: string;
  account: AccountQuotaReport;
  group: QuotaGroupReport | null;
}

const tableRows = computed<TableRow[]>(() =>
  visibleAccounts.value.flatMap<TableRow>((account) => {
    if (!account.groups.length) {
      return [{ key: `${account.account_id}-none`, account, group: null }];
    }
    return account.groups.map<TableRow>((group, index) => ({
      key: `${account.account_id}-${group.quota_type ?? 'group'}-${index}`,
      account,
      group,
    }));
  }),
);

const trendAccountName = computed(
  () => refreshedAccounts.value.find((item) => item.account_id === trendAccountId.value)?.account_name ?? '',
);

interface TrendPoint {
  time: number;
  value: number;
  x: number;
  y: number;
}

const trendPoints = computed<TrendPoint[]>(() => {
  const points = history.value
    .filter((batch) => batch.remaining_total !== null)
    .map((batch) => ({ time: toEpoch(batch.fetched_at), value: batch.remaining_total as number }))
    .filter((point) => Number.isFinite(point.time))
    .sort((a, b) => a.time - b.time);
  if (points.length < 2) {
    return [];
  }

  const minTime = points[0].time;
  const maxTime = points[points.length - 1].time;
  const values = points.map((point) => point.value);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);
  const timeSpan = maxTime - minTime || 1;
  const valueSpan = maxValue - minValue;
  const plotWidth = chart.width - chart.padX * 2;
  const plotHeight = chart.height - chart.padY * 2;

  return points.map((point) => {
    const ratio = valueSpan === 0 ? 0.5 : (point.value - minValue) / valueSpan;
    return {
      ...point,
      x: chart.padX + ((point.time - minTime) / timeSpan) * plotWidth,
      y: chart.height - chart.padY - ratio * plotHeight,
    };
  });
});

const trendLine = computed(() => trendPoints.value.map((point) => `${point.x},${point.y}`).join(' '));
const trendMin = computed(() => Math.min(...trendPoints.value.map((point) => point.value)));
const trendMax = computed(() => Math.max(...trendPoints.value.map((point) => point.value)));
const trendStartLabel = computed(() =>
  trendPoints.value.length
    ? toLocalMinute(new Date(trendPoints.value[0].time).toISOString())
    : '',
);
const trendEndLabel = computed(() =>
  trendPoints.value.length
    ? toLocalMinute(
        new Date(trendPoints.value[trendPoints.value.length - 1].time).toISOString(),
      )
    : '',
);

async function loadReport(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    report.value = await getQuotaReport(period.value === 0 ? null : period.value);
    const refreshed = report.value.accounts.filter((account) => account.groups.length > 0);
    if (!refreshed.some((account) => account.account_id === trendAccountId.value)) {
      trendAccountId.value = refreshed[0]?.account_id ?? '';
    }
    await loadHistory();
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
}

async function loadHistory(): Promise<void> {
  if (!trendAccountId.value) {
    history.value = [];
    return;
  }
  historyLoading.value = true;
  try {
    history.value = await getQuotaHistory(
      trendAccountId.value,
      period.value === 0 ? null : period.value,
    );
  } catch {
    history.value = [];
  } finally {
    historyLoading.value = false;
  }
}

function onPlatformChange(): void {
  if (
    accountFilter.value &&
    !accountOptions.value.some((account) => account.account_id === accountFilter.value)
  ) {
    accountFilter.value = '';
  }
}

function platformMeta(platform: string) {
  return getPlatformMeta(platform);
}

/** 后端时间是 naive UTC，补 Z 后再转时间戳。 */
function toEpoch(value: string): number {
  const normalized = value.endsWith('Z') || /[+-]\d{2}:\d{2}$/.test(value) ? value : `${value}Z`;
  return new Date(normalized).getTime();
}

onMounted(loadReport);
</script>

<style scoped>
.reports {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.toolbar h2 {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
}
.note {
  color: var(--am-text-3);
  font-size: 11.5px;
}
.toolbar-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.filter {
  width: 140px;
}
.filter--wide {
  width: 180px;
}
.alert {
  margin: 0;
  padding: 9px 12px;
  border: 1px solid var(--am-err-soft);
  border-radius: var(--am-radius-sm);
  background: var(--am-err-soft);
  color: var(--am-err);
  font-size: 12.5px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.generated {
  margin: 0;
  color: var(--am-text-3);
  font-size: 11.5px;
}
.platform-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
}
.platform-card {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.platform-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
.platform-name {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.platform-sub {
  margin: 2px 0 0;
  color: var(--am-text-3);
  font-size: 11px;
}
.platform-remaining {
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.platform-remaining strong {
  font-size: 22px;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.platform-remaining span {
  color: var(--am-text-3);
  font-size: 11px;
}
.platform-foot {
  margin: 0;
  color: var(--am-text-3);
  font-size: 11px;
}
.panel {
  overflow: hidden;
}
.panel-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 12px 14px;
  border-bottom: 1px solid var(--am-border);
}
.panel-head h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.panel-note {
  color: var(--am-text-3);
  font-size: 11.5px;
  text-align: right;
}
.account-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}
.account-name {
  margin: 0;
  font-size: 12.5px;
  font-weight: 500;
}
.account-sub {
  margin: 2px 0 0;
  color: var(--am-text-3);
  font-size: 11px;
  display: flex;
  align-items: center;
  gap: 6px;
}
.unit {
  color: var(--am-text-3);
  font-size: 11px;
}
.muted {
  color: var(--am-text-3);
}
.empty-inline {
  margin: 0;
  padding: 16px 14px;
  color: var(--am-text-3);
  font-size: 12px;
}
.chart-wrap {
  padding: 12px 14px 14px;
}
.chart {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}
.grid {
  stroke: var(--am-border);
  stroke-width: 1;
}
.trend-line {
  fill: none;
  stroke: var(--am-brand);
  stroke-width: 2;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.trend-dot {
  fill: var(--am-brand);
  stroke: var(--am-panel);
  stroke-width: 1.5;
}
.chart-labels {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  color: var(--am-text-3);
  font-size: 11px;
  margin-top: 6px;
}
.chart-range {
  text-align: center;
}
.checkin-card {
  padding: 0;
  overflow: hidden;
}
.toolbar-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 24px;
  padding: 12px 14px 14px;
}
.toolbar-stats div {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 64px;
}
.toolbar-stats strong {
  font-size: 18px;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}
.toolbar-stats span {
  color: var(--am-text-3);
  font-size: 11px;
}
.is-err {
  color: var(--am-err);
}
.empty {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin: 0;
}
.empty-title {
  margin: 0;
  color: var(--am-text);
  font-size: 13.5px;
  font-weight: 600;
}
.empty-desc {
  margin: 0;
  color: var(--am-text-3);
  font-size: 12.5px;
}
</style>
