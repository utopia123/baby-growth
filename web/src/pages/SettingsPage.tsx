// 设置 / 备份：手动快照、校验状态、目录、百科导入/回滚、GPS 清除（R-21/R-23/R-24）
import type React from 'react';
import { useState } from 'react';
import { useApi } from '../hooks/useApi';
import { backupApi, encyclopediaApi, photosApi } from '../api/endpoints';
import { getPassword, setPassword } from '../api/client';
import type { BackupStatus, EncyclopediaVersion, ImportResult, Snapshot, SnapshotItem } from '../types';

export default function SettingsPage(): React.ReactElement {
  const [busy, setBusy] = useState<boolean>(false);
  const [message, setMessage] = useState<string | null>(null);
  const [passwordInput, setPasswordInput] = useState<string>(getPassword());
  const [importPath, setImportPath] = useState<string>('');

  const statusState = useApi<BackupStatus>(() => backupApi.status(), []);
  const snapshotsState = useApi<SnapshotItem[]>(() => backupApi.snapshots(), []);
  const versionState = useApi<EncyclopediaVersion>(() => encyclopediaApi.version(), []);

  const runAction = async (action: () => Promise<unknown>, success: string): Promise<void> => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setMessage(success);
      statusState.reload();
      snapshotsState.reload();
      versionState.reload();
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  };

  const handleSnapshot = async (): Promise<void> => {
    await runAction(async () => {
      const result: Snapshot = await backupApi.snapshot();
      setMessage(
        `快照完成：${result.file} · integrity_check=${result.integrity} · manifest ✓`,
      );
    }, '');
  };

  const handleRestore = async (file: string, date: string): Promise<void> => {
    const confirmed = window.confirm(
      `确定用 ${date} 的快照覆盖当前数据吗？\n\n` +
        '当前数据库会另存为 .before-restore，但恢复后容器会自动重启，页面会短暂断开。',
    );
    if (!confirmed) return;
    setBusy(true);
    setMessage('正在恢复，容器重启后会自动刷新…');
    try {
      const result = await backupApi.restore(file);
      setMessage(`已恢复 ${result.file}，容器重启中…`);
      // 容器会退出并由 restart 策略拉起：轮询健康检查，通了就刷新页面
      const timer = window.setInterval(async () => {
        try {
          const response = await fetch('/healthz');
          if (response.ok) {
            window.clearInterval(timer);
            window.location.reload();
          }
        } catch {
          /* 容器还没起来，继续等 */
        }
      }, 1500);
      window.setTimeout(() => window.clearInterval(timer), 60000);
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : String(reason));
      setBusy(false);
    }
  };

  const handleImportFile = async (event: React.ChangeEvent<HTMLInputElement>): Promise<void> => {
    const file = event.target.files?.[0];
    if (!file) return;
    await runAction(async () => {
      const result: ImportResult = await encyclopediaApi.importFile(file);
      setMessage(
        `百科导入完成：${result.version}，${result.chapter_count} 章，冒烟 ${result.smoke_test}`,
      );
    }, '');
    event.target.value = '';
  };

  const handleImportPath = async (): Promise<void> => {
    if (!importPath.trim()) {
      setMessage('请填写 incoming/ 目录下的 HTML 文件名');
      return;
    }
    await runAction(async () => {
      const result: ImportResult = await encyclopediaApi.importHtml(importPath.trim());
      setMessage(`百科导入完成：${result.version}，冒烟 ${result.smoke_test}`);
    }, '');
  };

  const status = statusState.data;
  const version = versionState.data;

  return (
    <section className="page">
      <div className="page-header"><h1>设置</h1></div>
      {message && <p className="hint message">{message}</p>}

      <div className="card settings-section">
        <h2>备份</h2>
        <p>
          最近快照：{status?.last_snapshot ?? '尚无'} · 状态：
          {status?.last_integrity ? `✓ integrity_check=${status.last_integrity}` : '未校验'}
        </p>
        <div className="settings-row">
          <button type="button" className="btn btn-primary" onClick={() => void handleSnapshot()} disabled={busy}>
            立即创建快照
          </button>
          <span>校验清单：manifest.sha256 {status?.manifest_ok ? '✓' : '—'}</span>
        </div>
        <p className="muted">
          保留：日 {status?.retention?.daily ?? 7} / 周 {status?.retention?.weekly ?? 4} / 月{' '}
          {status?.retention?.monthly ?? 12} · 定时：compose 里设 BACKUP_CRON_ENABLED=true 后每天 03:00 自动执行
        </p>
        <p className="muted">备份目录：{status?.data_root ? `${status.data_root}/backups` : 'backups/'}</p>
        <ul className="dir-list">
          <li>db/daily：{status?.dirs?.daily ? '✓' : '—'}　db/weekly：{status?.dirs?.weekly ? '✓' : '—'}　db/monthly：{status?.dirs?.monthly ? '✓' : '—'}</li>
          <li>assets：{status?.dirs?.assets ? '✓' : '—'}　manifest：{status?.dirs?.manifest ? '✓' : '—'}　exports：就绪</li>
        </ul>
        {snapshotsState.data && snapshotsState.data.length > 0 && (
          <ul className="snapshot-list">
            {snapshotsState.data.slice(0, 8).map((item) => (
              <li key={item.file}>
                <span className="snapshot-name">
                  {item.date}　<span className="muted">{item.type} · {(item.size / 1024).toFixed(0)} KB · {item.integrity}</span>
                </span>
                <button
                  type="button"
                  className="btn btn-small"
                  disabled={busy}
                  onClick={() => void handleRestore(item.file, item.date)}
                >
                  恢复
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="card settings-section">
        <h2>百科</h2>
        <p>
          当前版本：{version?.version || '未导入'} · 导入时间：{version?.imported_at ?? '—'} ·
          来源：{version?.source_url || 'AAP + 崔玉涛 综合'}
        </p>
        <div className="settings-row">
          <label className="btn btn-primary upload-button">
            导入新版本 HTML
            <input type="file" accept=".html,text/html" onChange={(event) => void handleImportFile(event)} hidden />
          </label>
          <input
            value={importPath}
            onChange={(event) => setImportPath(event.target.value)}
            placeholder="或填写 incoming/ 下的文件名"
            style={{ maxWidth: 260 }}
          />
          <button type="button" className="btn" onClick={() => void handleImportPath()} disabled={busy}>按路径导入</button>
          <button
            type="button"
            className="btn btn-ghost"
            disabled={busy || !version?.version}
            onClick={() => void runAction(async () => {
              const result = await encyclopediaApi.rollback();
              setMessage(`已回滚到版本 ${result.version}`);
            }, '')}
          >
            回滚上一版本
          </button>
        </div>
      </div>

      <div className="card settings-section">
        <h2>维护与安全</h2>
        <div className="settings-row">
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => void runAction(async () => {
              const result = await photosApi.purgeGps();
              setMessage(`GPS 清除完成：实际改写 ${result.processed} 张原图`);
            }, '')}
          >
            一键清除所有原图 GPS
          </button>
          <span>数据导出 JSON/CSV：未启用(P2)</span>
        </div>
        <p className="muted">安全：仅内网绑定 ✓　口令：{getPassword() ? '客户端已配置' : '客户端未配置（服务端可为空=关闭）'}</p>
        <div className="settings-row">
          <label style={{ maxWidth: 280 }}>
            访问口令（留空清除本地记录）
            <input type="password" value={passwordInput} onChange={(event) => setPasswordInput(event.target.value)} />
          </label>
          <button type="button" className="btn" onClick={() => {
            setPassword(passwordInput);
            setMessage(passwordInput ? '口令已保存到本地浏览器。' : '已清除本地口令。');
          }}>保存口令</button>
        </div>
      </div>

    </section>
  );
}
