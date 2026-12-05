import { createRouter, createWebHistory } from 'vue-router';
import DefaultLayout from '../layouts/DefaultLayout.vue';

/**
 * 路由表：六个模块统一挂在 DefaultLayout 下，
 * 标题与副标题写在 meta，由布局顶栏读取，避免与导航项两处维护。
 */
const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: DefaultLayout,
      redirect: '/dashboard',
      children: [
        {
          path: 'dashboard',
          name: 'dashboard',
          component: () => import('../pages/dashboard/DashboardView.vue'),
          meta: { title: '首页总览', desc: '账号、额度与签到的整体状态' },
        },
        {
          path: 'accounts',
          name: 'accounts',
          component: () => import('../pages/accounts/AccountsView.vue'),
          meta: { title: '账号管理', desc: '多平台账号的统一入口' },
        },
        {
          path: 'quotas',
          name: 'quotas',
          component: () => import('../pages/quotas/QuotasView.vue'),
          meta: { title: '额度管理', desc: '按平台独立展示额度' },
        },
        {
          path: 'checkins',
          name: 'checkins',
          component: () => import('../pages/checkins/CheckinsView.vue'),
          meta: { title: '签到管理', desc: '签到状态与手动签到' },
        },
        {
          path: 'logs',
          name: 'logs',
          component: () => import('../pages/logs/LogsView.vue'),
          meta: { title: '操作日志', desc: '系统操作与异常记录' },
        },
        {
          path: 'reports',
          name: 'reports',
          component: () => import('../pages/reports/ReportsView.vue'),
          meta: { title: '额度与用量', desc: '平台与账号额度、本期消耗与趋势' },
        },
        {
          path: 'settings',
          name: 'settings',
          component: () => import('../pages/settings/SettingsView.vue'),
          meta: { title: '系统设置', desc: '备份与本地服务' },
        },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/dashboard' },
  ],
});

export default router;
