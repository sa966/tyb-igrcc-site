import { apiClient } from '../client';
import {
  getSettingsParamsSchema,
  getSettingsResponseSchema,
  settingRecordSchema,
  upsertSettingRequestSchema,
  upsertSettingResponseSchema,
  type GetSettingsParams,
  type Setting,
  type SettingRecord,
  type UpsertSettingRequest,
} from '../schemas/settings.schema';

type SettingsListResult = {
  items: Setting[];
  raw: SettingRecord[];
};

const normalizeSetting = (record: SettingRecord): Setting => ({
  id: record.id,
  entityType: record.entityType ?? record.entity_type,
  entityId: (record.entityId ?? record.entity_id) ?? null,
  category: record.category,
  settingKey: record.settingKey ?? record.setting_key ?? '',
  settingValue: record.settingValue ?? record.setting_value ?? null,
  description: record.description ?? null,
  isPublic: record.isPublic ?? record.is_public,
  createdAt: record.createdAt ?? record.created_at,
  updatedAt: record.updatedAt ?? record.updated_at,
});

export const getSettings = async (params?: GetSettingsParams): Promise<SettingsListResult> => {
  const validatedParams = params ? getSettingsParamsSchema.parse(params) : {};
  const query = new URLSearchParams();

  Object.entries(validatedParams).forEach(([key, value]) => {
    if (value !== undefined && value !== null) {
      query.append(key, String(value));
    }
  });

  const url = `/settings${query.toString() ? `?${query.toString()}` : ''}`;
  const response = await apiClient.get(url);
  const parsed = getSettingsResponseSchema.parse(response.data);
  const records = Array.isArray(parsed.data)
    ? parsed.data
    : Array.isArray(parsed.settings)
    ? parsed.settings
    : [];

  const normalized = records.map((item) => normalizeSetting(settingRecordSchema.parse(item)));

  return {
    items: normalized,
    raw: records,
  };
};

export const upsertSetting = async (
  payload: UpsertSettingRequest,
  id?: string,
): Promise<Setting> => {
  const validated = upsertSettingRequestSchema.parse(payload);
  const endpoint = id ? `/settings/${id}` : '/settings';
  const method = id ? apiClient.put : apiClient.post;

  const response = await method(endpoint, {
    entity_type: validated.entityType,
    entity_id: validated.entityId,
    category: validated.category,
    setting_key: validated.settingKey,
    setting_value: validated.settingValue,
    description: validated.description,
    is_public: validated.isPublic,
  });

  const parsed = upsertSettingResponseSchema.parse(response.data);

  if (parsed.data) {
    if ('category' in parsed.data && parsed.data.category) {
      const record = settingRecordSchema.parse(parsed.data);
      return normalizeSetting(record);
    }

    const fallbackId = parsed.data.id ?? id;
    return {
      id: fallbackId,
      entityType: validated.entityType,
      entityId: validated.entityId ?? null,
      category: validated.category,
      settingKey: validated.settingKey,
      settingValue: validated.settingValue,
      description: validated.description ?? null,
      isPublic: validated.isPublic,
    };
  }

  return {
    id,
    entityType: validated.entityType,
    entityId: validated.entityId ?? null,
    category: validated.category,
    settingKey: validated.settingKey,
    settingValue: validated.settingValue,
    description: validated.description ?? null,
    isPublic: validated.isPublic,
  };
};

export const deleteSetting = async (id: string): Promise<void> => {
  await apiClient.delete(`/settings/${id}`);
};


/**
 * The full system settings bundle plus its `version` (the row's updated_at),
 * read fresh from the database. Pass `version` back to
 * patchSystemSettings so a concurrent edit is detected (409) instead of
 * silently overwritten.
 */
export type SystemSettingsSnapshot = {
  settings: Record<string, unknown>;
  version: string | null;
};

const unwrapSnapshot = (body: unknown): SystemSettingsSnapshot => {
  const envelope = (body ?? {}) as { data?: unknown };
  const data = (envelope.data ?? body ?? {}) as {
    settings?: unknown;
    version?: unknown;
  };
  const settings =
    data.settings && typeof data.settings === 'object' && !Array.isArray(data.settings)
      ? (data.settings as Record<string, unknown>)
      : null;
  if (!settings) {
    throw new Error('System settings response did not include a settings bundle');
  }
  return {
    settings,
    version: typeof data.version === 'string' ? data.version : null,
  };
};

export const getSystemSettings = async (): Promise<SystemSettingsSnapshot> => {
  const response = await apiClient.get('/settings/system/');
  return unwrapSnapshot(response.data);
};

/**
 * Deep-merge `sections` (snake_case section -> key -> value) into the stored
 * settings. Keys not sent are kept as stored.
 */
export const patchSystemSettings = async (payload: {
  sections: Record<string, Record<string, unknown>>;
  version: string | null;
}): Promise<SystemSettingsSnapshot> => {
  const response = await apiClient.patch('/settings/system/', payload);
  return unwrapSnapshot(response.data);
};

/** System Settings -> Reports: send yesterday's daily report to its saved recipients now. */
export const sendDailyReportNow = async (
  kind: "financial" | "app_stats",
): Promise<{ sent: number; recipients: number; day: string }> => {
  const response = await apiClient.post<{ data?: { sent: number; recipients: number; day: string } }>(
    `/finance/daily-reports/${kind}/send-now/`,
  );
  return response.data?.data ?? { sent: 0, recipients: 0, day: "" };
};

