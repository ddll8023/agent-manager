<!--
  额度管理：按账号展示最新一批额度快照。

  页面打开只读本地快照（/quotas/list），不触发平台请求；「刷新」才真实查询平台
  并写入新快照。分组明细照平台原始结构展示，不合并成单一总数：套餐基础、
  赠送、购买、奖励的可用性与期限各不相同，合并会掩盖差异。
-->
<template>
  <div class="quotas">
    <div class="toolbar">
      <h2>额度管理</h2>
      <span class="note">{{ cards.length }} 个账号</span>
      <button class="am-btn" :disabled="loading" @click="load">刷新列表</button>
      <button
        class="am-btn am-btn--primary"
        :disabled="refreshingAll || !cards.length"
        @click="refreshAll"
      >
        {{ refreshingAll ? `查询中 ${progress}/${cards.length}` : '全部刷新' }}
      </button>
    </div>

    <p class="hint">
      「全部刷新」依次真实查询各平台额度并保存快照；打开页面本身不发平台请求。
      平台未返回的数值显示为「—」，不按 0 处理。
    </p>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <section v-if="!loading && !cards.length" class="empty am-card">
      <p class="empty-title">还没有可查询的账号</p>
      <p class="empty-desc">先在账号管理页创建账号并完成登录，额度才会出现在这里。</p>
    </section>

    <p v-else-if="loading && !cards.length" class="empty am-card">加载中…</p>

    <div v-else class="grid">
      <article v-for="card in cards" :key="card.account.id" class="card am-card">
        <header class="card-head">
          <span class="plat-badge" :class="`plat-badge--${card.meta.tone}`">{{ card.meta.badge }}</span>
          <div class="who">
            <p class="name">{{ card.account.name }}</p>
            <p class="sub">{{ card.meta.label }}</p>
          </div>
          <button
            class="link"
            :disabled="refreshing.has(card.account.id)"
            @click="refreshOne(card.account)"
          >
            {{ refreshing.has(card.account.id) ? '查询中…' : '刷新' }}
          </button>
        </header>

        <div class="total">
          <p class="total-num">
            {{ formatQuota(card.quota?.remaining_total) }}
            <span class="total-unit">{{ unitOf(card.quota) }}</span>
          </p>
          <p class="total-label">剩余合计</p>
        </div>

        <ul v-if="card.quota?.snapshots.length" class="groups">
          <li v-for="group in card.quota.snapshots" :key="group.id" class="group">
            <div class="group-row">
              <span>{{ quotaTypeLabel(group.quota_type) }}</span>
              <span class="group-num">
                {{ formatQuota(group.remaining) }} / {{ formatQuota(group.total) }}
              </span>
            </div>
            <div
              class="bar"
              role="img"
              :aria-label="`${quotaTypeLabel(group.quota_type)} 已用 ${usedPercent(group)}%`"
            >
              <i class="bar-fill" :style="{ width: `${usedPercent(group)}%` }"></i>
            </div>
          </li>
        </ul>
        <p v-else class="empty-inline">尚未查询过额度</p>

        <footer class="card-foot">
          <span v-if="card.quota?.fetched_at">上次刷新 {{ toLocalMinute(card.quota.fetched_at) }}</span>
          <span v-else>—</span>
        </footer>
      </article>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { listAccounts } from '../../api/accounts';
import { listQuotas, refreshQuota } from '../../api/quotas';
import { toLocalMinute } from '../../utils/datetime';
import { getPlatformMeta, type Account, type PlatformMeta } from '../../types/account';
import {
  formatQuota,
  quotaTypeLabel,
  quotaUnitLabel,
  type AccountQuota,
  type QuotaSnapshot,
} from '../../types/quota';

interface QuotaCard {
  account: Account;
  meta: PlatformMeta;
  quota: AccountQuota | null;
}

const accounts = ref<Account[]>([]);
const quotas = ref<AccountQuota[]>([]);
const loading = ref(false);
const error = ref('');

/** 正在查询的账号 id，锁单卡按钮避免重复点击。 */
const refreshing = reactive(new Set<string>());
const refreshingAll = ref(false);
const progress = ref(0);

