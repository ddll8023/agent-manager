<!--
  操作日志：筛选 + 分页 + 全文详情。
  日志全部由后端在账号、登录、设置操作时同事务写入，前端只读不造。
-->
<template>
  <div class="logs">
    <div class="toolbar">
      <h2>操作日志</h2>
      <span class="note">{{ total }} 条</span>
      <div class="toolbar-actions">
        <button class="am-btn" :disabled="exporting" @click="exportCsv">
          {{ exporting ? '导出中' : '导出 CSV' }}
        </button>
        <button class="am-btn" :disabled="loading" @click="load">
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M21 12a9 9 0 1 1-3-6.7" />
            <path d="M21 3v6h-6" />
          </svg>
          {{ loading ? '刷新中' : '刷新' }}
        </button>
      </div>
    </div>

    <section class="filters am-card">
      <el-select v-model="draft.account_id" class="field" placeholder="全部账号" clearable>
        <el-option v-for="item in accounts" :key="item.id" :label="item.name" :value="item.id" />
      </el-select>
      <el-select v-model="draft.operation" class="field" placeholder="全部操作" clearable>
        <el-option
          v-for="item in operations"
          :key="item.key"
          :label="item.label"
          :value="item.key"
        />
      </el-select>
      <el-select v-model="draft.status" class="field field--narrow" placeholder="全部状态" clearable>
        <el-option label="成功" value="success" />
        <el-option label="失败" value="failed" />
      </el-select>
      <el-date-picker
        v-model="draft.range"
        class="field field--date"
        type="daterange"
        value-format="YYYY-MM-DD"
        start-placeholder="开始日期"
        end-placeholder="结束日期"
        unlink-panels
      />
      <el-input
        v-model="draft.keyword"
        class="field field--wide"
        placeholder="搜索说明内容"
        clearable
        @keyup.enter="apply"
      />
      <button class="am-btn am-btn--primary" @click="apply">查询</button>
      <button class="am-btn" @click="reset">重置</button>
    </section>

    <p v-if="error" class="alert" role="alert">
      加载失败：{{ error }}
      <button class="am-btn" @click="load">重试</button>
    </p>

    <section class="panel am-card">
      <div v-if="!rows.length && !loading" class="empty-state">
        <p class="empty-title">暂无操作记录</p>
        <p class="empty-desc">
          账号的新增、修改、删除与登录结果会自动记录在这里，用于回溯操作与排查失败原因。
        </p>
      </div>

      <table v-else class="am-table">
        <thead>
          <tr>
            <th>时间</th>
            <th>操作</th>
            <th>状态</th>
            <th>账号</th>
            <th>说明</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="is-mono">{{ toLocalSecond(row.created_at) }}</td>
            <td class="is-strong">{{ row.operation_label }}</td>
            <td>
              <span class="am-tag" :class="`am-tag--${getLogStatusMeta(row.status).tone}`">
                {{ getLogStatusMeta(row.status).label }}
              </span>
            </td>
            <td>{{ row.account_name || accountFallback(row) }}</td>
            <td class="message" :title="row.message || ''">{{ row.message || '—' }}</td>
            <td>
              <button class="link" @click="openDetail(row)">详情</button>
            </td>
          </tr>
          <tr v-if="loading && !rows.length">
            <td colspan="6" class="empty-cell">加载中…</td>
          </tr>
        </tbody>
      </table>
    </section>

    <div v-if="total > pageSize" class="pager">
      <el-pagination
        v-model:current-page="page"
        :page-size="pageSize"
        :total="total"
        layout="prev, pager, next"
        background
        @current-change="load"
      />
    </div>

    <el-dialog v-model="detailVisible" title="日志详情" width="520px">
      <dl v-if="detail" class="detail">
        <dt>时间</dt>
        <dd class="is-mono">{{ toLocalSecond(detail.created_at) }}</dd>
        <dt>操作</dt>
        <dd>{{ detail.operation_label }}（{{ detail.operation }}）</dd>
        <dt>状态</dt>
        <dd>{{ getLogStatusMeta(detail.status).label }}</dd>
        <dt>账号</dt>
        <dd>{{ detail.account_name || detail.account_id || '—' }}</dd>
        <dt>说明</dt>
        <dd class="detail-message">{{ detail.message || '—' }}</dd>
      </dl>
      <template #footer>
        <el-button @click="detailVisible = false">关闭</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { ElMessage } from 'element-plus';
