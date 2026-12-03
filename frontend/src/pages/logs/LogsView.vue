<!-- 操作日志：依赖 Phase 5 的日志写入与查询接口，当前占位。 -->
<template>
  <PlaceholderPage
    title="操作日志"
    stage="Phase 5"
    desc="后端尚无 operation_logs 表与日志接口，当前无数据可展示。"
    :items="[
      '账号添加、删除与状态检测记录',
      '额度刷新与签到执行记录',
      '签到失败与平台接口异常记录',
      '按操作类型、时间范围筛选',
    ]"
  />
</template>

<script setup lang="ts">
import PlaceholderPage from '../../components/PlaceholderPage.vue';
</script>
