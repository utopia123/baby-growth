// fetch 封装：统一解包 {code,data,message}、错误码处理、口令 header
import type { ApiEnvelope } from '../types';

const API_BASE = '/api';
const PASSWORD_KEY = 'baby_growth_password';

export class ApiClientError extends Error {
  readonly code: number;
  readonly status: number;

  constructor(code: number, message: string, status: number) {
    super(message);
    this.name = 'ApiClientError';
    this.code = code;
    this.status = status;
  }
}

let password: string = localStorage.getItem(PASSWORD_KEY) ?? '';

/** 同步一份到 cookie：<img src> 没法带自定义请求头，靠浏览器自动携带。 */
function syncPasswordCookie(value: string): void {
  if (value) {
    document.cookie = `app_pw=${encodeURIComponent(value)}; path=/; SameSite=Lax`;
  } else {
    document.cookie = 'app_pw=; path=/; Max-Age=0';
  }
}

export function setPassword(value: string): void {
  password = value.trim();
  if (password) {
    localStorage.setItem(PASSWORD_KEY, password);
  } else {
    localStorage.removeItem(PASSWORD_KEY);
  }
  syncPasswordCookie(password);
}

// 页面加载时补一次，避免老会话只有 localStorage 没有 cookie
if (password) syncPasswordCookie(password);

export function getPassword(): string {
  return password;
}

function buildQuery(params?: Record<string, string | number | boolean | null | undefined>): string {
  if (!params) return '';
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== null && value !== undefined && value !== '') {
      search.set(key, String(value));
    }
  });
  const text = search.toString();
  return text ? `?${text}` : '';
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (password) headers.set('X-App-Password', password);
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  } catch (error) {
    throw new ApiClientError(-1, `网络请求失败：${String(error)}`, 0);
  }

  let payload: ApiEnvelope<T>;
  try {
    payload = (await response.json()) as ApiEnvelope<T>;
  } catch {
    throw new ApiClientError(-1, '服务返回非 JSON 响应', response.status);
  }
  if (payload.code !== 0) {
    if (payload.code === 40101) setPassword('');
    throw new ApiClientError(payload.code, payload.message || '请求失败', response.status);
  }
  return payload.data;
}

export function apiGet<T>(
  path: string,
  params?: Record<string, string | number | boolean | null | undefined>,
): Promise<T> {
  return request<T>(`${path}${buildQuery(params)}`);
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  const payload = body instanceof FormData ? body : JSON.stringify(body ?? {});
  return request<T>(path, { method: 'POST', body: payload });
}

export function apiPut<T>(path: string, body?: unknown): Promise<T> {
  const payload = body instanceof FormData ? body : JSON.stringify(body ?? {});
  return request<T>(path, { method: 'PUT', body: payload });
}

export function apiDelete<T>(path: string): Promise<T> {
  return request<T>(path, { method: 'DELETE' });
}

/** 健康检查不走 /api 前缀，也不受口令影响 */
export async function apiHealthCheck(): Promise<{ status: string; db: boolean; integrity: string }> {
  const response = await fetch('/healthz');
  const payload = (await response.json()) as ApiEnvelope<{
    status: string;
    db: boolean;
    integrity: string;
  }>;
  if (!response.ok || payload.code !== 0) {
    throw new ApiClientError(payload.code, payload.message, response.status);
  }
  return payload.data;
}

/** 取本地时区的 YYYY-MM-DD（toISOString 是 UTC，东八区凌晨会差一天）。 */
export function localDateString(date: Date = new Date()): string {
  const year = date.getFullYear();
  const month = String(date.getMonth() + 1).padStart(2, '0');
  const day = String(date.getDate()).padStart(2, '0');
  return `${year}-${month}-${day}`;
}
