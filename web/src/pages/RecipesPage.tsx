// 食谱列表/详情、月龄筛选、食材过敏原、ch05 提示（R-17/R-18）
import type React from 'react';
import { useState } from 'react';
import TipCard from '../components/common/TipCard';
import Modal from '../components/common/Modal';
import EmptyState from '../components/common/EmptyState';
import { useChildContext } from '../context/ChildContext';
import { useApi } from '../hooks/useApi';
import { apiGet, apiPost } from '../api/client';
import { recipesApi } from '../api/endpoints';
import { ANCHORS } from '../types';
import type { Ingredient, Recipe, RecipeDetail, RecipeInput } from '../types';

const EMPTY_FORM: RecipeInput = {
  title: '',
  min_age_months: 6,
  max_age_months: 8,
  steps: [],
  ingredients: [],
  cover_photo_id: null,
  notes: '',
};

export default function RecipesPage(): React.ReactElement {
  const { childId } = useChildContext();
  const [minAge, setMinAge] = useState<string>('');
  const [maxAge, setMaxAge] = useState<string>('');
  const [ingredient, setIngredient] = useState<string>('');
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [open, setOpen] = useState<boolean>(false);
  const [editing, setEditing] = useState<Recipe | null>(null);
  const [form, setForm] = useState<RecipeInput>(EMPTY_FORM);
  const [stepsText, setStepsText] = useState<string>('');
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);

  const listState = useApi<Recipe[]>(
    () =>
      recipesApi.list({
        child_id: childId ?? undefined,
        min_age: minAge ? Number(minAge) : undefined,
        max_age: maxAge ? Number(maxAge) : undefined,
        ingredient: ingredient || undefined,
      }),
    [childId, minAge, maxAge, ingredient],
  );
  const detailState = useApi<RecipeDetail>(
    () => recipesApi.get(selectedId ?? 0),
    [selectedId],
  );

  const openCreate = (): void => {
    setEditing(null);
    setForm({ ...EMPTY_FORM, ingredients: [], steps: [] });
    setStepsText('');
    setMessage(null);
    setOpen(true);
  };

  const openEdit = (recipe: Recipe): void => {
    setEditing(recipe);
    setForm({
      title: recipe.title,
      min_age_months: recipe.min_age_months,
      max_age_months: recipe.max_age_months,
      steps: [...recipe.steps],
      ingredients: recipe.ingredients.map((item) => ({ ...item })),
      cover_photo_id: recipe.cover_photo_id,
      notes: recipe.notes,
    });
    setStepsText(recipe.steps.join('\n'));
    setMessage(null);
    setOpen(true);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      const payload: RecipeInput = {
        ...form,
        steps: stepsText.split('\n').map((line) => line.trim()).filter(Boolean),
        ingredients: (form.ingredients ?? []).map((item) => ({
          name: item.name,
          quantity: item.quantity ?? null,
          allergen_flag: Boolean(item.allergen_flag),
        })),
      };
      if (editing) {
        await recipesApi.update(editing.id, payload);
      } else {
        await recipesApi.create(payload);
      }
      setOpen(false);
      listState.reload();
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (recipe: Recipe): Promise<void> => {
    if (!window.confirm(`删除食谱「${recipe.title}」？`)) return;
    await recipesApi.remove(recipe.id);
    if (selectedId === recipe.id) setSelectedId(null);
    listState.reload();
  };

  const addIngredient = (): void => {
    const next: Ingredient = { name: '', quantity: '', allergen_flag: false };
    setForm({ ...form, ingredients: [...(form.ingredients ?? []), next] });
  };

  const updateIngredient = (index: number, patch: Partial<Ingredient>): void => {
    const items = (form.ingredients ?? []).map((item, i) => (i === index ? { ...item, ...patch } : item));
    setForm({ ...form, ingredients: items });
  };

  const handleExport = async (): Promise<void> => {
    try {
      const data = await apiGet<Record<string, unknown>>('/recipes/export');
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `recipes-${new Date().toISOString().slice(0, 10)}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (reason) {
      window.alert(`导出失败：${reason instanceof Error ? reason.message : String(reason)}`);
    }
  };

  const handleImport = async (event: React.ChangeEvent<HTMLInputElement>): Promise<void> => {
    const file = event.target.files?.[0];
    event.target.value = '';
    if (!file) return;
    let payload: unknown;
    try {
      payload = JSON.parse(await file.text());
    } catch {
      window.alert('这个文件不是有效的 JSON');
      return;
    }
    try {
      const result = await apiPost<{
        created: number;
        skipped: number;
        failed: string[];
      }>('/recipes/import?mode=skip', payload);
      const failed = result.failed.length ? `，失败 ${result.failed.length} 条` : '';
      window.alert(`导入完成：新增 ${result.created} 条，跳过同名 ${result.skipped} 条${failed}`);
      listState.reload();
    } catch (reason) {
      window.alert(`导入失败：${reason instanceof Error ? reason.message : String(reason)}`);
    }
  };

  const tip = detailState.data?.tips?.recipe;

  return (
    <section className="page">
      <div className="page-header">
        <h1>食谱</h1>
        <div className="header-actions">
          <button type="button" className="btn btn-small" onClick={() => void handleExport()}>
            ↓ 导出
          </button>
          <label className="btn btn-small upload-button">
            ↑ 导入
            <input
              type="file"
              accept="application/json,.json"
              style={{ display: 'none' }}
              onChange={(event) => void handleImport(event)}
            />
          </label>
          <button type="button" className="btn btn-primary" onClick={openCreate}>+ 新建食谱</button>
        </div>
      </div>
      <div className="filter-bar">
        <label>最小月龄
          <input type="number" min={0} value={minAge} onChange={(e) => setMinAge(e.target.value)} placeholder="如 6" />
        </label>
        <label>最大月龄
          <input type="number" min={0} value={maxAge} onChange={(e) => setMaxAge(e.target.value)} placeholder="如 8" />
        </label>
        <label>食材
          <input value={ingredient} onChange={(e) => setIngredient(e.target.value)} placeholder="搜索食材" />
        </label>
      </div>

      <div className="two-column">
        <div className="card recipe-list">
          <h2>食谱列表</h2>
          {listState.loading && <p className="hint">加载中…</p>}
          {listState.data && listState.data.length === 0 && <EmptyState emoji="🍲" message="没有符合条件的食谱。" />}
          <ul className="link-list">
            {(listState.data ?? []).map((recipe) => (
              <li key={recipe.id} className={selectedId === recipe.id ? 'active' : ''}>
                <button type="button" className="link-item" onClick={() => setSelectedId(recipe.id)}>
                  <strong>{recipe.title}</strong>
                  <span className="muted">{recipe.min_age_months}–{recipe.max_age_months} 月</span>
                </button>
                <span className="list-actions">
                  <button type="button" className="btn btn-small btn-ghost" onClick={() => openEdit(recipe)}>编辑</button>
                  <button type="button" className="btn btn-small btn-danger" onClick={() => void handleDelete(recipe)}>删除</button>
                </span>
              </li>
            ))}
          </ul>
        </div>

        <aside className="side-column">
          {selectedId === null ? (
            <EmptyState message="从左侧选择一个食谱查看详情。" />
          ) : detailState.loading ? (
            <p className="hint">详情加载中…</p>
          ) : detailState.data ? (
            <article className="card recipe-detail">
              <TipCard
                title={tip?.title ?? '辅食添加原则'}
                text={tip?.text ?? '满 6 月龄、富铁起步、单一引入观察 3~5 天'}
                anchor={tip?.anchor || ANCHORS.recipe}
              />
              <h2>{detailState.data.recipe.title}</h2>
              <h3>食材</h3>
              <ul>
                {detailState.data.recipe.ingredients.map((item) => (
                  <li key={item.id ?? item.name}>
                    {item.name} {item.quantity || ''}
                    {item.allergen_flag && <span className="badge warn">过敏原</span>}
                  </li>
                ))}
              </ul>
              <h3>步骤</h3>
              <ol>
                {detailState.data.recipe.steps.map((step, index) => (
                  <li key={index}>{step}</li>
                ))}
              </ol>
              <p className="muted">适用月龄：{detailState.data.recipe.min_age_months}–{detailState.data.recipe.max_age_months} 月</p>
              {detailState.data.recipe.notes && <p>{detailState.data.recipe.notes}</p>}
            </article>
          ) : (
            <p className="form-error">{detailState.error ?? '详情加载失败'}</p>
          )}
        </aside>
      </div>

      {open && (
        <Modal title={editing ? '编辑食谱' : '新建食谱'} onClose={() => setOpen(false)}>
          <form className="form" onSubmit={submit}>
            <label>标题
              <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </label>
            <div className="form-row">
              <label>最小月龄
                <input type="number" min={0} required value={form.min_age_months}
                  onChange={(e) => setForm({ ...form, min_age_months: Number(e.target.value) })} />
              </label>
              <label>最大月龄
                <input type="number" min={0} required value={form.max_age_months}
                  onChange={(e) => setForm({ ...form, max_age_months: Number(e.target.value) })} />
              </label>
            </div>
            <fieldset>
              <legend>食材
                <button type="button" className="btn btn-small btn-ghost" onClick={addIngredient}>+ 添加</button>
              </legend>
              {(form.ingredients ?? []).map((item, index) => (
                <div className="ingredient-row" key={index}>
                  <input placeholder="名称" required value={item.name}
                    onChange={(e) => updateIngredient(index, { name: e.target.value })} />
                  <input placeholder="用量" value={item.quantity ?? ''}
                    onChange={(e) => updateIngredient(index, { quantity: e.target.value })} />
                  <label className="checkbox-line">
                    <input type="checkbox" checked={Boolean(item.allergen_flag)}
                      onChange={(e) => updateIngredient(index, { allergen_flag: e.target.checked })} />
                    过敏原
                  </label>
                  <button type="button" className="btn btn-small btn-danger"
                    onClick={() => setForm({ ...form, ingredients: (form.ingredients ?? []).filter((_, i) => i !== index) })}>
                    ×
                  </button>
                </div>
              ))}
            </fieldset>
            <label>步骤（每行一步）
              <textarea rows={5} value={stepsText} onChange={(e) => setStepsText(e.target.value)} />
            </label>
            <label>备注
              <textarea rows={2} value={form.notes ?? ''} onChange={(e) => setForm({ ...form, notes: e.target.value })} />
            </label>
            {message && <p className="form-error">{message}</p>}
            <div className="form-actions">
              <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>取消</button>
              <button type="submit" className="btn btn-primary" disabled={saving}>{saving ? '保存中…' : '保存'}</button>
            </div>
          </form>
        </Modal>
      )}
    </section>
  );
}
