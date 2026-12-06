<!--
  账号登录弹窗。
  凭据只能由登录窗口采集：桌面态调主进程打开独立分区窗口登录平台，
  Cookie 由主进程读取后回传后端；浏览器态没有该能力，提示改用桌面应用。
-->
<template>
  <el-dialog
    v-model="innerVisible"
    title="登录账号"
    width="420px"
    :close-on-click-modal="false"
  >
    <p class="login-hint">{{ hint }}</p>

    <div v-if="failed" class="login-result login-result--err">
      <p class="login-title">{{ failureLabel }}</p>
      <p class="login-desc">{{ session?.message || '请稍后重试' }}</p>
      <button v-if="desktopReady" class="am-btn" @click="begin">重试</button>
    </div>

    <div v-else-if="succeeded" class="login-result">
      <p class="login-title">凭据已保存</p>
      <p class="login-desc">
        账号标识由授权信息自动带回，未识别时显示为「未识别」；凭据尚未做有效性校验。
      </p>
    </div>

    <div v-else-if="unsupported" class="login-result login-result--err">
      <p class="login-title">该平台未声明登录方式</p>
      <p class="login-desc">
        平台声明里没有可用的登录方式，请检查 `adapters/base.py` 的 login_modes。
      </p>
    </div>

    <div v-else class="external-area">
      <p class="login-desc">{{ beginHint }}</p>
      <button
        v-if="desktopReady"
        class="am-btn am-btn--primary"
        :disabled="starting || waiting"
        @click="begin"
      >
        {{ waiting ? '等待授权完成…' : starting ? '正在打开…' : beginLabel }}
      </button>
      <p v-else class="login-desc login-desc--warn">
        当前在浏览器中打开，登录窗口只在桌面应用中可用。
      </p>
    </div>

    <template #footer>
      <div class="login-actions">
        <el-button @click="innerVisible = false">{{ succeeded ? '完成' : '取消' }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { ElMessage } from 'element-plus';
import { getPlatforms } from '../api/accounts';
import { cancelLogin, pollLogin, startLogin } from '../api/logins';
import type { Account, PlatformInfo } from '../types/account';
import { LOGIN_FAILURE_LABELS, LOGIN_TERMINAL_STATUSES, type LoginSession } from '../types/login';

const props = defineProps<{
  visible: boolean;
  /** 当前要登录的账号，由列表页传入。 */
  account: Account | null;
}>();

const emit = defineEmits<{
  'update:visible': [value: boolean];
  saved: [];
}>();

const session = ref<LoginSession | null>(null);
const starting = ref(false);
/** 当前平台的声明，用于确认是否提供登录窗口。 */
const platformSpec = ref<PlatformInfo | null>(null);

let timer: number | undefined;
/** 同一次轮询未返回前不再发起下一次，避免慢响应互相覆盖状态。 */
let tickInFlight = false;
/** 连续失败次数；单次抖动不应让弹窗永久停在等待态。 */
let pollFailures = 0;
const MAX_POLL_FAILURES = 3;

const desktopReady = typeof window !== 'undefined' && Boolean(window.desktop);

const innerVisible = computed({
  get: () => props.visible,
  set: (value: boolean) => emit('update:visible', value),
});

/** 平台声明的登录方式；oauth 走插件授权，external 走窗口抓 Cookie。 */
const supportsOAuth = computed(() => Boolean(platformSpec.value?.login_modes.includes('oauth')));

/** 声明已加载但没有任何可用方式：直接说明，不渲染必然失败的按钮。 */
const unsupported = computed(
  () => platformSpec.value !== null && !platformSpec.value.login_modes.length,
);

const beginLabel = computed(() => (supportsOAuth.value ? '在浏览器中授权' : '打开登录窗口'));

const beginHint = computed(() =>
  supportsOAuth.value
    ? '点击下方按钮会在浏览器打开授权页，完成手机号登录后自动保存；完成后本页会自动更新，浏览器页可直接关闭。'
    : '点击下方按钮打开登录窗口，在其中完成登录；成功后窗口自动关闭并保存凭据。',
);
const waiting = computed(
  () => session.value?.status === 'awaiting_user' || session.value?.status === 'pending',
);
const succeeded = computed(() => session.value?.status === 'success');
const failed = computed(
  () => session.value?.status === 'failed' || session.value?.status === 'expired',
);
const failureLabel = computed(() => {
  const reason = session.value?.failure_reason;
  return reason ? LOGIN_FAILURE_LABELS[reason] : '登录未完成';
});
const hint = computed(() =>
  props.account ? `${props.account.platform} · ${props.account.name}` : '',
);

watch(
  () => props.visible,
  async (visible) => {
    if (visible) {
      await open();
    } else {
      await close();
    }
  },
);

async function open(): Promise<void> {
  session.value = null;
  await loadSpec();
}

/** 关闭时取消会话并让主进程关掉登录窗口。 */
async function close(): Promise<void> {
  stopPolling();
  const current = session.value;
  if (!current) {
    return;
  }
  if (!LOGIN_TERMINAL_STATUSES.includes(current.status)) {
    try {
      await cancelLogin(current.id);
    } catch {
      // 取消失败不影响关闭
    }
  }
  if (props.account) {
    await window.desktop?.closeLogin(props.account.id);
  }
}

async function loadSpec(): Promise<void> {
  platformSpec.value = null;
  if (!props.account) {
    return;
  }
  try {
    const platforms = await getPlatforms();
    platformSpec.value = platforms.find((item) => item.key === props.account?.platform) ?? null;
  } catch {
    // 声明拉取失败时按不支持处理，避免渲染出必然失败的按钮
    platformSpec.value = null;
  }
}

async function begin(): Promise<void> {
  if (!props.account || !platformSpec.value) {
    ElMessage.warning('缺少平台登录信息');
    return;
  }
  if (!window.desktop) {
    ElMessage.warning('登录窗口只在桌面应用中可用');
    return;
  }

  starting.value = true;
  try {
    const mode = supportsOAuth.value ? 'oauth' : 'external';
    const created = await startLogin({
      platform: props.account.platform,
      account_id: props.account.id,
      mode,
    });
    session.value = created;

    // 授权模式：交给系统浏览器，内嵌窗口的 UA 会被平台判为非受信客户端
    if (supportsOAuth.value) {
      if (!created.auth_url) {
        throw new Error('未取得授权地址');
      }
      // 系统通知用于提示仍停留在浏览器的用户；被拒绝也不影响登录
      if (typeof Notification !== 'undefined' && Notification.permission === 'default') {
        void Notification.requestPermission();
      }
      const opened = await window.desktop.openExternal(created.auth_url);
      if (!opened.ok) {
        throw new Error(opened.message ?? '无法打开浏览器');
      }
      ElMessage.info('已在浏览器打开授权页，完成后会自动保存');
      startPolling();
      return;
    }

    // 窗口登录模式：外壳开独立分区窗口并轮询该分区 Cookie
    const loginUrl = platformSpec.value.login_url;
    if (!loginUrl) {
      throw new Error('未取得登录页地址');
    }

    const result = await window.desktop.openLogin({
      accountId: props.account.id,
      sessionId: created.id,
      platform: props.account.platform,
      loginUrl,
      mode,
    });
    if (!result.ok) {
      ElMessage.error(result.message ?? '登录窗口打开失败');
      return;
    }
    startPolling();
  } catch (error) {
    // 外壳开窗失败时把刚建的会话收掉，否则弹窗会停在「等待登录完成」
    const current = session.value;
    session.value = null;
    if (current) {
      cancelLogin(current.id).catch(() => undefined);
    }
    ElMessage.error(`发起登录失败：${(error as Error).message}`);
  } finally {
    starting.value = false;
  }
}

function startPolling(): void {
  stopPolling();
  pollFailures = 0;
  timer = window.setInterval(tick, 2000);
}

async function tick(): Promise<void> {
  const id = session.value?.id;
  if (!id || !props.visible) {
    return;
  }
  if (session.value && LOGIN_TERMINAL_STATUSES.includes(session.value.status)) {
    stopPolling();
    return;
  }
  if (tickInFlight) {
    return;
  }
  tickInFlight = true;
  try {
    const next = await pollLogin(id);
    pollFailures = 0;
    // 请求期间弹窗已关闭、切换了会话（重试）或已进入终态时，旧响应不再写回
    if (!props.visible || session.value?.id !== id) {
      return;
    }
    if (session.value && LOGIN_TERMINAL_STATUSES.includes(session.value.status)) {
      return;
    }
    session.value = next;
    if (LOGIN_TERMINAL_STATUSES.includes(next.status)) {
      stopPolling();
      if (next.status === 'success') {
        ElMessage.success('登录成功，凭据已保存');
        notifyLoginSuccess();
        if (props.account) {
          await window.desktop?.closeLogin(props.account.id);
        }
        emit('saved');
      }
    }
  } catch {
    // 后端 OAuth 单次推进可能超过前端超时；连续失败才停，单次抖动继续等
    pollFailures += 1;
    if (pollFailures >= MAX_POLL_FAILURES) {
      stopPolling();
    }
  } finally {
    tickInFlight = false;
  }
}

/** 授权在系统浏览器里完成，切走后看不到应用内提示；补一条系统通知。 */
function notifyLoginSuccess(): void {
  try {
    if (typeof Notification === 'undefined' || Notification.permission !== 'granted') {
      return;
    }
    new Notification('登录成功', { body: '授权已完成，可关闭浏览器页面' });
  } catch {
    // 通知不可用时静默，登录结果不受影响
  }
}

function stopPolling(): void {
  if (timer !== undefined) {
    window.clearInterval(timer);
    timer = undefined;
  }
}
</script>

<style scoped>
.login-hint {
  margin: 0 0 12px;
  color: var(--am-text-3);
  font-size: 11.5px;
}
.login-desc {
  margin: 8px 0 0;
  color: var(--am-text-3);
  font-size: 11.5px;
  line-height: 1.6;
}
.login-desc--warn {
  color: var(--am-err);
}
.login-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.login-result {
  padding: 14px 16px;
  border: 1px solid var(--am-border);
  border-radius: var(--am-radius-sm);
  background: var(--am-panel-2);
}
.login-result--err {
  border-color: var(--am-err-soft);
  background: var(--am-err-soft);
  color: var(--am-err);
}
.external-area {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 10px;
}
.login-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
