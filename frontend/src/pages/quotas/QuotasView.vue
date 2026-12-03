<!-- 额度管理：依赖 Phase 3/4 的平台额度查询能力，当前占位。 -->
<template>
  <PlaceholderPage
    title="额度管理"
    stage="Phase 3–5"
    desc="额度查询依赖各平台接口可用性验证，尚未实现；当前不做占位数值。"
    :items="[
      '按平台、账号筛选额度',
      '额度快照与历史变化查询',
      '额度类型与到期时间展示',
      '单账号与批量刷新',
    ]"
  />
</template>

<script setup lang="ts">
import PlaceholderPage from '../../components/PlaceholderPage.vue';
</script>
