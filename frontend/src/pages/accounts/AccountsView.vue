<!--
  账号管理：列表 + 抽屉编辑 + 危险删除确认。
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
      <button class="am-btn am-btn--primary" @click="openCreate">
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M12 5v14M5 12h14" />
        </svg>
        新增账号
      </button>
    </div>

    <p class="hint">选择平台即可创建账号，登录成功后补填名称与标识；凭据加密存储，接口不回传明文。</p>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <section class="panel am-card">
      <div v-if="!accounts.length && !loading" class="empty-state">
        <p class="empty-title">还没有账号</p>
        <p class="empty-desc">
          选择平台创建账号后，会直接打开独立窗口完成平台登录；凭据加密保存在本地，
          名称与标识在登录成功后填写。
        </p>
        <button class="am-btn am-btn--primary" @click="openCreate">添加第一个账号</button>
      </div>

      <table v-else class="am-table">
        <thead>
          <tr>
            <th>账号名称</th>
            <th>平台</th>
            <th>账号标识</th>
            <th>状态</th>
            <th>凭据</th>
            <th>启用</th>
            <th>备注</th>
            <th>创建时间</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="account in accounts" :key="account.id">
            <td class="is-strong">{{ account.name }}</td>
            <td>{{ platformLabel(account.platform) }}</td>
            <td>
              <span v-if="!account.account_identifier" class="am-tag am-tag--warn">待登录确认</span>
              <span v-else class="is-mono">{{ mask(account.account_identifier) }}</span>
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
            <td>
              <div class="row-actions">
                <button class="link" @click="openLogin(account)">登录</button>
                <button class="link" @click="openEdit(account)">编辑</button>
                <button class="link link--danger" @click="askDelete(account)">删除</button>
              </div>
            </td>
          </tr>
          <tr v-if="loading && !accounts.length">
            <td colspan="9" class="empty-cell">加载中…</td>
          </tr>
        </tbody>
      </table>
    </section>

    <AccountFormDrawer v-model:visible="drawerVisible" :account="editing" @saved="onSaved" />
    <LoginDialog v-model:visible="loginVisible" :account="loginAccount" @saved="onLoginSaved" />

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
import { onMounted, reactive, ref, type ComponentPublicInstance } from 'vue';
import { ElMessage } from 'element-plus';
import AccountFormDrawer from '../../components/AccountFormDrawer.vue';
import LoginDialog from '../../components/LoginDialog.vue';
import { deleteAccount, listAccounts, updateAccount } from '../../api/accounts';
import {
  PLATFORM_LABELS,
  getStatusMeta,
  isCredentialExpired,
  CREDENTIAL_KIND_LABELS,
  type Account,
} from '../../types/account';

const accounts = ref<Account[]>([]);
const loading = ref(false);
const error = ref('');

const drawerVisible = ref(false);
const editing = ref<Account | null>(null);

const loginVisible = ref(false);
const loginAccount = ref<Account | null>(null);

const confirmVisible = ref(false);
const pendingDelete = ref<Account | null>(null);
const deleting = ref(false);
const cancelRef = ref<ComponentPublicInstance | null>(null);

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
 * 登录成功后补填账号信息。
 * 以「账号标识为空」作为判据：登录前没填的账号在此时需要用户确认身份，
 * 已填过的账号不打扰。
 */
async function onLoginSaved(): Promise<void> {
  await load();
  const current = loginAccount.value;
  if (!current) {
    return;
  }
  const fresh = accounts.value.find((item) => item.id === current.id);
  if (!fresh || fresh.account_identifier) {
    return;
  }
  // 先收起登录弹窗，避免两层浮层叠加
  loginVisible.value = false;
  editing.value = fresh;
  drawerVisible.value = true;
}

function openCreate(): void {
  editing.value = null;
  drawerVisible.value = true;
}

function openEdit(account: Account): void {
  editing.value = account;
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

function platformLabel(platform: string): string {
  return PLATFORM_LABELS[platform] ?? platform;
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
  return value.replace('T', ' ').slice(0, 16);
}
</script>

<style scoped>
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
.row-actions {
  display: flex;
  gap: 10px;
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
