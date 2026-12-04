<!--
  签到管理：今日状态 + 单账号签到 + 历史记录。

  状态列不把「查询失败」渲染成「未签到」：两者在界面上必须可区分，
  否则用户会对着一个其实签不了的账号反复点。签到只按单账号执行，不提供批量：
  一次点击对多个账号产生写操作，收益不足以抵消误操作代价。
-->
<template>
  <div class="checkins">
    <div class="toolbar">
      <h2>签到管理</h2>
      <span class="note">{{ rows.length }} 个账号</span>
      <button class="am-btn" :disabled="loading" @click="load">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M21 12a9 9 0 1 1-3-6.7" />
          <path d="M21 3v6h-6" />
        </svg>
        {{ loading ? '查询中' : '刷新状态' }}
      </button>
    </div>

    <p class="hint">
      状态为实时查询平台的结果；历史记录来自本地，成功与失败都保留。
      签到按钮会真实领取当日额度，不可撤销；标注「未实测」表示该接口尚未在本机验证过，
      首次点击即为验证动作。
    </p>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <section v-if="!loading && !rows.length" class="empty am-card">
      <p class="empty-title">还没有可签到的账号</p>
      <p class="empty-desc">先在账号管理页创建账号并完成登录。</p>
    </section>

    <div v-else class="panel am-card">
      <table class="am-table">
        <thead>
          <tr>
            <th>账号</th>
            <th>今日状态</th>
            <th>本周</th>
            <th>连续天数</th>
            <th>累计</th>
            <th class="col-op">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.account.id">
            <td>
              <div class="account-cell">
                <span class="plat-badge" :class="`plat-badge--${row.meta.tone}`">{{ row.meta.badge }}</span>
                <div class="account-text">
                  <span class="is-strong">{{ row.account.name }}</span>
                  <span class="activity">{{ activityLabel(row.status) }}</span>
                </div>
              </div>
            </td>
            <td>
              <span v-if="row.status?.error" class="am-tag am-tag--err" :title="row.status.error">
                状态未知
              </span>
              <span v-else-if="!row.status?.active" class="am-tag am-tag--mute">活动未开放</span>
              <span v-else-if="row.status.checked_in" class="am-tag am-tag--ok">已签到</span>
              <span v-else class="am-tag am-tag--warn">未签到</span>
              <span v-if="row.status?.error" class="row-note">{{ row.status.error }}</span>
            </td>
            <td>
              <div v-if="row.status?.week_progress.length" class="week" aria-label="本周签到进度">
                <i
                  v-for="(done, index) in row.status.week_progress"
                  :key="index"
                  class="day"
                  :class="{ 'day--done': done }"
                ></i>
              </div>
              <span v-else class="dash">—</span>
            </td>
            <td class="is-num">{{ row.status?.streak_days ?? '—' }}</td>
            <td class="is-num">{{ formatQuota(row.status?.total_credits) }}</td>
            <td class="col-op">
              <div class="op-cell">
                <span
                  v-if="row.status && !row.status.claim_verified"
                  class="am-tag am-tag--mute tag-tiny"
                  title="该接口尚未在本机实测，点击签到即为验证动作"
                >未实测</span>
                <button
                  class="am-btn am-btn--primary btn-claim"
                  :disabled="!canClaim(row) || claiming.has(row.account.id)"
                  @click="claim(row.account)"
                >
                  {{ claimLabel(row) }}
                </button>
              </div>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div class="history-head">
      <h3>签到历史</h3>
      <span class="note">共 {{ history.total }} 条</span>
    </div>

    <div class="panel am-card">
      <table class="am-table">
        <thead>
          <tr>
            <th>时间</th>
            <th>账号</th>
            <th>结果</th>
            <th>奖励</th>
            <th>来源</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="record in history.items" :key="record.id">
            <td class="is-mono">{{ toLocalSecond(record.attempted_at) }}</td>
            <td>{{ accountName(record.account_id) }}</td>
            <td>
              <span class="am-tag" :class="`am-tag--${getCheckinStatusMeta(record.status).tone}`">
                {{ getCheckinStatusMeta(record.status).label }}
              </span>
            </td>
            <td class="is-num">{{ formatQuota(record.reward_value) }}</td>
            <td>{{ record.source === 'auto' ? '自动' : '手动' }}</td>
            <td class="message">{{ record.message || '—' }}</td>
          </tr>
          <tr v-if="!history.items.length">
            <td colspan="6" class="empty-cell">还没有签到记录</td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-if="history.total > history.page_size" class="pager">
      <button class="am-btn" :disabled="history.page <= 1" @click="goPage(history.page - 1)">上一页</button>
      <span class="note">{{ history.page }} / {{ totalPages }}</span>
      <button class="am-btn" :disabled="history.page >= totalPages" @click="goPage(history.page + 1)">
        下一页
      </button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { listAccounts } from '../../api/accounts';
import { claimCheckin, getCheckinOverview, getCheckinStatus, listCheckinRecords } from '../../api/checkins';
import { toLocalSecond } from '../../utils/datetime';
import { getPlatformMeta, type Account, type PlatformMeta } from '../../types/account';
import { formatQuota } from '../../types/quota';
import {
  describeCheckinResult,
  getCheckinStatusMeta,
  type CheckinRecordPage,
  type CheckinStatus,
} from '../../types/checkin';

interface CheckinRow {
  account: Account;
  meta: PlatformMeta;
  status: CheckinStatus | null;
}

const accounts = ref<Account[]>([]);
const statuses = ref<CheckinStatus[]>([]);
const loading = ref(false);
const error = ref('');

