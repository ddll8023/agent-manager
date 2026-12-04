<!--
  系统设置：只展示真正有消费者的配置项与本地运行信息。
  未接入的能力（调度、备份）以说明形式列出，不给开关——改了不生效的开关比缺失更糟。
-->
<template>
  <div class="settings">
    <div class="toolbar">
      <h2>系统设置</h2>
      <span class="note">配置保存在本地数据库</span>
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

    <section class="panel am-card">
      <header class="panel-head">
        <h3>配置项</h3>
        <span class="note">{{ items.length }} 项</span>
      </header>

      <div v-for="item in items" :key="item.key" class="row">
        <div class="row-meta">
          <p class="row-label">{{ item.label }}</p>
          <p class="row-desc">{{ item.description }}</p>
        </div>
        <div class="row-control">
          <el-input-number
            v-if="item.kind === 'int'"
            :model-value="Number(form[item.key])"
            :min="item.minimum ?? 0"
            :max="item.maximum ?? undefined"
            :step="1"
            controls-position="right"
            @update:model-value="(value: number | undefined) => setNumber(item.key, value, item.minimum)"
          />
          <el-input v-else v-model="form[item.key]" class="text-input" />
          <span class="row-default">默认 {{ item.default }}</span>
        </div>
      </div>

      <footer class="panel-foot">
        <span class="foot-note">{{ dirty ? '有未保存的修改' : '当前值与已保存一致' }}</span>
        <button class="am-btn am-btn--primary" :disabled="!dirty || saving" @click="save">
          {{ saving ? '保存中' : '保存' }}
        </button>
      </footer>
    </section>

    <section class="panel am-card">
      <header class="panel-head">
        <h3>本地运行信息</h3>
        <span class="note">升级替换程序目录不影响数据</span>
      </header>

      <dl v-if="runtime" class="info">
        <dt>数据库文件</dt>
        <dd class="is-mono">{{ runtime.database_path }}</dd>
        <dt>数据库体积</dt>
        <dd>{{ formatBytes(runtime.database_size) }}</dd>
        <dt>加密密钥</dt>
        <dd>
          {{ runtime.secret_key_source === 'env' ? '环境变量 SECRET_KEY' : '密钥文件' }}
          <span v-if="runtime.secret_key_source === 'file'" class="muted">
            （{{ runtime.secret_key_exists ? '已生成' : '尚未生成，首次加密时创建' }}）
          </span>
        </dd>
        <dt>密钥位置</dt>
        <dd class="is-mono">{{ runtime.secret_key_file }}</dd>
        <dt>日志条数</dt>
        <dd>{{ runtime.log_count }} 条</dd>
      </dl>

      <p class="hint">
        备份时必须同时保留数据库与密钥文件：只拷数据库会得到无法解密的凭据密文。
      </p>
    </section>

    <section class="panel am-card">
      <header class="panel-head">
        <h3>未接入的能力</h3>
        <span class="am-tag am-tag--mute">Phase 5–6</span>
      </header>
      <ul class="pending">
        <li>自动签到与定时刷新：调度器未引入，暂不提供开关。</li>
        <li>数据备份与恢复：暂无导出入口，需手工复制数据目录。</li>
        <li>本地服务端口：固定 8307，由桌面外壳与后端共同约定。</li>
      </ul>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { getSettings, saveSettings } from '../../api/settings';
import {
  formatBytes,
  type RuntimeInfo,
  type SettingItem,
} from '../../types/settings';

const items = ref<SettingItem[]>([]);
const runtime = ref<RuntimeInfo | null>(null);
const loading = ref(false);
const saving = ref(false);
const error = ref('');

/** 编辑中的值，统一按字符串存，提交时与后端约定一致。 */
const form = reactive<Record<string, string>>({});
/** 已保存的值，用于判断是否有未保存修改。 */
const saved = reactive<Record<string, string>>({});

const dirty = computed(() =>
  items.value.some((item) => (form[item.key] ?? '') !== (saved[item.key] ?? '')),
);

/** 用接口返回值重置表单与基线。 */
function applyItems(list: SettingItem[]): void {
  items.value = list;
  for (const item of list) {
    form[item.key] = item.value;
    saved[item.key] = item.value;
  }
}

async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    const overview = await getSettings();
    applyItems(overview.settings);
    runtime.value = overview.runtime;
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
}

/** 只提交变化的项，避免无改动也写一条设置日志。 */
async function save(): Promise<void> {
  const changed: Record<string, string> = {};
  for (const item of items.value) {
    const value = String(form[item.key] ?? '');
    if (value !== saved[item.key]) {
      changed[item.key] = value;
    }
  }
  if (!Object.keys(changed).length) {
    return;
  }

  saving.value = true;
  try {
    const list = await saveSettings(changed);
    applyItems(list);
    ElMessage.success('设置已保存');
  } catch (err) {
    ElMessage.error(`保存失败：${(err as Error).message}`);
  } finally {
    saving.value = false;
  }
}

/** 数字控件清空时回落最小值，避免把空串提交给后端。 */
function setNumber(key: string, value: number | undefined, minimum: number | null): void {
  form[key] = String(value ?? minimum ?? 0);
}

onMounted(load);
</script>

<style scoped>
.settings {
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
.toolbar .am-btn {
  margin-left: auto;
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
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.panel-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.panel-head h3 {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
}
.row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding-top: 12px;
  border-top: 1px solid var(--am-border);
}
.row-meta {
  min-width: 0;
}
.row-label {
  margin: 0;
  font-size: 12.5px;
  font-weight: 500;
  color: var(--am-text);
}
.row-desc {
  margin: 2px 0 0;
  font-size: 11.5px;
  color: var(--am-text-3);
  line-height: 1.6;
}
.row-control {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: none;
}
.row-default {
  font-size: 11px;
  color: var(--am-text-3);
}
.text-input {
  width: 220px;
}
.panel-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px solid var(--am-border);
}
.foot-note {
  font-size: 11.5px;
  color: var(--am-text-3);
}
.info {
  display: grid;
  grid-template-columns: 88px 1fr;
  gap: 8px 12px;
  margin: 0;
  font-size: 12.5px;
}
.info dt {
  color: var(--am-text-3);
  font-size: 11.5px;
  line-height: 1.9;
}
.info dd {
  margin: 0;
  color: var(--am-text);
  line-height: 1.9;
  word-break: break-all;
}
.muted {
  color: var(--am-text-3);
}
.hint {
  margin: 0;
  padding-top: 10px;
  border-top: 1px solid var(--am-border);
  font-size: 11.5px;
  color: var(--am-text-3);
  line-height: 1.7;
}
.pending {
  margin: 0;
  padding-left: 18px;
  color: var(--am-text-2);
  font-size: 12.5px;
  line-height: 1.9;
}
.is-mono {
  font-family: var(--am-font-mono);
  font-size: 11.5px;
  color: var(--am-text-2);
}
</style>
