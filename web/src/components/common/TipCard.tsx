// 百科联动提示卡 + current.html#anchor 深链（R-10/R-18/R-28）
import type React from 'react';
import { Link } from 'react-router-dom';
import Disclaimer from './Disclaimer';

interface TipCardProps {
  title: string;
  text: string;
  anchor: string;
}

export default function TipCard(props: TipCardProps): React.ReactElement {
  const { title, text, anchor } = props;
  return (
    <section className="tip-card">
      <h3 className="tip-card-title">{title}</h3>
      <p className="tip-card-text">{text}</p>
      <Link className="deep-link" to={`/encyclopedia#${anchor}`}>
        查看百科原文 →
      </Link>
      <Disclaimer showSource={false} />
    </section>
  );
}
