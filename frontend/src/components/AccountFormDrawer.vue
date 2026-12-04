<!--
  账号新增/编辑抽屉。
  新增态只让选平台：主路径是「选平台 → 登录 → 登录后补账号信息」，
  名称、标识、备注都在登录成功后填写，避免先填一堆再登录。
  选择抽屉而非居中弹窗：编辑时需要对照左侧列表，不打断上下文。
-->
<template>
  <el-drawer
    v-model="innerVisible"
    :title="isEdit ? '编辑账号' : '新增账号'"
    size="440px"
    :close-on-click-modal="false"
    destroy-on-close
    @closed="resetForm"
  >
    <p class="drawer-hint">{{ hint }}</p>

    <el-form
      ref="formRef"
      :model="form"
      :rules="rules"
      label-position="top"
      class="drawer-form"
      @submit.prevent
    >
      <el-form-item label="平台" prop="platform">
        <el-radio-group v-model="form.platform" :disabled="isEdit">
          <el-radio-button v-for="option in PLATFORM_OPTIONS" :key="option.value" :value="option.value">
            {{ option.label }}
          </el-radio-button>
        </el-radio-group>
      </el-form-item>

      <template v-if="isEdit">
        <el-form-item label="账号名称" prop="name">
          <el-input v-model="form.name" maxlength="50" placeholder="便于识别的自定义名称" />
        </el-form-item>

        <div class="readonly-row">
          <span class="readonly-label">账号标识</span>
          <span v-if="form.account_identifier" class="readonly-value">
            {{ form.account_identifier }}
            <em v-if="props.account?.phone_hint" class="readonly-phone">{{ props.account.phone_hint }}</em>
          </span>
          <span v-else class="readonly-value readonly-value--muted">未识别</span>
          <span class="readonly-note">由登录时自动识别，不手工填写</span>
        </div>
      </template>

      <p v-if="isEdit" class="credential-state">
        <template v-if="accountSummary">
          当前凭据：{{ credentialKindLabel }}，录入于
          {{ formatCapturedAt(accountSummary.captured_at) }}
          <span v-if="credentialExpired" class="is-expired">（已过期）</span>
        </template>
        <template v-else>尚未录入凭据</template>
        <br />
        凭据只能通过「登录」采集，重新登录即可覆盖旧凭据。
      </p>

      <el-form-item v-if="isEdit" label="备注（选填）" prop="notes">
        <el-input v-model="form.notes" type="textarea" :rows="2" maxlength="200" placeholder="用途、归属等说明" />
      </el-form-item>
    </el-form>

    <template #footer>
      <div class="drawer-actions">
        <el-button @click="innerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">
          {{ isEdit ? '保存' : '创建并登录' }}
        </el-button>
      </div>
    </template>
  </el-drawer>
</template>

<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue';
import { ElMessage, type FormInstance, type FormRules } from 'element-plus';
import { createAccount, updateAccount } from '../api/accounts';
import { PLATFORM_OPTIONS, CREDENTIAL_KIND_LABELS, isCredentialExpired, type Account } from '../types/account';
import { toLocalMinute } from '../utils/datetime';

const props = defineProps<{
  visible: boolean;
  /** 传入账号表示编辑，为 null 表示新增。 */
  account: Account | null;
  /** 新增时的预选平台；来自「添加该平台账号」，缺省则取列表首项。 */
  initialPlatform?: string;
}>();

const emit = defineEmits<{
  'update:visible': [value: boolean];
  /** 新建时带回新账号，供调用方引导下一步登录；编辑时为 undefined */
  saved: [created?: Account];
}>();

const formRef = ref<FormInstance>();
const saving = ref(false);
const isEdit = computed(() => props.account !== null);

const form = reactive({
  platform: PLATFORM_OPTIONS[0].value,
  name: '',
  account_identifier: '',
  notes: '',
});

/**
 * 校验时机遵循「失焦首错、修复即清」：trigger 用 blur，
 * 进入报错态后 el-form 会在输入时实时复核并清错。
 */
const rules: FormRules = {
  platform: [{ required: true, message: '请选择平台', trigger: 'change' }],
  name: [
    { required: true, message: '请填写账号名称', trigger: 'blur' },
    { max: 50, message: '不超过 50 个字符', trigger: 'blur' },
  ],
};

