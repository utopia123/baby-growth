// 大事记时间线：CRUD、筛选、绑照片/封面（R-11/R-12）
import type React from 'react';
import { useState } from 'react';
import TipCard from '../components/common/TipCard';
import Modal from '../components/common/Modal';
import EmptyState from '../components/common/EmptyState';
import { useChildContext } from '../context/ChildContext';
import { useApi } from '../hooks/useApi';
import { localDateString } from '../api/client';
import { milestonesApi, photosApi } from '../api/endpoints';
import { ANCHORS } from '../types';
import type { Milestone, MilestoneInput, Photo, TipsPayload } from '../types';
import { encyclopediaApi } from '../api/endpoints';

const CATEGORIES = ['里程碑', '成长', '其它'];

function today(): string {
  return localDateString();
}

/** 轻量富文本白名单过滤：只保留基础标签，去掉脚本/事件属性（DESIGN §8 第6条） */
function sanitizeHtml(html: string): string {
  const doc = new DOMParser().parseFromString(html, 'text/html');
  const allowed = new Set(['B', 'STRONG', 'I', 'EM', 'P', 'BR', 'UL', 'OL', 'LI', 'DIV', 'SPAN', 'H3', 'H4']);
  // 只在 body 内部遍历：连 <html>/<body> 一起处理会触发 replaceWith 的多根节点异常
  Array.from(doc.body.querySelectorAll('*')).forEach((element) => {
    if (!allowed.has(element.tagName)) {
      const parent = element.parentNode;
      if (!parent) return;
      while (element.firstChild) parent.insertBefore(element.firstChild, element);
      parent.removeChild(element);
      return;
    }
    Array.from(element.attributes).forEach((attribute) => {
      const name = attribute.name.toLowerCase();
      if (name.startsWith('on') || name === 'style') element.removeAttribute(attribute.name);
    });
  });
  return doc.body.innerHTML;
}

