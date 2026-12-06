<!--
  首页总览。

  额度来自本地快照，签到状态与签到管理页同源：都走 `/checkins/overview`
  实时查询平台。两处不能各用一份数据，否则平台侧已签、本地没有记录时会
  显示成未签到。查询失败的账号显示「状态未知」，不按未签到处理。
-->
<template>
  <div class="dash">
    <div class="section-head">
      <h2>今日概览</h2>
      <span class="note">数据来源：账号列表 + 本地额度快照 + 实时签到状态</span>
      <button class="am-btn" :disabled="loading" @click="load">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M21 12a9 9 0 1 1-3-6.7" />
          <path d="M21 3v6h-6" />
        </svg>
        {{ loading ? '刷新中' : '刷新' }}
      </button>
    </div>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <section class="stat-grid">
      <div class="stat am-card">
        <div class="stat-label">账号总数</div>
        <div class="stat-value">{{ stats.total }}<small>个</small></div>
        <div class="stat-foot">
          <span class="am-tag am-tag--ok">正常 {{ stats.active }}</span>
          <span>覆盖 {{ platforms.length }} 个平台</span>
        </div>
      </div>
      <div class="stat am-card">
        <div class="stat-label">启用账号</div>
        <div class="stat-value">{{ stats.enabled }}<small>/ {{ stats.total }}</small></div>
        <div class="stat-foot">
          <span class="am-tag am-tag--mute">停用 {{ stats.disabled }}</span>
        </div>
      </div>
      <div class="stat am-card">
        <div class="stat-label">异常账号</div>
        <div class="stat-value">{{ stats.abnormal }}<small>个</small></div>
        <div class="stat-foot">
          <span v-if="stats.abnormal" class="am-tag am-tag--err">需处理</span>
          <span v-else class="am-tag am-tag--ok">无异常</span>
        </div>
      </div>
      <div class="stat am-card">
        <div class="stat-label">最近更新</div>
        <div class="stat-value small">{{ stats.latest || '—' }}</div>
        <div class="stat-foot">
          <span class="am-tag am-tag--mute">本地账号数据</span>
        </div>
      </div>
    </section>

    <div class="section-head">
      <h3>平台概览</h3>
      <span class="note">额度单位按平台独立展示，不跨平台求和</span>
    </div>

    <section v-if="platforms.length" class="platform-grid">
      <article v-for="platform in platforms" :key="platform.name" class="card am-card">
        <div class="card-head">
          <span class="plat-badge" :class="`plat-badge--${platform.meta.tone}`">
            {{ platform.meta.badge }}
          </span>
          <div class="card-title">{{ platform.meta.label }}</div>
          <span class="am-tag" :class="platform.active ? 'am-tag--ok' : 'am-tag--mute'">
            正常 {{ platform.active }} / {{ platform.total }}
          </span>
        </div>
        <div class="card-body">
          <div class="metric-row">
            <span class="k">剩余额度</span>
            <span v-if="platform.remaining !== null" class="v">
              {{ formatQuota(platform.remaining) }}<em class="unit">{{ platform.unit }}</em>
            </span>
            <span v-else class="pending">未刷新</span>
          </div>
          <div class="metric-row">
            <span class="k">今日签到</span>
            <span v-if="platform.checkedTotal" class="v">
              {{ platform.checkedCount }} / {{ platform.checkedTotal }}
            </span>
            <span v-else class="pending">—</span>
          </div>
          <div class="metric-row">
            <span class="k">异常账号</span>
            <span class="v">{{ platform.abnormal }}</span>
          </div>
        </div>
      </article>
    </section>
    <p v-else-if="!loading" class="empty am-card">暂无账号，先在「账号管理」添加。</p>

    <section class="panel am-card">
      <div class="panel-head">
        <h3>账号列表</h3>
        <span class="note">{{ accounts.length }} 条</span>
        <router-link class="am-btn" :to="{ name: 'accounts' }">查看全部</router-link>
      </div>
      <table class="am-table">
        <thead>
          <tr>
            <th>账号名称</th>
            <th>平台</th>
            <th>账号标识</th>
            <th>状态</th>
            <th>剩余额度</th>
            <th>今日签到</th>
            <th>最后更新</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="account in accounts" :key="account.id">
            <td class="is-strong">{{ account.name }}</td>
            <td>{{ getPlatformMeta(account.platform).label }}</td>
            <td class="is-mono">{{ mask(account.account_identifier) }}</td>
            <td>
              <span class="am-tag" :class="`am-tag--${getStatusMeta(account.status).tone}`">
                {{ getStatusMeta(account.status).label }}
              </span>
            </td>
            <td class="is-num">{{ quotaText(account.id) }}</td>
            <td>
              <span
                v-if="!checkinStatuses[account.id] || checkinStatuses[account.id].error"
                class="am-tag am-tag--mute"
                :title="checkinStatuses[account.id]?.error ?? '签到状态查询失败'"
              >状态未知</span>
              <span v-else-if="checkinStatuses[account.id].checked_in" class="am-tag am-tag--ok">已签到</span>
              <span v-else class="am-tag am-tag--mute">未签到</span>
            </td>
            <td class="is-mono">{{ toLocalMinute(account.updated_at) }}</td>
          </tr>
          <tr v-if="!accounts.length">
            <td colspan="7" class="empty-cell">{{ loading ? '加载中…' : '暂无数据' }}</td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue';