const hint = computed(() =>
  isEdit.value
    ? '平台与凭据不可在此修改；需要更换凭据请重新登录。'
    : '只需选择平台：创建后立刻打开登录窗口，账号标识由登录时自动识别。',
);

/** 已录入凭据的来源与时间，只在编辑态展示；不回显任何凭据内容。 */
const accountSummary = computed(() => props.account?.credential_summary ?? null);

const credentialKindLabel = computed(() =>
  accountSummary.value ? CREDENTIAL_KIND_LABELS[accountSummary.value.kind] ?? '未知来源' : '',
);

const credentialExpired = computed(() =>
  accountSummary.value ? isCredentialExpired(accountSummary.value) : false,
);

function formatCapturedAt(value: string): string {
  return toLocalMinute(value);
}

const innerVisible = computed({
  get: () => props.visible,
  set: (value: boolean) => emit('update:visible', value),
});

watch(
  () => props.visible,
  (visible) => {
    if (visible) {
      fillForm();
    }
  },
);

/** 按模式回填表单：编辑带入当前值，新增优先用入口预选的平台。 */
function fillForm(): void {
  const account = props.account;
  form.platform = account?.platform ?? defaultPlatform();
  form.name = account?.name ?? '';
  form.account_identifier = account?.account_identifier ?? '';
  form.notes = account?.notes ?? '';
  formRef.value?.clearValidate();
}

/**
 * 新增态的默认平台：只接受选项里存在的值，
 * 后端平台是自由字符串，直接回填会让单选组选中态落空。
 */
function defaultPlatform(): string {
  const preferred = props.initialPlatform;
  if (preferred && PLATFORM_OPTIONS.some((option) => option.value === preferred)) {
    return preferred;
  }
  return PLATFORM_OPTIONS[0].value;
}

/** 关闭后清空，避免下次打开闪现上一次内容。 */
function resetForm(): void {
  form.name = '';
  form.account_identifier = '';
  form.notes = '';
}

/** 提交：校验失败不关窗、不清空，仅提示首个错误字段。 */
async function submit(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false);
  if (!valid) {
    return;
  }

  const name = form.name.trim();
  const notes = form.notes.trim() || null;

  saving.value = true;
  try {
    let created: Account | undefined;
    if (props.account) {
      await updateAccount(props.account.id, { name, notes });
      ElMessage.success('账号已更新');
    } else {
      // 新增只提交平台：名称由后端生成占位值，其余等登录完成后再补
      created = await createAccount({ platform: form.platform });
      ElMessage.success('账号已创建');
    }
    innerVisible.value = false;
    emit('saved', created);
  } catch (error) {
    ElMessage.error(`保存失败：${(error as Error).message}`);
  } finally {
    saving.value = false;
  }
}
</script>

<style scoped>
.readonly-row {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: var(--am-form-gap);
}
.readonly-label {
  color: var(--am-text-2);
  font-size: 12.5px;
}
.readonly-value {
  color: var(--am-text);
  font-size: 12.5px;
  font-family: var(--am-font-mono);
  word-break: break-all;
}
.readonly-value--muted {
  color: var(--am-text-3);
  font-family: inherit;
}
.readonly-phone {
  margin-left: 6px;
  color: var(--am-text-3);
  font-size: 11px;
  font-style: normal;
}
.readonly-note {
  color: var(--am-text-3);
  font-size: 11px;
}
.drawer-hint {
  margin: 0 0 16px;
  padding: 8px 11px;
  border: 1px dashed var(--am-border-strong);
  border-radius: var(--am-radius-sm);
  color: var(--am-text-3);
  font-size: 11.5px;
  line-height: 1.5;
}
.drawer-form :deep(.el-form-item) {
  margin-bottom: var(--am-form-gap);
}
.credential-state {
  margin: -4px 0 0;
  color: var(--am-text-3);
  font-size: 11.5px;
  line-height: 1.5;
}
.credential-state .is-expired {
  color: var(--am-err);
}
.drawer-form :deep(.el-form-item__label) {
  padding-bottom: 4px;
  color: var(--am-text-2);
  font-size: 12px;
}
.drawer-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
</style>
