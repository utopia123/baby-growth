// 常驻医疗免责声明条（R-22，文案来自全局常量，禁止改写）
import type React from 'react';
import { DISCLAIMER, SOURCE_TEXT } from '../../types';

export default function Disclaimer(props: { showSource?: boolean }): React.ReactElement {
  const showSource = props.showSource ?? true;
  return (
    <div className="disclaimer">
      <span className="disclaimer-main">{DISCLAIMER}</span>
      {showSource && <span className="disclaimer-source">{SOURCE_TEXT}</span>}
    </div>
  );
}
