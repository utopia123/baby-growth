// 空状态占位：大表情 + 一句话 + 可选操作
import type React from 'react';

export default function EmptyState(props: {
  message: string;
  emoji?: string;
  action?: React.ReactNode;
}): React.ReactElement {
  return (
    <div className="empty-state">
      <span className="empty-state-emoji" aria-hidden="true">{props.emoji ?? '🌱'}</span>
      <p>{props.message}</p>
      {props.action}
    </div>
  );
}
