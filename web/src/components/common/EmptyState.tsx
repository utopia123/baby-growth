// 空状态占位
import type React from 'react';

export default function EmptyState(props: {
  message: string;
  action?: React.ReactNode;
}): React.ReactElement {
  return (
    <div className="empty-state">
      <p>{props.message}</p>
      {props.action}
    </div>
  );
}
