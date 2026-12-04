<!--
  账号新增/编辑抽屉。
  选择抽屉而非居中弹窗：编辑时需要对照左侧列表，不打断上下文；
  平台只有两个选项，用单选组平铺，不做下拉。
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

      <el-form-item label="账号名称" prop="name">
        <el-input v-model="form.name" maxlength="50" placeholder="便于识别的自定义名称" />
      </el-form-item>

      <el-form-item label="账号标识" prop="account_identifier">
        <el-input v-model="form.account_identifier" maxlength="100" placeholder="邮箱或平台账号 ID" />
      </el-form-item>

      <el-form-item :label="isEdit ? '登录凭据' : '登录凭据（选填）'" prop="credential">
        <el-input
          v-model="form.credential"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="isEdit ? '留空则不修改现有凭据' : '可留空，创建后直接登录采集'"
        />
      </el-form-item>

      <p v-if="isEdit" class="credential-state">
        <template v-if="accountSummary">
          当前凭据：{{ credentialKindLabel }}，录入于
          {{ formatCapturedAt(accountSummary.captured_at) }}
          <span v-if="credentialExpired" class="is-expired">（已过期）</span>
        </template>
        <template v-else>尚未录入凭据</template>
      </p>

      <el-form-item label="备注（选填）" prop="notes">
        <el-input v-model="form.notes" type="textarea" :rows="2" maxlength="200" placeholder="用途、归属等说明" />
      </el-form-item>
    </el-form>

    <template #footer>
      <div class="drawer-actions">
        <el-button @click="innerVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">
          {{ isEdit ? '保存' : '创建' }}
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

const props = defineProps<{
  visible: boolean;
  /** 传入账号表示编辑，为 null 表示新增。 */
  account: Account | null;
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
  credential: '',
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
  account_identifier: [
    { required: true, message: '请填写账号标识', trigger: 'blur' },
    { max: 100, message: '不超过 100 个字符', trigger: 'blur' },
  ],
};

const hint = computed(() =>
  isEdit.value
    ? '平台不可修改；凭据不回显，留空表示保持不变。'
    : '账号创建后可直接打开登录窗口完成平台登录；下方凭据为手工兜底，可留空。',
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
  return value.replace('T', ' ').slice(0, 16);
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

/** 按模式回填表单：编辑带入当前值，新增回到默认。 */
function fillForm(): void {
  const account = props.account;
  form.platform = account?.platform ?? PLATFORM_OPTIONS[0].value;
  form.name = account?.name ?? '';
  form.account_identifier = account?.account_identifier ?? '';
  form.notes = account?.notes ?? '';
  form.credential = '';
  formRef.value?.clearValidate();
}

/** 关闭后清空，避免下次打开闪现上一次内容。 */
function resetForm(): void {
  form.name = '';
  form.account_identifier = '';
  form.notes = '';
  form.credential = '';
}

/** 提交：校验失败不关窗、不清空，仅提示首个错误字段。 */
async function submit(): Promise<void> {
  const valid = await formRef.value?.validate().catch(() => false);
  if (!valid) {
    return;
  }

  const name = form.name.trim();
  const identifier = form.account_identifier.trim();
  const notes = form.notes.trim() || null;
  const credential = form.credential ? form.credential : undefined;

  saving.value = true;
  try {
    let created: Account | undefined;
    if (props.account) {
      await updateAccount(props.account.id, {
        name,
        account_identifier: identifier,
        notes,
        ...(credential ? { credential } : {}),
      });
      ElMessage.success('账号已更新');
    } else {
      created = await createAccount({
        platform: form.platform,
        name,
        account_identifier: identifier,
        notes,
        ...(credential ? { credential } : {}),
      });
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