import { listAccounts } from '../../api/accounts';
import { listQuotas } from '../../api/quotas';
import { getCheckinOverview } from '../../api/checkins';
import { getPlatformMeta, getStatusMeta, type Account } from '../../types/account';
import type { CheckinStatus } from '../../types/checkin';
import { toLocalMinute } from '../../utils/datetime';
import { maskIdentifier } from '../../utils/mask';
import { formatQuota, quotaUnitLabel, type AccountQuota } from '../../types/quota';

const accounts = ref<Account[]>([]);
const quotas = ref<AccountQuota[]>([]);
/** 账号 id → 平台实时签到状态；与签到管理页共用同一接口，不另存一份口径 */
const checkinStatuses = ref<Record<string, CheckinStatus>>({});
const loading = ref(false);
const error = ref('');

/**
 * 拉账号与额度；签到状态单独加载。
 *
 * 平台签到查询可能比本地接口慢得多，放进同一个 Promise.all 会让账号和
 * 额度一起等超时。签到列在结果返回前显示「状态未知」。
 */
async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    const [accountList, quotaList] = await Promise.all([listAccounts(), listQuotas()]);
    accounts.value = accountList;
    quotas.value = quotaList;
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
  void loadCheckins();
}

/**
 * 拉取实时签到状态；失败时清空并按「状态未知」展示。
 * 既不能把查询失败当成未签到，也不能把上一次的旧状态留到这次失败之后。
 */
async function loadCheckins(): Promise<void> {
  try {
    const overview = await getCheckinOverview();
    checkinStatuses.value = Object.fromEntries(
      overview.map((status) => [status.account_id, status] as const),
    );
  } catch {
    checkinStatuses.value = {};
  }
}

onMounted(load);

const stats = computed(() => {
  const total = accounts.value.length;
  const enabled = accounts.value.filter((a) => a.enabled).length;
  const active = accounts.value.filter((a) => a.status === 'ACTIVE' && a.enabled).length;
  const abnormal = accounts.value.filter(
    (a) => a.status === 'EXPIRED' || a.status === 'ERROR',
  ).length;
  const latest = accounts.value
    .map((a) => a.updated_at)
    .sort()
    .at(-1);
  return {
    total,
    enabled,
    active,
    disabled: total - enabled,
    abnormal,
    latest: latest ? toLocalMinute(latest) : '',
  };
});

/** 按平台分组的账号统计，平台顺序跟随数据出现顺序。 */
const platforms = computed(() => {
  const grouped = new Map<string, Account[]>();
  for (const account of accounts.value) {
    const list = grouped.get(account.platform) ?? [];
    list.push(account);
    grouped.set(account.platform, list);
  }
  const quotaByAccount = new Map(quotas.value.map((item) => [item.account_id, item]));
  return Array.from(grouped, ([name, list]) => {
    // 额度只累加同单位值：跨单位相加没有意义，单位不一致时整体不给合计
    const quotaKnown = list
      .map((account) => quotaByAccount.get(account.id))
      .filter((item): item is AccountQuota => Boolean(item) && item!.remaining_total !== null);
    const units = new Set(quotaKnown.map((item) => item.snapshots[0]?.unit ?? ''));
    const remaining =
      quotaKnown.length && units.size === 1
        ? quotaKnown.reduce((sum, item) => sum + (item.remaining_total ?? 0), 0)
        : null;
    // 只统计拿到有效状态的账号：查询失败的账号显示「状态未知」，不能算作未签到
    const checkinKnown = list
      .map((account) => checkinStatuses.value[account.id])
      .filter((status): status is CheckinStatus => Boolean(status) && !status!.error);
    return {
      name,
      meta: getPlatformMeta(name),
      total: list.length,
      active: list.filter((a) => a.status === 'ACTIVE' && a.enabled).length,
      abnormal: list.filter((a) => a.status === 'EXPIRED' || a.status === 'ERROR').length,
      remaining,
      unit: remaining === null ? '' : quotaUnitLabel(quotaKnown[0]?.snapshots[0]?.unit ?? null),
      checkedCount: checkinKnown.filter((status) => status.checked_in).length,
      checkedTotal: checkinKnown.length,
    };
  });
});