export default function MilestonesPage(): React.ReactElement {
  const { childId } = useChildContext();
  const [category, setCategory] = useState<string>('');
  const [open, setOpen] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<MilestoneInput>({
    child_id: 0,
    title: '',
    category: '里程碑',
    occurred_at: today(),
    description: '',
    photo_ids: [],
    cover_photo_id: null,
  });
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);

  const listState = useApi<Milestone[]>(
    () => milestonesApi.list(childId ?? 0, category || undefined),
    [childId, category],
  );
  const photoState = useApi<Photo[]>(() => photosApi.list(childId ?? 0), [childId]);
  const tipsState = useApi<TipsPayload>(() => encyclopediaApi.tips(), []);

  const openCreate = (): void => {
    setEditingId(null);
    setForm({
      child_id: childId ?? 0,
      title: '',
      category: '里程碑',
      occurred_at: today(),
      description: '',
      photo_ids: [],
      cover_photo_id: null,
    });
    setMessage(null);
    photoState.reload();
    setOpen(true);
  };

  const openEdit = (item: Milestone): void => {
    setEditingId(item.id);
    setForm({
      child_id: item.child_id,
      title: item.title,
      category: item.category,
      occurred_at: item.occurred_at,
      description: item.description ?? '',
      photo_ids: [...item.photo_ids],
      cover_photo_id: item.cover_photo_id,
    });
    setMessage(null);
    photoState.reload();
    setOpen(true);
  };

  const togglePhoto = (photoId: number): void => {
    const ids = form.photo_ids ?? [];
    const next = ids.includes(photoId) ? ids.filter((id) => id !== photoId) : [...ids, photoId];
    setForm({
      ...form,
      photo_ids: next,
      cover_photo_id: next.includes(form.cover_photo_id ?? -1) ? form.cover_photo_id : null,
    });
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      if (editingId !== null) {
        await milestonesApi.update(editingId, form);
      } else {
        await milestonesApi.create(form);
      }
      setOpen(false);
      listState.reload();
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id: number): Promise<void> => {
    if (!window.confirm('删除这条大事记？照片本身会保留。')) return;
    await milestonesApi.remove(id);
    listState.reload();
  };

  if (!childId) {
    return <section className="page"><EmptyState emoji="🐣" message="请先在顶部添加并选择一个孩子。" /></section>;
  }

  const tip = tipsState.data?.milestone;

  return (
    <section className="page">
      <div className="page-header">
        <h1>大事记</h1>
        <button type="button" className="btn btn-primary" onClick={openCreate}>+ 新建大事记</button>
      </div>
      <div className="filter-bar">
        <label>类别
          <select value={category} onChange={(event) => setCategory(event.target.value)}>
            <option value="">全部</option>
            {CATEGORIES.map((item) => <option key={item} value={item}>{item}</option>)}
          </select>
        </label>
      </div>

      <div className="two-column">
        <div>
          {listState.loading && <p className="hint">加载中…</p>}
          {listState.error && <p className="form-error">{listState.error}</p>}
          {listState.data && listState.data.length === 0 && (
            <EmptyState emoji="🎈" message="还没有大事记，记录第一个珍贵瞬间吧。" />
          )}
          <ol className="timeline">
            {(listState.data ?? []).map((item) => {
              const cover = item.photos?.find((photo) => photo.id === item.cover_photo_id);
              return (
                <li key={item.id} className="timeline-item">
                  <div className="timeline-dot" />
                  <div className="card timeline-card">
                    <div className="timeline-head">
                      <div>
                        <h2>{item.title}</h2>
                        <span className="muted">{item.occurred_at} · {item.category}</span>
                      </div>
                      {cover && <img className="cover-thumb" src={cover.thumb_url} alt="封面" />}
                    </div>
                    {item.description && (
                      <div
                        className="rich-text"
                        dangerouslySetInnerHTML={{ __html: sanitizeHtml(item.description) }}
                      />
                    )}
                    {item.photo_ids.length > 0 && (
                      <p className="muted">关联照片 {item.photo_ids.length} 张</p>
                    )}
                    <div className="card-actions">
                      <button type="button" className="btn btn-small btn-ghost" onClick={() => openEdit(item)}>编辑</button>
                      <button type="button" className="btn btn-small btn-danger" onClick={() => void handleDelete(item.id)}>删除</button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ol>
        </div>
        <aside className="side-column">
          <TipCard
            title={tip?.title ?? '里程碑参考'}
            text={tip?.text ?? '里程碑时间存在个体差异，略有早晚不必焦虑。'}
            anchor={tip?.anchor || ANCHORS.milestone}
          />
        </aside>
      </div>

      {open && (
        <Modal title={editingId !== null ? '编辑大事记' : '新建大事记'} onClose={() => setOpen(false)}>
          <form className="form" onSubmit={submit}>
            <label>标题
              <input required value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            </label>
            <label>类别
              <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>
                {CATEGORIES.map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
            </label>
            <label>发生日期
              <input type="date" required value={form.occurred_at}
                onChange={(e) => setForm({ ...form, occurred_at: e.target.value })} />
            </label>
            <label>描述（支持基础 HTML / 纯文本）
              <textarea rows={4} value={form.description ?? ''}
                onChange={(e) => setForm({ ...form, description: e.target.value })} />
            </label>
            <fieldset className="photo-picker">
              <legend>关联照片（点击勾选，再选封面）</legend>
              {photoState.data && photoState.data.length === 0 && <p className="muted">相册暂无照片</p>}
              <div className="photo-grid small">
                {(photoState.data ?? []).map((photo) => {
                  const checked = (form.photo_ids ?? []).includes(photo.id);
                  return (
                    <label key={photo.id} className={`photo-tile ${checked ? 'checked' : ''}`}>
                      <img src={photo.thumb_url} alt="缩略图" />
                      <input type="checkbox" checked={checked} onChange={() => togglePhoto(photo.id)} />
                    </label>
                  );
                })}
              </div>
              <label>封面照片
                <select value={form.cover_photo_id ?? ''}
                  onChange={(e) => setForm({ ...form, cover_photo_id: e.target.value ? Number(e.target.value) : null })}>
                  <option value="">不设封面</option>
                  {(form.photo_ids ?? []).map((id) => (
                    <option key={id} value={id}>照片 #{id}</option>
                  ))}
                </select>
              </label>
            </fieldset>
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
