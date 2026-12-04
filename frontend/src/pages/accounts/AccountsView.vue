<!--
  账号管理：按平台分组的列表 + 抽屉编辑 + 危险删除确认。
  平台区分靠结构而非新增一列文本：顶部平台分段筛选决定看哪个平台，
  分组头承担平台角标、名称与该平台账号计数，表格内因此省掉重复的「平台」列。
  启用开关就地生效（乐观更新，失败回滚）；删除不可逆，走初始焦点在安全侧的确认框。
-->
<template>
  <div class="accounts">
    <div class="toolbar">
      <h2>账号列表</h2>
      <span class="note">{{ accounts.length }} 条</span>
      <button class="am-btn" :disabled="loading" @click="load">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M21 12a9 9 0 1 1-3-6.7" />
          <path d="M21 3v6h-6" />
        </svg>
        {{ loading ? '刷新中' : '刷新' }}
      </button>
      <button class="am-btn am-btn--primary" @click="openCreate()">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
        新增账号
      </button>
    </div>

    <p class="hint">选择平台即可创建账号，账号标识由登录时自动识别；凭据加密存储，接口不回传明文。</p>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <!-- 平台分段：只改变分组可见性，不动数据与行内操作位置；单平台时不渲染，避免无意义控件 -->
    <div v-if="platformGroups.length > 1" class="segmented" role="group" aria-label="按平台筛选">
      <button
        class="seg"
        :aria-pressed="platformFilter === ALL_PLATFORMS"
        @click="platformFilter = ALL_PLATFORMS"
      >
        全部 <span class="seg-count">{{ accounts.length }}</span>
      </button>
      <button
        v-for="group in platformGroups"
        :key="group.platform"
        class="seg"
        :aria-pressed="platformFilter === group.platform"
        @click="platformFilter = group.platform"
      >
        <i class="seg-dot" :class="`seg-dot--${group.meta.tone}`" aria-hidden="true"></i>
        {{ group.meta.label }}
        <span class="seg-count">{{ group.accounts.length }}</span>
      </button>
    </div>

    <section v-if="!accounts.length && !loading" class="panel am-card empty-state">
      <p class="empty-title">还没有账号</p>
      <p class="empty-desc">
        选择平台创建账号后，会直接打开独立窗口完成平台登录；凭据加密保存在本地，
        名称与标识在登录成功后填写。
      </p>
      <button class="am-btn am-btn--primary" @click="openCreate()">添加第一个账号</button>
    </section>

    <p v-else-if="loading && !accounts.length" class="panel am-card empty-cell">加载中…</p>

    <div v-else class="platform-groups">
      <section v-for="group in visibleGroups" :key="group.platform" class="plat-group">
        <div class="group-head">
          <span class="plat-badge" :class="`plat-badge--${group.meta.tone}`">
            {{ group.meta.badge }}
          </span>
          <span class="group-name">{{ group.meta.label }}</span>
          <span class="group-meta">{{ group.accounts.length }} 个账号 · 正常 {{ group.active }}</span>
          <button class="group-add" @click="openCreate(group.platform)">
            + 添加该平台账号
          </button>
        </div>

        <div class="panel am-card">
          <table class="am-table">
            <thead>
              <tr>
                <th>账号名称</th>
                <th>账号标识</th>
                <th>状态</th>
                <th>凭据</th>
                <th>启用</th>
                <th>备注</th>
                <th>创建时间</th>
                <th class="col-op">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="account in group.accounts" :key="account.id">
                <td class="is-strong">{{ account.name }}</td>
                <td>
                  <span v-if="!account.account_identifier" class="am-tag am-tag--mute">未识别</span>
                  <template v-else>
                    <span class="is-mono">{{ mask(account.account_identifier) }}</span>
                    <span v-if="account.phone_hint" class="identifier-hint">{{ account.phone_hint }}</span>
                  </template>
                </td>
                <td>
                  <span class="am-tag" :class="`am-tag--${getStatusMeta(account.status).tone}`">
                    {{ getStatusMeta(account.status).label }}
                  </span>
                </td>
                <td>
                  <span class="am-tag" :class="`am-tag--${credentialTone(account)}`">
                    {{ credentialLabel(account) }}
                  </span>
                </td>
                <td>
                  <el-switch
                    :model-value="account.enabled"
                    :loading="toggling.has(account.id)"
                    @change="onToggle(account, $event)"
                  />
                </td>
                <td class="notes">{{ account.notes || '—' }}</td>
                <td class="is-mono">{{ formatTime(account.created_at) }}</td>
                <td class="col-op">
                  <div class="row-actions">
                    <button class="link" @click="openLogin(account)">登录</button>
                    <button class="link" @click="openEdit(account)">编辑</button>
                    <button class="link link--danger" @click="askDelete(account)">删除</button>
                  </div>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>

    <AccountFormDrawer
      v-model:visible="drawerVisible"
      :account="editing"
      :initial-platform="createPlatform"
      @saved="onSaved"
    />
    <LoginDialog v-model:visible="loginVisible" :account="loginAccount" @saved="load" />

    <el-dialog
      v-model="confirmVisible"
      title="删除账号"
      width="420px"
      :close-on-click-modal="false"
      @opened="focusCancel"
    >
      <p class="confirm-text">
        永久删除账号「{{ pendingDelete?.name }}」？该账号的加密凭据会一并删除，无法恢复。
      </p>
      <template #footer>
        <div class="confirm-actions">
          <el-button ref="cancelRef" @click="confirmVisible = false">取消</el-button>
          <el-button type="danger" :loading="deleting" @click="confirmDelete">永久删除</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch, type ComponentPublicInstance } from 'vue';
