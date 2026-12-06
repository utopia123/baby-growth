// 儿童档案列表 / 新建 / 编辑（R-06）
import type React from 'react';
import { useState } from 'react';
import { useChildContext } from '../context/ChildContext';
import EmptyState from '../components/common/EmptyState';
import Modal from '../components/common/Modal';
import type { Child, ChildInput } from '../types';

const EMPTY_FORM: ChildInput = {
  name: '',
  birth_date: '',
  sex: 'M',
  is_preterm: false,
  gestational_weeks: null,
  due_date: null,
};

export default function ChildrenPage(): React.ReactElement {
  const { children, childId, setChildId, create, update, remove, loading, error } =
    useChildContext();
  const [open, setOpen] = useState<boolean>(false);
  const [editing, setEditing] = useState<Child | null>(null);
  const [form, setForm] = useState<ChildInput>(EMPTY_FORM);
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);

  const openCreate = (): void => {
    setEditing(null);
    setForm({ ...EMPTY_FORM });
    setMessage(null);
    setOpen(true);
  };

  const openEdit = (child: Child): void => {
    setEditing(child);
    setForm({
      name: child.name,
      birth_date: child.birth_date,
      sex: child.sex,
      is_preterm: child.is_preterm,
      gestational_weeks: child.gestational_weeks,
      due_date: child.due_date,
    });
    setMessage(null);
    setOpen(true);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      if (editing) {
        await update(editing.id, form);
      } else {
        await create(form);
      }
      setOpen(false);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };

  const handleRemove = async (child: Child): Promise<void> => {
    if (!window.confirm(`确定删除「${child.name}」的档案？相关生长记录与大事记也会删除。`)) {
      return;
    }
    try {
      await remove(child.id);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    }
  };

  return (
    <section className="page">
      <div className="page-header">
        <h1>儿童档案</h1>
        <button type="button" className="btn btn-primary" onClick={openCreate}>
          + 新增孩子
        </button>
      </div>
      {error && <p className="form-error">{error}</p>}
      {loading ? (
        <p className="hint">加载中…</p>
      ) : children.length === 0 ? (
        <EmptyState emoji="🐣" message="还没有孩子档案，先添加一位吧。" action={
          <button type="button" className="btn btn-primary" onClick={openCreate}>添加孩子</button>
        } />
      ) : (
        <div className="card-grid">
          {children.map((child) => (
            <article
              key={child.id}
              className={`card child-card ${childId === child.id ? 'selected' : ''}`}
            >
              <div className="child-card-head">
                <h2>{child.name}</h2>
                <span className="badge">{child.sex === 'M' ? '男' : '女'}</span>
              </div>
              <dl className="kv-list">
                <div><dt>出生日期</dt><dd>{child.birth_date}</dd></div>
                <div><dt>实际月龄</dt><dd>{child.age_months.toFixed(1)} 月</dd></div>
                <div><dt>矫正月龄</dt><dd>{child.corrected_age_months.toFixed(1)} 月</dd></div>
                <div>
                  <dt>出生孕周</dt>
                  <dd>{child.is_preterm ? `${child.gestational_weeks ?? '—'} 周（早产）` : '足月'}</dd>
                </div>
                <div><dt>预产期</dt><dd>{child.due_date || '—'}</dd></div>
              </dl>
              <div className="card-actions">
                <button
                  type="button"
                  className="btn btn-small"
                  onClick={() => setChildId(child.id)}
                  disabled={childId === child.id}
                >
                  {childId === child.id ? '当前孩子' : '切换为此孩子'}
                </button>
                <button type="button" className="btn btn-small btn-ghost" onClick={() => openEdit(child)}>
                  编辑
                </button>
                <button type="button" className="btn btn-small btn-danger" onClick={() => void handleRemove(child)}>
                  删除
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      {open && (
        <Modal title={editing ? '编辑档案' : '新增孩子'} onClose={() => setOpen(false)}>
          <form className="form" onSubmit={submit}>
            <label>姓名
              <input required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            </label>
            <label>出生日期
              <input type="date" required value={form.birth_date} onChange={(e) => setForm({ ...form, birth_date: e.target.value })} />
            </label>
            <label>性别
              <select value={form.sex} onChange={(e) => setForm({ ...form, sex: e.target.value as 'M' | 'F' })}>
                <option value="M">男</option>
                <option value="F">女</option>
              </select>
            </label>
            <label className="checkbox-line">
              <input type="checkbox" checked={form.is_preterm} onChange={(e) => setForm({ ...form, is_preterm: e.target.checked })} />
              是否早产
            </label>
            <label>出生孕周
              <input type="number" min={20} max={45} value={form.gestational_weeks ?? ''}
                onChange={(e) => setForm({ ...form, gestational_weeks: e.target.value ? Number(e.target.value) : null })} />
            </label>
            <label>预产期
              <input type="date" value={form.due_date ?? ''} onChange={(e) => setForm({ ...form, due_date: e.target.value || null })} />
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