/** 账号与快照按 id 对齐；没有快照的账号也要出现，否则「没查过」会被误读为「没有账号」。 */
const cards = computed<QuotaCard[]>(() => {
  const byAccount = new Map(quotas.value.map((item) => [item.account_id, item]));
  return accounts.value.map((account) => ({
    account,
    meta: getPlatformMeta(account.platform),
    quota: byAccount.get(account.id) ?? null,
  }));
});

/** 拉账号与本地快照。两者互不依赖，并行取。 */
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
}

onMounted(load);

/** 单账号刷新：真实查询平台并落快照，成功后重读本地列表。 */
async function refreshOne(account: Account): Promise<void> {
  refreshing.add(account.id);
  try {
    const rows = await refreshQuota(account.id);
    await load();
    ElMessage.success(
      rows.length ? `已刷新「${account.name}」${rows.length} 个分组` : `「${account.name}」平台未返回额度`,
    );
  } catch (err) {
    ElMessage.error((err as Error).message);
  } finally {
    refreshing.delete(account.id);
  }
}

/** 全部刷新：串行执行，避免并发打平台触发频率限制。 */
async function refreshAll(): Promise<void> {
  refreshingAll.value = true;
  progress.value = 0;
  let failed = 0;
  for (const card of cards.value) {
    progress.value += 1;
    try {
      await refreshQuota(card.account.id);
    } catch (err) {
      failed += 1;
      ElMessage.error(`「${card.account.name}」：${(err as Error).message}`);
    }
  }
  await load();
  refreshingAll.value = false;
  if (!failed) {
    ElMessage.success(`已刷新 ${cards.value.length} 个账号`);
  }
}

/** 已用比例；总量为 0 或缺失时按 0 处理，避免除零与 NaN 宽度。 */
function usedPercent(group: QuotaSnapshot): number {
  if (!group.total || group.remaining === null) {
    return 0;
  }
  const used = ((group.total - group.remaining) / group.total) * 100;
  return Math.min(100, Math.max(0, Math.round(used)));
}

/** 合计单位取第一个分组；单位不一致时后端已不给合计，这里仅用于展示后缀。 */
function unitOf(quota: AccountQuota | null): string {
  const first = quota?.snapshots[0];
  return first ? quotaUnitLabel(first.unit) : '';
}
</script>

<style scoped>
.quotas {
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
.note {
  color: var(--am-text-3);
  font-size: 12px;
}
/* 主按钮靠右，避免两个按钮挤在一起 */
.toolbar .am-btn--primary {
  margin-left: auto;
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
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--am-text-3);
  font-size: 12.5px;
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
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
  gap: 12px;
}
.card {
  padding: 14px 16px 12px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.card-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
.who {
  min-width: 0;
  flex: 1;
}
.name {
  margin: 0;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--am-text);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.sub {
  margin: 0;
  color: var(--am-text-3);
  font-size: 11.5px;
}
.link {
  border: 0;
  background: none;
  padding: 0;
  color: var(--am-brand);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
.link:disabled {
  color: var(--am-text-3);
  cursor: not-allowed;
}
.total {
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.total-num {
  margin: 0;
  font-size: 24px;
  font-weight: 600;
  line-height: 1.1;
  color: var(--am-text);
  font-variant-numeric: tabular-nums;
}
.total-unit {
  font-size: 12px;
  font-weight: 500;
  color: var(--am-text-3);
}
.total-label {
  margin: 0;
  color: var(--am-text-3);
  font-size: 11.5px;
}
.groups {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 9px;
}
.group-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  font-size: 12px;
  color: var(--am-text-2);
}
.group-num {
  font-variant-numeric: tabular-nums;
  color: var(--am-text-3);
}
.bar {
  margin-top: 4px;
  height: 4px;
  border-radius: 3px;
  background: var(--am-panel-2);
  border: 1px solid var(--am-border);
  overflow: hidden;
}
.bar-fill {
  display: block;
  height: 100%;
  background: var(--am-brand);
  border-radius: 3px;
  transition: width var(--am-t);
}
.empty-inline {
  margin: 0;
  color: var(--am-text-3);
  font-size: 12px;
}
.card-foot {
  margin-top: auto;
  padding-top: 10px;
  border-top: 1px solid var(--am-border);
  color: var(--am-text-3);
  font-size: 11px;
}
</style>
