// 各模块 API 调用函数（路径与后端 §3.3 逐一对应）
import { apiDelete, apiGet, apiPost, apiPut } from './client';
import type {
  BackupStatus,
  Child,
  ChildInput,
  CurveData,
  EncyclopediaVersion,
  GrowthRecord,
  GrowthRecordInput,
  ImportResult,
  Milestone,
  MilestoneInput,
  Photo,
  Recipe,
  RecipeDetail,
  RecipeInput,
  SearchResult,
  Snapshot,
  SnapshotItem,
  TipsPayload,
  UploadResult,
} from '../types';

export const childrenApi = {
  list: () => apiGet<Child[]>('/children'),
  create: (input: ChildInput) => apiPost<Child>('/children', input),
  update: (id: number, input: Partial<ChildInput>) => apiPut<Child>(`/children/${id}`, input),
  remove: (id: number) => apiDelete<{ deleted: boolean }>(`/children/${id}`),
};

export const growthApi = {
  records: (childId: number, from?: string, to?: string) =>
    apiGet<GrowthRecord[]>('/growth/records', { child_id: childId, from, to }),
  create: (input: GrowthRecordInput) => apiPost<GrowthRecord>('/growth/records', input),
  update: (id: number, input: Partial<GrowthRecordInput>) =>
    apiPut<GrowthRecord>(`/growth/records/${id}`, input),
  remove: (id: number) => apiDelete<{ deleted: boolean }>(`/growth/records/${id}`),
  curve: (childId: number, metric: string) =>
    apiGet<CurveData>('/growth/curve', { child_id: childId, metric }),
};

export const milestonesApi = {
  list: (childId: number, category?: string, from?: string, to?: string) =>
    apiGet<Milestone[]>('/milestones', {
      child_id: childId,
      category,
      from,
      to,
    }),
  create: (input: MilestoneInput) => apiPost<Milestone>('/milestones', input),
  get: (id: number) => apiGet<Milestone>(`/milestones/${id}`),
  update: (id: number, input: Partial<MilestoneInput>) =>
    apiPut<Milestone>(`/milestones/${id}`, input),
  remove: (id: number) => apiDelete<{ deleted: boolean }>(`/milestones/${id}`),
};

export const photosApi = {
  upload: (file: File, childId: number | null) => {
    const form = new FormData();
    form.append('file', file);
    if (childId !== null) form.append('child_id', String(childId));
    return apiPost<UploadResult>('/photos/upload', form);
  },
  list: (childId?: number | null, from?: string, to?: string) =>
    apiGet<Photo[]>('/photos', { child_id: childId ?? undefined, from, to }),
  trash: () => apiGet<Photo[]>('/photos/trash'),
  get: (id: number) => apiGet<Photo>(`/photos/${id}`),
  setChild: (id: number, childId: number | null) =>
    apiPut<Photo>(`/photos/${id}`, { child_id: childId }),
  remove: (id: number) => apiDelete<{ deleted: boolean }>(`/photos/${id}`),
  restore: (id: number) => apiPost<Photo>(`/photos/${id}/restore`),
  purgeGps: () => apiPost<{ processed: number }>('/photos/purge-gps'),
  originalUrl: (id: number) => `/api/photos/${id}/original`,
};

export const recipesApi = {
  list: (params: { child_id?: number; min_age?: number; max_age?: number; ingredient?: string }) =>
    apiGet<Recipe[]>('/recipes', params),
  get: (id: number) => apiGet<RecipeDetail>(`/recipes/${id}`),
  create: (input: RecipeInput) => apiPost<Recipe>('/recipes', input),
  update: (id: number, input: Partial<RecipeInput>) => apiPut<Recipe>(`/recipes/${id}`, input),
  remove: (id: number) => apiDelete<{ deleted: boolean }>(`/recipes/${id}`),
};

export const encyclopediaApi = {
  version: () => apiGet<EncyclopediaVersion>('/encyclopedia/version'),
  chapters: () =>
    apiGet<Array<{ anchor: string; title: string }>>('/encyclopedia/chapters'),
  search: (q: string, limit = 20) =>
    apiGet<SearchResult>('/encyclopedia/search', { q, limit }),
  tips: () => apiGet<TipsPayload>('/encyclopedia/tips'),
  importHtml: (htmlPath: string) => apiPost<ImportResult>('/encyclopedia/import', { html_path: htmlPath }),
  importFile: (file: File) => {
    const form = new FormData();
    form.append('file', file);
    return apiPost<ImportResult>('/encyclopedia/import', form);
  },
  rollback: () => apiPost<{ version: string }>('/encyclopedia/rollback'),
  contentUrl: () => '/encyclopedia/current.html',
};

export const backupApi = {
  status: () => apiGet<BackupStatus>('/backup/status'),
  snapshot: () => apiPost<Snapshot>('/backup/snapshot'),
  snapshots: () => apiGet<SnapshotItem[]>('/backup/snapshots'),
  restore: (file: string) =>
    apiPost<{ file: string; integrity: string; size_bytes: number }>('/backup/restore', { file }),
};
