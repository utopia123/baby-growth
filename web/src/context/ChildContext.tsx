// 全局 child_id 状态、儿童列表加载、切换与 localStorage 持久化（R-05）
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { childrenApi } from '../api/endpoints';
import type { Child, ChildInput } from '../types';

const STORAGE_KEY = 'baby_growth_child_id';

interface ChildContextValue {
  children: Child[];
  current: Child | null;
  childId: number | null;
  loading: boolean;
  error: string | null;
  setChildId: (id: number | null) => void;
  refresh: () => Promise<void>;
  create: (input: ChildInput) => Promise<Child>;
  update: (id: number, input: Partial<ChildInput>) => Promise<Child>;
  remove: (id: number) => Promise<void>;
}

const ChildContext = createContext<ChildContextValue | null>(null);

export function ChildProvider(props: { children: React.ReactNode }): React.ReactElement {
  const [items, setItems] = useState<Child[]>([]);
  const [childId, setChildIdState] = useState<number | null>(() => {
    const raw = localStorage.getItem(STORAGE_KEY);
    return raw ? Number(raw) : null;
  });
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const setChildId = useCallback((id: number | null) => {
    setChildIdState(id);
    if (id === null) {
      localStorage.removeItem(STORAGE_KEY);
    } else {
      localStorage.setItem(STORAGE_KEY, String(id));
    }
  }, []);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await childrenApi.list();
      setItems(list);
      const stored = localStorage.getItem(STORAGE_KEY);
      const storedId = stored ? Number(stored) : null;
      const valid = list.some((item) => item.id === storedId);
      const next = valid ? storedId : (list[0]?.id ?? null);
      setChildId(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setLoading(false);
    }
  }, [setChildId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const create = useCallback(
    async (input: ChildInput) => {
      const created = await childrenApi.create(input);
      await refresh();
      setChildId(created.id);
      return created;
    },
    [refresh, setChildId],
  );

  const update = useCallback(
    async (id: number, input: Partial<ChildInput>) => {
      const updated = await childrenApi.update(id, input);
      await refresh();
      return updated;
    },
    [refresh],
  );

  const remove = useCallback(
    async (id: number) => {
      await childrenApi.remove(id);
      await refresh();
    },
    [refresh],
  );

  const value = useMemo<ChildContextValue>(() => {
    const current = items.find((item) => item.id === childId) ?? null;
    return {
      children: items,
      current,
      childId: current?.id ?? null,
      loading,
      error,
      setChildId,
      refresh,
      create,
      update,
      remove,
    };
  }, [items, childId, loading, error, setChildId, refresh, create, update, remove]);

  return <ChildContext.Provider value={value}>{props.children}</ChildContext.Provider>;
}

export function useChildContext(): ChildContextValue {
  const context = useContext(ChildContext);
  if (!context) {
    throw new Error('useChildContext 必须在 ChildProvider 内使用');
  }
  return context;
}
