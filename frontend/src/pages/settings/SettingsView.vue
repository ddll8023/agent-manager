<!-- 系统设置：依赖 Phase 5/6 的配置、调度与备份能力，当前占位。 -->
<template>
  <PlaceholderPage
    title="系统设置"
    stage="Phase 5–6"
    desc="后端尚无 settings 表与配置接口，当前无可用设置项。"
    :items="[
      '自动签到时间与自动刷新开关',
      '数据备份与恢复',
      '本地服务端口与时区配置',
      '凭据密钥来源说明',
    ]"
  />
</template>

<script setup lang="ts">
import PlaceholderPage from '../../components/PlaceholderPage.vue';
</script>
