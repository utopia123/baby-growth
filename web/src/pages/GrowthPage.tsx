// 成长曲线页：录入、指标切换、曲线、记录列表、解读卡（R-08/R-09/R-10）
import type React from 'react';
import { useState } from 'react';
import GrowthChart from '../components/growth/GrowthChart';
import TipCard from '../components/common/TipCard';
import Modal from '../components/common/Modal';
import EmptyState from '../components/common/EmptyState';
import { useChildContext } from '../context/ChildContext';
import { useApi } from '../hooks/useApi';
import { localDateString } from '../api/client';
import { encyclopediaApi, growthApi } from '../api/endpoints';
import { ANCHORS, METRICS } from '../types';
import type { CurveData, GrowthRecord, GrowthRecordInput, MetricKey, TipsPayload } from '../types';

function today(): string {
  return localDateString();
}

const EMPTY_FORM: GrowthRecordInput = {
  child_id: 0,
  measured_at: today(),
  weight_kg: null,
  length_cm: null,
  head_circumference_cm: null,
  notes: null,
};

export default function GrowthPage(): React.ReactElement {
  const { childId, current } = useChildContext();
  const [metric, setMetric] = useState<MetricKey>('weight');
  const [open, setOpen] = useState<boolean>(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [form, setForm] = useState<GrowthRecordInput>(EMPTY_FORM);
  const [saving, setSaving] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);

  const curveState = useApi<CurveData>(
    () => growthApi.curve(childId ?? 0, metric),
    [childId, metric],
  );
  const recordsState = useApi<GrowthRecord[]>(
    () => growthApi.records(childId ?? 0),
    [childId],
  );
  const tipsState = useApi<TipsPayload>(() => encyclopediaApi.tips(), []);

  const metricInfo = METRICS.find((item) => item.key === metric) ?? METRICS[0];
  const tip = tipsState.data?.growth;

  const openCreate = (): void => {
    setEditingId(null);
    setForm({ ...EMPTY_FORM, child_id: childId ?? 0, measured_at: today() });
    setMessage(null);
    setOpen(true);
  };

  const openEdit = (record: GrowthRecord): void => {
    setEditingId(record.id);
    setForm({
      child_id: record.child_id,
      measured_at: record.measured_at,
      weight_kg: record.weight_kg,
      length_cm: record.length_cm,
      head_circumference_cm: record.head_circumference_cm,
      notes: record.notes,
    });
    setMessage(null);
    setOpen(true);
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    setSaving(true);
    setMessage(null);
    try {
      if (editingId !== null) {
        await growthApi.update(editingId, form);
      } else {
        await growthApi.create(form);
      }
      setOpen(false);
      curveState.reload();
      recordsState.reload();
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (record: GrowthRecord): Promise<void> => {
    if (!window.confirm(`删除 ${record.measured_at} 的记录？`)) return;
    await growthApi.remove(record.id);
    curveState.reload();
    recordsState.reload();
  };

  if (!childId) {
    return (
      <section className="page">
        <EmptyState emoji="🐣" message="请先在顶部添加并选择一个孩子。" />
      </section>
    );
  }

  return (
    <section className="page">
      <div className="page-header">
        <h1>成长曲线{current ? ` · ${current.name}` : ''}</h1>
        <div className="header-actions">
          <div className="tabs" role="tablist" aria-label="指标">
            {METRICS.map((item) => (
              <button
                key={item.key}
                type="button"
                role="tab"
                aria-selected={metric === item.key}
                className={metric === item.key ? 'tab active' : 'tab'}
                onClick={() => setMetric(item.key)}
              >
                {item.label}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn-primary" onClick={openCreate}>
            + 新增记录
          </button>
        </div>
      </div>

      <div className="two-column">
        <div className="card chart-card">
          {curveState.loading && <p className="hint">曲线加载中…</p>}
          {curveState.error && <p className="form-error">{curveState.error}</p>}
          {curveState.data && (
            <GrowthChart data={curveState.data} unit={metricInfo.unit} />
          )}
          <p className="chart-note">P3 / P50 / P97 为 WHO 参考带；早产儿按矫正月龄定位（截点 24 月）。</p>
        </div>
        <aside className="side-column">
          {tip ? (
            <TipCard title={tip.title} text={tip.text} anchor={tip.anchor || ANCHORS.growth} />
          ) : (
            <TipCard
              title="生长曲线解读"
              text="WHO 百分位参考带用于观察趋势，不能替代医生面诊。"
              anchor={ANCHORS.growth}
            />
          )}
        </aside>
      </div>

      <div className="card table-card">
        <h2>记录列表</h2>
        {recordsState.loading && <p className="hint">加载中…</p>}
        {recordsState.data && recordsState.data.length === 0 && (
          <EmptyState emoji="📈" message="还没有生长记录，点「新增记录」开始吧。" />
        )}
        {recordsState.data && recordsState.data.length > 0 && (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>日期</th><th>体重(kg)</th><th>身长(cm)</th><th>头围(cm)</th>
                  <th>矫正月龄</th><th>备注</th><th>操作</th>
                </tr>
              </thead>
              <tbody>
                {recordsState.data.map((record) => (
                  <tr key={record.id}>
                    <td>{record.measured_at}</td>
                    <td>{record.weight_kg ?? '—'}</td>
                    <td>{record.length_cm ?? '—'}</td>
                    <td>{record.head_circumference_cm ?? '—'}</td>
                    <td>{record.corrected_age_months.toFixed(1)}</td>
                    <td className="notes-cell">{record.notes || '—'}</td>
                    <td>
                      <button type="button" className="btn btn-small btn-ghost" onClick={() => openEdit(record)}>编辑</button>
                      <button type="button" className="btn btn-small btn-danger" onClick={() => void handleDelete(record)}>删除</button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {open && (
        <Modal title={editingId !== null ? '编辑记录' : '新增记录'} onClose={() => setOpen(false)}>
          <form className="form" onSubmit={submit}>
            <label>测量日期
              <input type="date" required value={form.measured_at}
                onChange={(e) => setForm({ ...form, measured_at: e.target.value })} />
            </label>
            <label>体重 (kg)
              <input type="number" step="0.01" min="0" value={form.weight_kg ?? ''}
                onChange={(e) => setForm({ ...form, weight_kg: e.target.value ? Number(e.target.value) : null })} />
            </label>
            <label>身长 (cm)
              <input type="number" step="0.1" min="0" value={form.length_cm ?? ''}
                onChange={(e) => setForm({ ...form, length_cm: e.target.value ? Number(e.target.value) : null })} />
            </label>
            <label>头围 (cm)
              <input type="number" step="0.1" min="0" value={form.head_circumference_cm ?? ''}
                onChange={(e) => setForm({ ...form, head_circumference_cm: e.target.value ? Number(e.target.value) : null })} />
            </label>
            <label>备注
              <textarea rows={3} value={form.notes ?? ''}
                onChange={(e) => setForm({ ...form, notes: e.target.value })} />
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