import { ElMessage } from 'element-plus';
import AccountFormDrawer from '../../components/AccountFormDrawer.vue';
import LoginDialog from '../../components/LoginDialog.vue';
import { deleteAccount, listAccounts, updateAccount } from '../../api/accounts';
import { toLocalMinute } from '../../utils/datetime';
import {
  getPlatformMeta,
  getStatusMeta,
  isCredentialExpired,
  CREDENTIAL_KIND_LABELS,
  type Account,
  type PlatformMeta,
} from '../../types/account';

/** 分段筛选的「全部」哨兵值，真实平台名不会与之相同。 */
const ALL_PLATFORMS = '__all__';

/** 按平台归并后的一组账号，供分组头与分组表格共同使用。 */
interface PlatformGroup {
  platform: string;
  meta: PlatformMeta;
  accounts: Account[];
  /** 该平台下状态为正常的账号数 */
  active: number;
}

const accounts = ref<Account[]>([]);
const loading = ref(false);
const error = ref('');

const drawerVisible = ref(false);
const editing = ref<Account | null>(null);
/** 新建时预选的平台；由分组头的「添加该平台账号」带入，普通新增为 undefined */
const createPlatform = ref<string | undefined>(undefined);

const loginVisible = ref(false);
const loginAccount = ref<Account | null>(null);

const confirmVisible = ref(false);
const pendingDelete = ref<Account | null>(null);
const deleting = ref(false);
const cancelRef = ref<ComponentPublicInstance | null>(null);

/** 当前平台筛选值，取 ALL_PLATFORMS 或真实平台名。 */
const platformFilter = ref<string>(ALL_PLATFORMS);

/** 正在切换启用的账号 id，用于锁单行开关避免重复点击。 */
const toggling = reactive(new Set<string>());

/** 拉取账号列表。 */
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

/** 按平台归并，分组顺序跟随账号首现顺序，与首页平台概览保持一致。 */
const platformGroups = computed<PlatformGroup[]>(() => {
  const grouped = new Map<string, Account[]>();
  for (const account of accounts.value) {
    const list = grouped.get(account.platform) ?? [];
    list.push(account);
    grouped.set(account.platform, list);
  }
  return Array.from(grouped, ([platform, list]) => ({
    platform,
    meta: getPlatformMeta(platform),
    accounts: list,
    active: list.filter((item) => item.status === 'ACTIVE').length,
  }));
});

/** 应用筛选后的分组；「全部」直接复用完整分组。 */
const visibleGroups = computed<PlatformGroup[]>(() =>
  platformFilter.value === ALL_PLATFORMS
    ? platformGroups.value
    : platformGroups.value.filter((group) => group.platform === platformFilter.value),
);

/** 筛选所指向的平台被删空后回落到「全部」，避免页面空白且无解释。 */
watch(platformGroups, (groups) => {
  if (
    platformFilter.value !== ALL_PLATFORMS &&
    !groups.some((group) => group.platform === platformFilter.value)
  ) {
    platformFilter.value = ALL_PLATFORMS;
  }
});

/** 新建成功后直接打开登录弹窗：凭据采集是通往额度与签到的必经动作。 */
async function onSaved(created?: Account): Promise<void> {
  await load();
  if (!created) {
    return;
  }
  ElMessage.info('账号已创建，接着完成登录');
  loginAccount.value = accounts.value.find((item) => item.id === created.id) ?? created;
  loginVisible.value = true;
}

/**
 * 打开新建抽屉。带 platform 时为「添加该平台账号」，
 * 让抽屉预选该平台，省掉一次重复选择。
 */
function openCreate(platform?: string): void {
  editing.value = null;
  createPlatform.value = platform;
  drawerVisible.value = true;
}

function openEdit(account: Account): void {
  editing.value = account;
  createPlatform.value = undefined;
  drawerVisible.value = true;
}

function openLogin(account: Account): void {
  loginAccount.value = account;
  loginVisible.value = true;
}

function askDelete(account: Account): void {
  pendingDelete.value = account;
  confirmVisible.value = true;
}

/** 危险确认打开后把焦点放到「取消」，避免回车误删。 */
function focusCancel(): void {
  const element = cancelRef.value?.$el as HTMLElement | undefined;
  element?.focus();
}

/** 启用/停用就地生效：先改本地，失败回滚并提示原因。 */
async function onToggle(account: Account, value: string | number | boolean): Promise<void> {
  const next = Boolean(value);
  const previous = account.enabled;
  account.enabled = next;
  toggling.add(account.id);
  try {
    await updateAccount(account.id, { enabled: next });
  } catch (err) {
    account.enabled = previous;
    ElMessage.error(`切换失败：${(err as Error).message}`);
  } finally {
    toggling.delete(account.id);
  }
}

