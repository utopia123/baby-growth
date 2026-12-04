// 全站类型定义与常量（对齐后端 Pydantic schemas，DESIGN §7.1/7.8）

/** 医疗免责声明：全局常驻，禁止改写 */
export const DISCLAIMER = '本文档为家庭育儿参考，不能替代医生面诊；如有异常请及时就医';
/** 百科来源说明 */
export const SOURCE_TEXT = '来源：美国儿科学会(AAP) + 崔玉涛 综合';

/** 业务深链锚点（业务固定，导入脚本用 ANCHOR_MAP 映射实际 HTML 锚点） */
export const ANCHORS = {
  growth: 'ch_growth',
  recipe: 'ch05',
  milestone: 'ch_milestone',
} as const;

/** 曲线指标 */
export const METRICS = [
  { key: 'weight', label: '体重', unit: 'kg' },
  { key: 'length', label: '身长', unit: 'cm' },
  { key: 'head', label: '头围', unit: 'cm' },
] as const;

export type MetricKey = (typeof METRICS)[number]['key'];

/** 统一响应包 */
export interface ApiEnvelope<T> {
  code: number;
  data: T;
  message: string;
}

export interface Child {
  id: number;
  name: string;
  birth_date: string;
  sex: 'M' | 'F';
  is_preterm: boolean;
  gestational_weeks: number | null;
  due_date: string | null;
  age_months: number;
  corrected_age_months: number;
  created_at?: string;
  updated_at?: string;
}

export interface ChildInput {
  name: string;
  birth_date: string;
  sex: 'M' | 'F';
  is_preterm: boolean;
  gestational_weeks?: number | null;
  due_date?: string | null;
}

export interface GrowthRecord {
  id: number;
  child_id: number;
  measured_at: string;
  weight_kg: number | null;
  length_cm: number | null;
  head_circumference_cm: number | null;
  notes: string | null;
  age_months: number;
  corrected_age_months: number;
  created_at?: string;
  updated_at?: string;
}

export interface GrowthRecordInput {
  child_id: number;
  measured_at: string;
  weight_kg?: number | null;
  length_cm?: number | null;
  head_circumference_cm?: number | null;
  notes?: string | null;
}

export interface CurvePoint {
  measured_at: string;
  age_months_corrected: number;
  value: number;
}

export interface ReferencePoint {
  age_months: number;
  p3: number;
  p50: number;
  p97: number;
}

export interface CurveData {
  points: CurvePoint[];
  reference: ReferencePoint[];
  sex: string;
  cutoff_months: number;
}

export interface PhotoLink {
  entity_type: 'milestone' | 'growth' | 'recipe';
  entity_id: number;
  is_cover: boolean;
}

export interface Photo {
  id: number;
  child_id: number | null;
  taken_at: string | null;
  thumb_url: string;
  original_url: string;
  gps_stripped: boolean;
  deleted_at?: string | null;
  created_at?: string;
  links?: PhotoLink[];
}

export interface UploadResult {
  photo: Photo;
  reused: boolean;
}

export interface Milestone {
  id: number;
  child_id: number;
  title: string;
  category: string;
  occurred_at: string;
  description: string | null;
  photo_ids: number[];
  cover_photo_id: number | null;
  photos?: Photo[];
  created_at?: string;
  updated_at?: string;
}

export interface MilestoneInput {
  child_id: number;
  title: string;
  category: string;
  occurred_at: string;
  description?: string | null;
  photo_ids?: number[];
  cover_photo_id?: number | null;
}

export interface Ingredient {
  id?: number;
  name: string;
  quantity?: string | null;
  allergen_flag?: boolean;
  sort_order?: number;
}

export interface Recipe {
  id: number;
  title: string;
  min_age_months: number;
  max_age_months: number;
  steps: string[];
  ingredients: Ingredient[];
  cover_photo_id: number | null;
  notes: string | null;
  created_at?: string;
  updated_at?: string;
}

export interface RecipeInput {
  title: string;
  min_age_months: number;
  max_age_months: number;
  steps?: string[];
  ingredients?: Ingredient[];
  cover_photo_id?: number | null;
  notes?: string | null;
}

export interface RecipeDetail {
  recipe: Recipe;
  tips: Record<string, TipItem>;
}

export interface TipItem {
  title: string;
  text: string;
  anchor: string;
}

export interface TipsPayload {
  growth: TipItem;
  recipe: TipItem;
  milestone: TipItem;
  [key: string]: TipItem;
}

export interface EncyclopediaVersion {
  version: string;
  source_url: string | null;
  imported_at: string | null;
  sha256: string | null;
  chapter_count: number;
  is_current: boolean;
}

export interface SearchHit {
  chapter: string;
  anchor: string;
  title: string;
  snippet: string;
}

export interface SearchResult {
  hits: SearchHit[];
  total: number;
}

export interface ImportResult {
  version: string;
  chapter_count: number;
  smoke_test: string;
  reused?: boolean;
}

export interface BackupStatus {
  last_snapshot: string | null;
  last_integrity: string | null;
  manifest_ok: boolean;
  retention: Record<string, number>;
  dirs: Record<string, boolean>;
  data_root?: string;
}

export interface Snapshot {
  file: string;
  integrity: string;
  manifest_sha256: string;
  size_bytes: number;
}

export interface SnapshotItem {
  type: string;
  file: string;
  date: string;
  size: number;
  integrity: string;
}