/** 单账号剩余额度文案；从未刷新的账号返回「—」，与真实的 0 区分。 */
function quotaText(accountId: string): string {
  const quota = quotas.value.find((item) => item.account_id === accountId);
  if (!quota || quota.remaining_total === null) {
    return '—';
  }
  return `${formatQuota(quota.remaining_total)} ${quotaUnitLabel(quota.snapshots[0]?.unit ?? null)}`;
}

/** 账号标识脱敏：规则集中在 utils/mask.ts，与账号页共用。 */
const mask = maskIdentifier;
</script>

<style scoped>
.dash {
  display: flex;
  flex-direction: column;
  gap: 14px;
}
.section-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.section-head h2,
.section-head h3,
.panel-head h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.section-head h2 {
  font-size: 13.5px;
}
.section-head .am-btn,
.panel-head .am-btn {
  margin-left: auto;
  height: 26px;
  font-size: 12px;
  text-decoration: none;
}
.note {
  font-size: 11.5px;
  color: var(--am-text-3);
}

.alert {
  display: flex;
  align-items: center;
  gap: 10px;
  margin: 0;
  padding: 9px 12px;
  border: 1px solid var(--am-err-soft);
  border-radius: var(--am-radius-sm);
  background: var(--am-err-soft);
  color: var(--am-err);
  font-size: 12.5px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
}
.stat {
  padding: 13px 14px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.stat-label {
  font-size: 11.5px;
  color: var(--am-text-3);
}
.stat-value {
  font-size: 23px;
  font-weight: 600;
  line-height: 1.25;
  letter-spacing: -0.4px;
  font-variant-numeric: tabular-nums;
}
.stat-value.small {
  font-size: 15px;
  letter-spacing: 0;
  line-height: 1.7;
  color: var(--am-text-2);
}
.stat-value small {
  margin-left: 3px;
  font-size: 12px;
  font-weight: 400;
  color: var(--am-text-3);
}
.stat-foot {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--am-text-3);
}

.platform-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px;
}
.card {
  overflow: hidden;
}
.card-head {
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 11px 14px;
  border-bottom: 1px solid var(--am-border);
}
.plat-badge {
  width: 24px;
  height: 24px;
}
.card-title {
  font-size: 13px;
  font-weight: 600;
}
.card-head .am-tag {
  margin-left: auto;
}
.card-body {
  padding: 11px 14px;
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.metric-row {
  display: flex;
  align-items: baseline;
  gap: 8px;
  font-size: 12.5px;
}
.metric-row .k {
  min-width: 58px;
  font-size: 11.5px;
  color: var(--am-text-3);
}
.metric-row .v {
  font-weight: 600;
  color: var(--am-text);
  font-variant-numeric: tabular-nums;
}
/* 额度单位用小字后缀，避免与数值同权重导致「1266.51 积分」被读成两个值 */
.metric-row .unit {
  margin-left: 3px;
  font-style: normal;
  font-size: 11px;
  font-weight: 500;
  color: var(--am-text-3);
}
.pending {
  color: var(--am-text-3);
  font-size: 11.5px;
  padding: 0 5px;
  border: 1px dashed var(--am-border-strong);
  border-radius: 5px;
}

.empty {
  margin: 0;
  padding: 18px;
  text-align: center;
  color: var(--am-text-3);
  font-size: 12.5px;
}

.panel {
  overflow: hidden;
}
.panel-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--am-border);
}
.empty-cell {
  text-align: center;
  color: var(--am-text-3);
  padding: 22px 14px;
}

@media (max-width: 1100px) {
  .stat-grid {
    grid-template-columns: repeat(2, 1fr);
  }
  .platform-grid {
    grid-template-columns: 1fr;
  }
}
</style>