import { exportLogs, getLog, listLogOperations, listLogs } from '../../api/logs';
import { listAccounts } from '../../api/accounts';
import { toLocalSecond } from '../../utils/datetime';
import {
  getLogStatusMeta,
  type LogOperation,
  type LogQuery,
  type OperationLog,
} from '../../types/log';
import type { Account } from '../../types/account';

const rows = ref<OperationLog[]>([]);
const accounts = ref<Account[]>([]);
const operations = ref<LogOperation[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = 20;
const loading = ref(false);
const exporting = ref(false);
const error = ref('');

/** 筛选输入与已生效条件分开：改输入不立刻查询，点「查询」才生效。 */
const draft = reactive({
  account_id: '',
  operation: '',
  status: '',
  keyword: '',
  range: null as string[] | null,
});

const detailVisible = ref(false);
const detail = ref<OperationLog | null>(null);

/** 组装查询条件，空串转 null 表示不限制。 */
function buildQuery(): LogQuery {
  const [start, end] = draft.range ?? [];
  return {
    page: page.value,
    page_size: pageSize,
    account_id: draft.account_id || null,
    operation: draft.operation || null,
    status: draft.status || null,
    keyword: draft.keyword.trim() || null,
    // 按本地日期选择，转成带时区的 ISO 串交给后端换算
    start_at: start ? new Date(`${start}T00:00:00`).toISOString() : null,
    end_at: end ? new Date(`${end}T23:59:59.999`).toISOString() : null,
  };
}

async function load(): Promise<void> {
  loading.value = true;
  error.value = '';
  try {
    const result = await listLogs(buildQuery());
    rows.value = result.items;
    total.value = result.total;
  } catch (err) {
    error.value = (err as Error).message;
  } finally {
    loading.value = false;
  }
}

/** 条件变化后回到第一页，避免停留在超出范围的页码上。 */
async function apply(): Promise<void> {
  page.value = 1;
  await load();
}

async function reset(): Promise<void> {
  draft.account_id = '';
  draft.operation = '';
  draft.status = '';
  draft.keyword = '';
  draft.range = null;
  await apply();
}

/** 按当前筛选条件导出 CSV；超过后端上限时提示已截断。 */
async function exportCsv(): Promise<void> {
  exporting.value = true;
  try {
    const result = await exportLogs(buildQuery());
    const blob = new Blob([result.content], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = result.filename;
    anchor.click();
    URL.revokeObjectURL(url);
    if (result.truncated) {
      ElMessage.warning('超过 5000 条，导出内容已截断');
    }
  } catch (err) {
    ElMessage.error((err as Error).message);
  } finally {
    exporting.value = false;
  }
}

async function openDetail(row: OperationLog): Promise<void> {
  detail.value = row;
  detailVisible.value = true;
  try {
    detail.value = await getLog(row.id);
  } catch {
    // 详情拉取失败时保留列表行数据，不打断查看
  }
}

/** 账号已删除时没有名称，用 id 前缀说明来源，避免显示空白。 */
function accountFallback(row: OperationLog): string {
  return row.account_id ? `已删除账号 ${row.account_id.slice(0, 8)}` : '—';
}

onMounted(async () => {
  const [accountList, operationList] = await Promise.all([
    listAccounts().catch(() => [] as Account[]),
    listLogOperations().catch(() => [] as LogOperation[]),
  ]);
  accounts.value = accountList;
  operations.value = operationList;
  await load();
});
</script>

<style scoped>
.logs {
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
.toolbar-actions {
  margin-left: auto;
  display: flex;
  align-items: center;
  gap: 8px;
}
.filters {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
}
.field {
  width: 168px;
}
.field--narrow {
  width: 120px;
}
.field--wide {
  width: 200px;
}
.field--date {
  width: 240px;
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
  margin: 0;
  max-width: 420px;
  color: var(--am-text-3);
  font-size: 12px;
  line-height: 1.6;
}
.message {
  max-width: 340px;
  overflow: hidden;
  text-overflow: ellipsis;
  color: var(--am-text-3);
}
.empty-cell {
  padding: 22px 14px;
  text-align: center;
  color: var(--am-text-3);
}
.pager {
  display: flex;
  justify-content: flex-end;
}
.detail {
  display: grid;
  grid-template-columns: 64px 1fr;
  gap: 8px 12px;
  margin: 0;
  font-size: 12.5px;
}
.detail dt {
  color: var(--am-text-3);
  font-size: 11.5px;
  line-height: 1.9;
}
.detail dd {
  margin: 0;
  color: var(--am-text);
  line-height: 1.9;
  word-break: break-word;
}
.detail-message {
  white-space: pre-wrap;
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
</style>
