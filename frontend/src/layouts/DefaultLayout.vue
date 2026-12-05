<!--
  全局布局：左侧固定导航 + 顶栏 + 内容区。
  导航项与路由 name 一一对应，标题从 route.meta 读取，避免两处维护。
-->
<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">AM</div>
        <div class="brand-text">
          <strong>Agent Manager</strong>
          <span>v0.1 · 本地运行</span>
        </div>
      </div>

      <nav class="nav">
        <template v-for="section in navSections" :key="section.label">
          <div class="nav-group">{{ section.label }}</div>
          <router-link
            v-for="item in section.items"
            :key="item.name"
            :to="{ name: item.name }"
            class="nav-item"
          >
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <path v-for="d in item.paths" :key="d" :d="d" />
            </svg>
            <span>{{ item.title }}</span>
          </router-link>
        </template>
      </nav>

      <div class="foot">
        <i class="dot" />
        <span>本地服务 · 127.0.0.1</span>
      </div>
    </aside>

    <div class="main">
      <header class="topbar">
        <h1>{{ pageTitle }}</h1>
        <span v-if="pageDesc" class="crumb">{{ pageDesc }}</span>
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue';
import { useRoute } from 'vue-router';

interface NavItem {
  name: string;
  title: string;
  /** 图标以 path 的 d 属性数组描述，避免引入图标库。 */
  paths: string[];
}

const navSections: { label: string; items: NavItem[] }[] = [
  {
    label: '概览',
    items: [
      {
        name: 'dashboard',
        title: '首页总览',
        paths: ['M5 3h5v7H5zM14 3h5v7h-5zM5 14h5v7H5zM14 14h5v7h-5z'],
      },
    ],
  },
  {
    label: '资源',
    items: [
      {
        name: 'accounts',
        title: '账号管理',
        paths: [
          'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2',
          'M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8',
          'M22 21v-2a4 4 0 0 0-3-3.87',
        ],
      },
      {
        name: 'quotas',
        title: '额度管理',
        paths: [
          'M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3',
          'M4 6v6c0 1.7 3.6 3 8 3s8-1.3 8-3V6',
          'M4 12v6c0 1.7 3.6 3 8 3s8-1.3 8-3v-6',
        ],
      },
      {
        name: 'checkins',
        title: '签到管理',
        paths: [
          'M5 5h14a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2',
          'M8 3v4M16 3v4M3 11h18',
          'm9 16 2 2 4-4',
        ],
      },
    ],
  },
  {
    label: '系统',
    items: [
      {
        name: 'logs',
        title: '操作日志',
        paths: ['M4 6h16M4 12h16M4 18h10'],
      },
      {
        name: 'reports',
        title: '额度与用量',
        paths: ['M4 20V10M10 20V4M16 20v-7M22 20H2'],
      },
      {
        name: 'settings',
        title: '系统设置',
        paths: [
          'M12 15.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7',
          'M12 2v3M12 19v3M4.22 4.22l2.12 2.12M17.66 17.66l2.12 2.12M2 12h3M19 12h3M4.22 19.78l2.12-2.12M17.66 6.34l2.12-2.12',
        ],
      },
    ],
  },
];

const route = useRoute();
const pageTitle = computed(() => (route.meta.title as string) ?? 'Agent Manager');
const pageDesc = computed(() => (route.meta.desc as string) ?? '');
</script>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: var(--am-sidebar-w) 1fr;
  height: 100%;
  overflow: hidden;
}

/* ---- 侧栏 ---- */
.sidebar {
  display: flex;
  flex-direction: column;
  background: var(--am-sidebar);
  border-right: 1px solid var(--am-border);
  overflow: hidden;
}
.brand {
  height: 56px;
  flex: none;
  display: flex;
  align-items: center;
  gap: 9px;
  padding: 0 14px;
  border-bottom: 1px solid var(--am-border);
}
.brand-mark {
  width: 26px;
  height: 26px;
  flex: none;
  display: grid;
  place-items: center;
  border-radius: var(--am-radius-sm);
  background: linear-gradient(135deg, var(--am-brand), #7aa2ff);
  color: #fff;
  font-size: 12.5px;
  font-weight: 700;
  letter-spacing: -0.5px;
}
.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.25;
  min-width: 0;
}
.brand-text strong {
  font-size: 13px;
  font-weight: 600;
}
.brand-text span {
  font-size: 10.5px;
  color: var(--am-text-3);
}

.nav {
  flex: 1;
  overflow-y: auto;
  padding: 10px 8px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.nav-group {
  padding: 8px 8px 5px;
  font-size: 11px;
  color: var(--am-text-3);
  letter-spacing: 0.4px;
}
.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px;
  border-radius: var(--am-radius-sm);
  color: var(--am-text-2);
  font-size: 13px;
  text-decoration: none;
  transition: background var(--am-t), color var(--am-t);
}
.nav-item:hover {
  background: var(--am-panel-2);
  color: var(--am-text);
}
.nav-item.router-link-active {
  background: var(--am-brand-soft);
  color: var(--am-brand);
  font-weight: 600;
}
.nav-item svg {
  width: 16px;
  height: 16px;
  flex: none;
  stroke: currentColor;
  fill: none;
  stroke-width: 1.6;
  stroke-linecap: round;
  stroke-linejoin: round;
}

.foot {
  flex: none;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-top: 1px solid var(--am-border);
  color: var(--am-text-3);
  font-size: 11px;
}
.dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--am-ok);
  flex: none;
}

/* ---- 主区 ---- */
.main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  overflow: hidden;
}
.topbar {
  height: 56px;
  flex: none;
  display: flex;
  align-items: baseline;
  gap: 10px;
  padding: 0 20px;
  background: var(--am-panel);
  border-bottom: 1px solid var(--am-border);
}
.topbar h1 {
  margin: 0;
  font-size: 14.5px;
  font-weight: 600;
  line-height: 56px;
}
.crumb {
  font-size: 11.5px;
  color: var(--am-text-3);
}
.content {
  flex: 1;
  overflow-y: auto;
  padding: 18px 20px 28px;
}
</style>
