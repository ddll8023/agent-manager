<!--
  首页总览。
  当前数据源只有账号接口，因此统计与平台卡片均由 /accounts/list 前端聚合；
  额度与签到尚无后端接口，一律显示「未接入」，不填占位数字。
-->
<template>
  <div class="dash">
    <div class="section-head">
      <h2>今日概览</h2>
      <span class="note">数据来源：账号列表接口</span>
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
          <div class="plat-badge" :class="badgeClass(platform.name)">
            {{ badgeText(platform.name) }}
          </div>
          <div class="card-title">{{ platformLabel(platform.name) }}</div>
          <span class="am-tag" :class="platform.active ? 'am-tag--ok' : 'am-tag--mute'">
            正常 {{ platform.active }} / {{ platform.total }}
          </span>
        </div>
        <div class="card-body">
          <div class="metric-row">
            <span class="k">剩余额度</span>
            <span class="pending">未接入</span>
          </div>
          <div class="metric-row">
            <span class="k">今日签到</span>
            <span class="pending">未接入</span>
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
            <td>{{ platformLabel(account.platform) }}</td>
            <td class="is-mono">{{ mask(account.account_identifier) }}</td>
            <td>
              <span class="am-tag" :class="`am-tag--${getStatusMeta(account.status).tone}`">
                {{ getStatusMeta(account.status).label }}
              </span>
            </td>
            <td class="is-num">—</td>
            <td><span class="am-tag am-tag--mute">未接入</span></td>
            <td class="is-mono">{{ formatTime(account.updated_at) }}</td>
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
import { PLATFORM_LABELS, getStatusMeta, type Account } from '../../types/account';

const accounts = ref<Account[]>([]);
const loading = ref(false);
const error = ref('');

/** 拉取账号列表；失败时保留上一份数据并展示错误文案。 */
async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    accounts.value = await listAccounts();
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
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
    latest: latest ? formatTime(latest) : '',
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
  return Array.from(grouped, ([name, list]) => ({
    name,
    total: list.length,
    active: list.filter((a) => a.status === 'ACTIVE').length,
    abnormal: list.filter((a) => a.status === 'EXPIRED' || a.status === 'ERROR').length,
  }));
});

function platformLabel(platform: string): string {
  return PLATFORM_LABELS[platform] ?? platform;
}

function badgeClass(platform: string): string {
  return platform === 'TRAE' ? 'trae' : 'wb';
}

/** 平台角标文字，未收录平台取名称前两位。 */
function badgeText(platform: string): string {
  if (platform === 'WorkBuddy') return 'WB';
  if (platform === 'TRAE') return 'TR';
  return platform.slice(0, 2).toUpperCase();
}

/** 账号标识脱敏：邮箱保留前两位与域名，其余保留首尾各两位。 */
function mask(identifier: string): string {
  const at = identifier.indexOf('@');
  if (at > 0) {
    return `${identifier.slice(0, Math.min(2, at))}***${identifier.slice(at)}`;
  }
  if (identifier.length <= 4) {
    return identifier;
  }
  return `${identifier.slice(0, 2)}***${identifier.slice(-2)}`;
}

/** 后端返回 ISO 字符串，统一裁到分钟便于表格对齐。 */
function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16);
}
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
  flex: none;
  display: grid;
  place-items: center;
  border-radius: 6px;
  color: #fff;
  font-size: 10.5px;
  font-weight: 700;
}
.plat-badge.wb {
  background: #2f6bff;
}
.plat-badge.trae {
  background: #12a08a;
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