/** 正在签到的账号 id，锁按钮避免重复提交。 */
const claiming = reactive(new Set<string>());

const history = ref<CheckinRecordPage>({ items: [], total: 0, page: 1, page_size: 10 });

const rows = computed<CheckinRow[]>(() => {
  const byAccount = new Map(statuses.value.map((item) => [item.account_id, item]));
  return accounts.value.map((account) => ({
    account,
    meta: getPlatformMeta(account.platform),
    status: byAccount.get(account.id) ?? null,
  }));
});

const totalPages = computed(() => Math.max(1, Math.ceil(history.value.total / history.value.page_size)));

/** 账号状态与历史一起刷新；状态查询失败只影响状态列，不阻断历史展示。 */
async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    const [accountList, overview] = await Promise.all([listAccounts(), getCheckinOverview()]);
    accounts.value = accountList;
    statuses.value = overview;
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
  await loadHistory(history.value.page);
}

/** 历史单独查询：签到后只需刷新这一块，不必重打所有账号的状态接口。 */
async function loadHistory(page: number): Promise<void> {
  try {
    history.value = await listCheckinRecords({ page, page_size: history.value.page_size });
  } catch (err) {
    ElMessage.error(`签到历史加载失败：${(err as Error).message}`);
  }
}

onMounted(load);

function goPage(page: number): void {
  void loadHistory(page);
}

/** 只有活动开放且今日未签的账号才允许点击，其余情况给出具体原因。 */
function canClaim(row: CheckinRow): boolean {
  return Boolean(row.status && row.status.active && !row.status.checked_in && !row.status.error);
}

function claimLabel(row: CheckinRow): string {
  if (claiming.has(row.account.id)) {
    return '签到中…';
  }
  if (!row.status) {
    return '状态未知';
  }
  if (row.status.error) {
    return '不可签到';
  }
  if (!row.status.active) {
    return '活动未开放';
  }
  if (row.status.checked_in) {
    return '今日已签';
  }
  return '签到';
}

/** 执行签到：结果按平台语义提示，已签与不满足条件都不当错误。 */
async function claim(account: Account): Promise<void> {
  claiming.add(account.id);
  try {
    const result = await claimCheckin(account.id);
    const text = describeCheckinResult(result);
    if (result.outcome === 'success') {
      ElMessage.success(`「${account.name}」${text}`);
    } else if (result.outcome === 'already') {
      ElMessage.info(`「${account.name}」${text}`);
    } else {
      ElMessage.warning(`「${account.name}」${text}`);
    }
    // 签到改变了今日状态与活动累计，重查该账号状态
    await refreshStatus(account.id);
    await loadHistory(1);
  } catch (err) {
    ElMessage.error((err as Error).message);
  } finally {
    claiming.delete(account.id);
  }
}

/** 只刷新一个账号的状态：调单账号接口并就地替换，保持原有行序。 */
async function refreshStatus(accountId: string): Promise<void> {
  try {
    const updated = await getCheckinStatus(accountId);
    statuses.value = statuses.value.map((item) => (item.account_id === accountId ? updated : item));
  } catch {
    // 状态刷新失败不影响签到结果提示，下次「刷新状态」会纠正
  }
}

function activityLabel(status: CheckinStatus | null): string {
  if (!status || status.error) {
    return '—';
  }
  return status.activity_name || '签到活动';
}

function accountName(accountId: string): string {
  return accounts.value.find((item) => item.id === accountId)?.name ?? accountId.slice(0, 8);
}
</script>

<style scoped>
.checkins {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 8px;
}
.toolbar h2 {
  margin: 0;
  font-size: 15px;
  font-weight: 600;
}
.toolbar .am-btn {
  margin-left: auto;
}
.note {
  color: var(--am-text-3);
  font-size: 12px;
}
.hint {
  margin: 0;
  color: var(--am-text-3);
  font-size: 12px;
}
.alert {
  margin: 0;
  padding: 8px 12px;
  border: 1px solid var(--am-err-soft);
  border-radius: var(--am-radius-sm);
  background: var(--am-err-soft);
  color: var(--am-err);
  font-size: 12.5px;
  display: flex;
  align-items: center;
  gap: 10px;
}
.empty {
  margin: 0;
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.empty-title {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
}
.empty-desc {
  margin: 0;
  color: var(--am-text-3);
  font-size: 12.5px;
}
.panel {
  overflow: hidden;
}
.account-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}
.account-text {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
}
.activity {
  color: var(--am-text-3);
  font-size: 11px;
}
.row-note {
  display: block;
  margin-top: 3px;
  max-width: 220px;
  color: var(--am-text-3);
  font-size: 11px;
  white-space: normal;
}
.week {
  display: flex;
  gap: 3px;
}
.day {
  width: 8px;
  height: 8px;
  border-radius: 2px;
  background: var(--am-panel-2);
  border: 1px solid var(--am-border-strong);
}
.day--done {
  background: var(--am-ok);
  border-color: var(--am-ok);
}
.dash {
  color: var(--am-text-3);
}
.col-op {
  text-align: right;
}
.op-cell {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
}
.tag-tiny {
  font-size: 10px;
  padding: 0 5px;
}
.btn-claim {
  height: 26px;
  padding: 0 10px;
  font-size: 12px;
}
.history-head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  margin-top: 6px;
}
.history-head h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.message {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--am-text-3);
}
.empty-cell {
  padding: 18px;
  text-align: center;
  color: var(--am-text-3);
}
.pager {
  display: flex;
  align-items: center;
  gap: 10px;
}
</style>
