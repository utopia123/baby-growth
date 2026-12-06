// 相册：上传、缩略图浏览、筛选、详情/下载原图、回收站（R-13~R-16）
import type React from 'react';
import { useState } from 'react';
import Modal from '../components/common/Modal';
import EmptyState from '../components/common/EmptyState';
import { useChildContext } from '../context/ChildContext';
import { useApi } from '../hooks/useApi';
import { photosApi } from '../api/endpoints';
import type { Photo } from '../types';

export default function PhotosPage(): React.ReactElement {
  const { children, childId } = useChildContext();
  const [view, setView] = useState<'album' | 'trash'>('album');
  const [filterChild, setFilterChild] = useState<string>('');
  const [month, setMonth] = useState<string>('');
  const [uploadChild, setUploadChild] = useState<string>('');
  const [selected, setSelected] = useState<Photo | null>(null);
  const [busy, setBusy] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);

  const activeChild = filterChild ? Number(filterChild) : childId;
  const dateFrom = month ? `${month}-01` : undefined;
  const dateTo = month ? `${month}-31` : undefined;

  const albumState = useApi<Photo[]>(
    () => photosApi.list(activeChild ?? null, dateFrom, dateTo),
    [view, activeChild, month],
  );
  const trashState = useApi<Photo[]>(() => photosApi.trash(), [view]);

  const refresh = (): void => {
    albumState.reload();
    trashState.reload();
  };

  const handleUpload = async (event: React.ChangeEvent<HTMLInputElement>): Promise<void> => {
    const file = event.target.files?.[0];
    if (!file) return;
    setBusy(true);
    setMessage(null);
    try {
      const result = await photosApi.upload(
        file,
        uploadChild ? Number(uploadChild) : childId,
      );
      setMessage(result.reused ? '相同文件已存在，直接复用未重复存储。' : '上传成功，已生成缩略图并剥离 GPS。');
      refresh();
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
      event.target.value = '';
    }
  };

  const handleDelete = async (photo: Photo): Promise<void> => {
    if (!window.confirm('删除后照片进入回收站，文件不会立即销毁。确定删除？')) return;
    await photosApi.remove(photo.id);
    setSelected(null);
    refresh();
  };

  const handleRestore = async (photo: Photo): Promise<void> => {
    await photosApi.restore(photo.id);
    refresh();
  };

  const handlePurgeGps = async (): Promise<void> => {
    if (!window.confirm('对全部原图执行一次 GPS 清除？')) return;
    setBusy(true);
    try {
      const result = await photosApi.purgeGps();
      setMessage(`已完成：实际改写 ${result.processed} 张原图。`);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const photos = view === 'album' ? (albumState.data ?? []) : (trashState.data ?? []);
  const loading = view === 'album' ? albumState.loading : trashState.loading;

  return (
    <section className="page">
      <div className="page-header">
        <h1>相册</h1>
        <div className="header-actions">
          <label className="inline-label">
            归属
            <select value={uploadChild} onChange={(event) => setUploadChild(event.target.value)}>
              <option value="">当前孩子</option>
              {children.map((child) => (
                <option key={child.id} value={child.id}>{child.name}</option>
              ))}
            </select>
          </label>
          <label className={`btn btn-primary upload-button ${busy ? 'disabled' : ''}`}>
            {busy ? '处理中…' : '上传照片'}
            <input type="file" accept="image/*" onChange={(event) => void handleUpload(event)} disabled={busy} hidden />
          </label>
          <button type="button" className="btn btn-ghost" onClick={() => void handlePurgeGps()} disabled={busy}>
            清除全部 GPS
          </button>
        </div>
      </div>

      <div className="filter-bar">
        <div className="tabs">
          <button type="button" className={view === 'album' ? 'tab active' : 'tab'} onClick={() => setView('album')}>按时间</button>
          <button type="button" className={view === 'trash' ? 'tab active' : 'tab'} onClick={() => setView('trash')}>回收站</button>
        </div>
        <label>孩子
          <select value={filterChild} onChange={(event) => setFilterChild(event.target.value)}>
            <option value="">全部 / 当前</option>
            {children.map((child) => (
              <option key={child.id} value={child.id}>{child.name}</option>
            ))}
          </select>
        </label>
        <label>月份
          <input type="month" value={month} onChange={(event) => setMonth(event.target.value)} />
        </label>
      </div>

      {message && <p className="hint message">{message}</p>}
      {loading && <p className="hint">加载中…</p>}
      {!loading && photos.length === 0 && (
        <EmptyState emoji="📷" message={view === 'trash' ? '回收站是空的。' : '还没有照片，上传第一张吧。'} />
      )}

      <div className="photo-grid">
        {photos.map((photo) => (
          <button key={photo.id} type="button" className="photo-tile" onClick={() => setSelected(photo)}>
            <img src={photo.thumb_url} alt={photo.taken_at ?? '照片'} loading="lazy" />
            <span className="photo-date">{(photo.taken_at ?? '').slice(0, 10)}</span>
          </button>
        ))}
      </div>

      {selected && (
        <Modal title="照片详情" onClose={() => setSelected(null)}>
          <div className="photo-detail">
            <img src={selected.thumb_url} alt="照片缩略图" />
            <dl className="kv-list">
              <div><dt>拍摄时间</dt><dd>{selected.taken_at ?? '—'}</dd></div>
              <div>
                <dt>归属</dt>
                <dd>{children.find((child) => child.id === selected.child_id)?.name ?? '未归属'}</dd>
              </div>
              <div><dt>GPS 已剥离</dt><dd>{selected.gps_stripped ? '是' : '否'}</dd></div>
              <div>
                <dt>关联</dt>
                <dd>
                  {(selected.links ?? []).length === 0
                    ? '无'
                    : (selected.links ?? []).map((link) => `${link.entity_type}#${link.entity_id}`).join('、')}
                </dd>
              </div>
            </dl>
            <div className="card-actions">
              <a className="btn btn-small" href={photosApi.originalUrl(selected.id)} target="_blank" rel="noreferrer">
                下载原图
              </a>
              {view === 'trash' ? (
                <button type="button" className="btn btn-small btn-primary" onClick={() => void handleRestore(selected)}>
                  恢复
                </button>
              ) : (
                <button type="button" className="btn btn-small btn-danger" onClick={() => void handleDelete(selected)}>
                  删除
                </button>
              )}
            </div>
          </div>
        </Modal>
      )}
    </section>
  );
}
