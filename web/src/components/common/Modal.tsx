// 通用弹窗：渲染到 body，避免被父级 backdrop-filter / transform 限制定位
import type React from 'react';
import { createPortal } from 'react-dom';

interface ModalProps {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}

export default function Modal(props: ModalProps): React.ReactElement {
  return createPortal(
    <div className="modal-backdrop" onClick={props.onClose}>
      <div
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-label={props.title}
        onClick={(event) => event.stopPropagation()}
      >
        <div className="modal-header">
          <h2>{props.title}</h2>
          <button type="button" className="btn-icon" onClick={props.onClose} aria-label="关闭">
            ×
          </button>
        </div>
        <div className="modal-body">{props.children}</div>
      </div>
    </div>,
    document.body,
  );
}
