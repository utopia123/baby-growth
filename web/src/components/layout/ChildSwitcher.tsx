// 儿童切换器 + 档案编辑入口（R-05/R-06）
import type React from 'react';
import { useState } from 'react';
import { useChildContext } from '../../context/ChildContext';
import type { ChildInput } from '../../types';
import Modal from '../common/Modal';

const EMPTY_FORM: ChildInput = {
  name: '',
  birth_date: '',
  sex: 'M',
  is_preterm: false,
  gestational_weeks: null,
  due_date: null,
};

export default function ChildSwitcher(): React.ReactElement {
  const { children, childId, current, setChildId, create, update } = useChildContext();
  const [open, setOpen] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<ChildInput>(EMPTY_FORM);
  const [saving, setSaving] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const openNew = (): void => {
    setEditingId(null);
    setForm({ ...EMPTY_FORM });
    setError(null);
    setOpen(true);
  };

  const openEdit = (): void => {
    if (!current) return;
    setEditingId(current.id);
    setForm({
      name: current.name,
      birth_date: current.birth_date,
      sex: current.sex,
      is_preterm: current.is_preterm,
      gestational_weeks: current.gestational_weeks,
      due_date: current.due_date,
    });
    setError(null);
    setOpen(true);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      if (editingId !== null) {
        await update(editingId, form);
      } else {
        await create(form);
      }
      setOpen(false);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="child-switcher">
      <select
        aria-label="切换孩子"
        value={childId ?? ''}
        onChange={(event) => setChildId(event.target.value ? Number(event.target.value) : null)}
      >
        <option value="">未选择孩子</option>
        {children.map((child) => (
          <option key={child.id} value={child.id}>
            {child.name}
          </option>
        ))}
      </select>
      <button type="button" className="btn btn-small" onClick={openNew}>
        + 添加孩子
      </button>
      {current && (
        <button type="button" className="btn btn-small btn-ghost" onClick={openEdit}>
          编辑档案
        </button>
      )}

      {open && (
        <Modal title={editingId !== null ? '编辑档案' : '添加孩子'} onClose={() => setOpen(false)}>
          <form className="form" onSubmit={submit}>
            <label>
              姓名
              <input
                required
                value={form.name}
                onChange={(event) => setForm({ ...form, name: event.target.value })}
              />
            </label>
            <label>
              出生日期
              <input
                type="date"
                required
                value={form.birth_date}
                onChange={(event) => setForm({ ...form, birth_date: event.target.value })}
              />
            </label>
            <label>
              性别
              <select
                value={form.sex}
                onChange={(event) =>
                  setForm({ ...form, sex: event.target.value as 'M' | 'F' })
                }
              >
                <option value="M">男</option>
                <option value="F">女</option>
              </select>
            </label>
            <label className="checkbox-line">
              <input
                type="checkbox"
                checked={form.is_preterm}
                onChange={(event) => setForm({ ...form, is_preterm: event.target.checked })}
              />
              是否早产
            </label>
            <label>
              出生孕周（早产儿填写，如 32）
              <input
                type="number"
                min={20}
                max={45}
                value={form.gestational_weeks ?? ''}
                onChange={(event) =>
                  setForm({
                    ...form,
                    gestational_weeks: event.target.value ? Number(event.target.value) : null,
                  })
                }
              />
            </label>
            <label>
              预产期（可选，用于矫正月龄）
              <input
                type="date"
                value={form.due_date ?? ''}
                onChange={(event) => setForm({ ...form, due_date: event.target.value || null })}
              />
            </label>
            {error && <p className="form-error">{error}</p>}
            <div className="form-actions">
              <button type="button" className="btn btn-ghost" onClick={() => setOpen(false)}>
                取消
              </button>
              <button type="submit" className="btn btn-primary" disabled={saving}>
                {saving ? '保存中…' : '保存'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  );
}
