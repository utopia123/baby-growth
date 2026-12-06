// 顶层错误边界：单个页面渲染出错时给出可读提示，而不是整页空白
import React from 'react';

interface ErrorBoundaryState {
  message: string | null;
}

export default class ErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = { message: null };
  }

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return { message: error.message || String(error) };
  }

  render(): React.ReactNode {
    if (this.state.message === null) return this.props.children;
    return (
      <div className="card" style={{ margin: '24px auto', maxWidth: 720 }}>
        <h2>这个页面出了点问题</h2>
        <p className="muted">可以先刷新页面；如果一直这样，把下面这行信息发给我。</p>
        <pre
          style={{
            whiteSpace: 'pre-wrap',
            background: '#fff6ea',
            border: '2px solid #f2e3d3',
            borderRadius: 12,
            padding: 12,
            fontSize: 13,
          }}
        >
          {this.state.message}
        </pre>
        <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>
          刷新页面
        </button>
      </div>
    );
  }
}
