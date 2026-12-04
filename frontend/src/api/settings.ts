/**
 * 系统设置接口封装。
 * 保存返回完整配置列表，直接用返回值刷新界面，不必再查一次。
 */
import { post } from './request';
import type { SettingItem, SettingsOverview } from '../types/settings';

/** 配置项与运行环境信息。 */
export function getSettings(): Promise<SettingsOverview> {
  return post<SettingsOverview>('/settings/list');
}

/** 按 key 保存配置，允许只提交部分项。 */
export function saveSettings(values: Record<string, string>): Promise<SettingItem[]> {
  return post<SettingItem[]>('/settings/save', { values });
}