async function confirmDelete(): Promise<void> {
  const target = pendingDelete.value;
  if (!target) {
    return;
  }
  deleting.value = true;
  try {
    await deleteAccount(target.id);
    ElMessage.success(`已删除账号「${target.name}」`);
    confirmVisible.value = false;
    await load();
  } catch (err) {
    ElMessage.error(`删除失败：${(err as Error).message}`);
  } finally {
    deleting.value = false;
  }
}

/** 凭据来源文案；未录入与已过期都显式写出，避免把缺失状态读成可用。 */
function credentialLabel(account: Account): string {
  const summary = account.credential_summary;
  if (!summary) {
    return '未录入';
  }
  const label = CREDENTIAL_KIND_LABELS[summary.kind];
  return isCredentialExpired(summary) ? `${label} · 已过期` : label;
}

/** 有凭据且未过期用成功色，过期用错误色，未录入用弱化色。 */
function credentialTone(account: Account): string {
  const summary = account.credential_summary;
  if (!summary) {
    return 'mute';
  }
  if (isCredentialExpired(summary)) {
    return 'err';
  }
  return summary.has_secret ? 'ok' : 'mute';
}

/** 账号标识脱敏，与首页保持一致规则。 */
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

function formatTime(value: string): string {
  return toLocalMinute(value);
}
</script>

<style scoped>
.identifier-hint {
  margin-left: 6px;
  color: var(--am-text-3);
  font-size: 11px;
}
.accounts {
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
  font-size: 13.5px;
  font-weight: 600;
}
.note {
  font-size: 11.5px;
  color: var(--am-text-3);
}
.toolbar .am-btn:first-of-type {
  margin-left: auto;
}
.hint {
  margin: 0;
  color: var(--am-text-3);
  font-size: 11.5px;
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

/* ---- 平台分段筛选：2px 内边距 + 8px 外框，选中项抬升为白底 ---- */
.segmented {
  display: inline-flex;
  align-self: flex-start;
  gap: 2px;
  padding: 2px;
  border-radius: 8px;
  background: #eceef2;
}
.seg {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 26px;
  padding: 0 11px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--am-text-2);
  font: inherit;
  font-size: 12px;
  cursor: pointer;
  transition: background var(--am-t), color var(--am-t), box-shadow var(--am-t);
}
.seg:hover {
  color: var(--am-text);
}
.seg[aria-pressed='true'] {
  background: var(--am-panel);
  color: var(--am-text);
  font-weight: 500;
  box-shadow: 0 1px 2px rgba(16, 24, 40, 0.1);
}
.seg-count {
  font-size: 11px;
  color: var(--am-text-3);
  font-variant-numeric: tabular-nums;
}
.seg[aria-pressed='true'] .seg-count {
  color: var(--am-text-2);
}
.seg-dot {
  width: 6px;
  height: 6px;
  flex: none;
  border-radius: 50%;
  background: var(--am-plat-neutral);
}
.seg-dot--wb {
  background: var(--am-plat-wb);
}
.seg-dot--trae {
  background: var(--am-plat-trae);
}

/* ---- 平台分组：组间 20px、组头与表格 7px，用留白而非嵌套边框表达层级 ---- */
.platform-groups {
  display: flex;
  flex-direction: column;
  gap: 20px;
}
.group-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 2px 7px;
}
.group-name {
  font-size: 12.5px;
  font-weight: 600;
  letter-spacing: 0.1px;
}
.group-meta {
  font-size: 11.5px;
  color: var(--am-text-3);
  font-variant-numeric: tabular-nums;
}
/* 常驻弱化而非 hover 才出现：键盘可聚焦元素不能默认不可见 */
.group-add {
  margin-left: auto;
  padding: 0;
  border: 0;
  background: none;
  color: var(--am-text-3);
  font: inherit;
  font-size: 11.5px;
  cursor: pointer;
  transition: color var(--am-t);
}
.group-add:hover,
.group-add:focus-visible {
  color: var(--am-brand);
}

.panel {
  overflow: hidden;
}
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 44px 20px;
  text-align: center;
}
.empty-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--am-text);
}
.empty-desc {
  margin: 0 0 6px;
  max-width: 360px;
  color: var(--am-text-3);
  font-size: 12px;
  line-height: 1.6;
}
.notes {
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--am-text-3);
}
.col-op {
  text-align: right;
}
.row-actions {
  display: flex;
  gap: 10px;
  justify-content: flex-end;
}
.link {
  padding: 0;
  border: 0;
  background: none;
  color: var(--am-brand);
  font: inherit;
  font-size: 12.5px;
  cursor: pointer;
  transition: opacity var(--am-t);
}
.link:hover {
  opacity: 0.75;
}
.link--danger {
  color: var(--am-err);
}
.empty-cell {
  padding: 22px 14px;
  text-align: center;
  color: var(--am-text-3);
}
.confirm-text {
  margin: 0;
  color: var(--am-text-2);
  font-size: 12.5px;
  line-height: 1.7;
}
.confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
