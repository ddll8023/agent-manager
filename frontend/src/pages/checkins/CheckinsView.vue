<!-- 签到管理：依赖 Phase 3/4 的平台签到能力，当前占位。 -->
<template>
  <PlaceholderPage
    title="签到管理"
    stage="Phase 3–5"
    desc="签到状态查询与执行依赖各平台接口验证，尚未实现。"
    :items="[
      '今日签到概览与按平台筛选',
      '单账号签到与批量签到',
      '自动签到时间与重试配置',
      '签到历史记录',
    ]"
  />
</template>

<script setup lang="ts">
import PlaceholderPage from '../../components/PlaceholderPage.vue';
</script>
