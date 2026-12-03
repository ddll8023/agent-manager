<!--
  通用占位页：功能未进入当前开发阶段的模块复用此组件，
  明确标出所属阶段与计划内容，避免空白页被误认为故障。
-->
<template>
  <section class="placeholder am-card">
    <div class="head">
      <h2>{{ title }}</h2>
      <span class="am-tag am-tag--brand">{{ stage }}</span>
    </div>
    <p class="desc">{{ desc }}</p>
    <ul v-if="items.length" class="list">
      <li v-for="item in items" :key="item">{{ item }}</li>
    </ul>
  </section>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    /** 模块标题。 */
    title: string;
    /** 所属开发阶段。 */
    stage: string;
    /** 一句话说明当前状态。 */
    desc?: string;
    /** 计划支持的能力。 */
    items?: string[];
  }>(),
  {
    desc: '该模块尚未进入开发阶段，接口与页面均未实现。',
    items: () => [],
  },
);
</script>

<style scoped>
.placeholder {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.head {
  display: flex;
  align-items: center;
  gap: 8px;
}
h2 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 600;
}
.desc {
  margin: 0;
  color: var(--am-text-2);
  font-size: 12.5px;
}
.list {
  margin: 2px 0 0;
  padding-left: 18px;
  color: var(--am-text-3);
  font-size: 12.5px;
  line-height: 1.9;
}
</style>
