// 百科阅读：章节导航、current.html 内嵌、FTS 搜索高亮、版本显示（R-19~R-22）
import type React from 'react';
import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import EmptyState from '../components/common/EmptyState';
import Disclaimer from '../components/common/Disclaimer';
import { useApi } from '../hooks/useApi';
import { encyclopediaApi } from '../api/endpoints';
import { SOURCE_TEXT } from '../types';
import type { EncyclopediaVersion, SearchResult } from '../types';

/** 约定锚点的中文名；后端章节只有 id 时兜底用 */
const ANCHOR_LABELS: Record<string, string> = {
  glossary: '术语表',
  decisions: '决策表',
  quickref: '速查表',
};

/** 把 ch01 / sec03 / glossary 变成「第1章 / 第3节 / 术语表」 */
function anchorLabel(anchor: string): string {
  const chapter = /^ch(\d+)$/.exec(anchor);
  if (chapter) return `第${Number(chapter[1])}章`;
  const section = /^sec(\d+)$/.exec(anchor);
  if (section) return `第${Number(section[1])}节`;
  return ANCHOR_LABELS[anchor] ?? '';
}

/** 导航文案：章节号用中文，标题取百科自身的 h2 文本 */
function chapterText(chapter: { anchor: string; title: string }): string {
  const head = anchorLabel(chapter.anchor);
  const raw = chapter.title?.trim() ?? '';
  // 标题里的补充说明（如「（出生~28天）」）在窄栏里会把行撑成三行，导航只留主标题
  const title = raw.replace(/[（(][^）)]*[）)]\s*$/, '').trim();
  if (!title) return head || chapter.anchor;
  if (head && title.includes(head)) return title;
  return head ? `${head} ${title}` : title;
}

const CHAPTERS: ReadonlyArray<readonly [string, string]> = [
  ['ch01', '新生儿护理'],
  ['ch02', '喂养与营养'],
  ['ch03', '睡眠与安抚'],
  ['ch04', '生长与发育'],
  ['ch05', '辅食添加'],
  ['ch06', '疫苗与免疫'],
  ['ch07', '常见不适'],
  ['ch08', '发热与用药'],
  ['ch09', '皮肤与过敏'],
  ['ch10', '呼吸与消化'],
  ['ch11', '安全与急救'],
  ['ch12', '口腔与牙齿'],
  ['ch13', '视力与听力'],
  ['ch14', '情绪与行为'],
  ['ch15', '亲子互动'],
  ['ch16', '就诊决策'],
  ['glossary', '术语表'],
  ['decisions', '决策表'],
  ['quickref', '速查表'],
];

/** 仅保留后端生成的 <mark> 高亮标签，其余标签一律脱去 */
function sanitizeSnippet(snippet: string): string {
  const doc = new DOMParser().parseFromString(snippet, 'text/html');
  doc.querySelectorAll('*').forEach((element) => {
    if (element.tagName !== 'MARK') {
      element.replaceWith(...Array.from(element.childNodes));
    }
  });
  return doc.body.innerHTML;
}

export default function EncyclopediaPage(): React.ReactElement {
  const location = useLocation();
  const [frameHash, setFrameHash] = useState<string>(location.hash.replace(/^#/, ''));
  const [query, setQuery] = useState<string>('');
  const [submitted, setSubmitted] = useState<string>('');

  const versionState = useApi<EncyclopediaVersion>(() => encyclopediaApi.version(), []);
  const chaptersState = useApi<Array<{ anchor: string; title: string }>>(
    () => encyclopediaApi.chapters(),
    [],
  );
  const searchState = useApi<SearchResult>(
    () => encyclopediaApi.search(submitted, 20),
    [submitted],
  );

  useEffect(() => {
    const hash = location.hash.replace(/^#/, '');
    if (hash) setFrameHash(hash);
  }, [location.hash]);

  const jump = (anchor: string): void => {
    setFrameHash(anchor);
  };

  const frameSrc = `${encyclopediaApi.contentUrl()}${frameHash ? `#${frameHash}` : ''}`;
  const version = versionState.data?.version;

  return (
    <section className="page">
      <div className="page-header">
        <h1>育儿百科</h1>
        <div className="header-actions">
          <form
            className="search-form"
            onSubmit={(event) => {
              event.preventDefault();
              setSubmitted(query.trim());
            }}
          >
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="搜索，例如：辅食"
              aria-label="百科搜索"
            />
            <button type="submit" className="btn btn-primary">搜索</button>
          </form>
          <span className="badge">版本 {version || '未导入'}</span>
        </div>
      </div>

      {submitted && (
        <div className="card search-results">
          <h2>「{submitted}」的搜索结果（共 {searchState.data?.total ?? 0} 条）</h2>
          {searchState.loading && <p className="hint">搜索中…</p>}
          {searchState.data && searchState.data.hits.length === 0 && (
            <EmptyState emoji="🔍" message="没有命中，试试更短的关键词。" />
          )}
          <ul className="search-hits">
            {(searchState.data?.hits ?? []).map((hit, index) => (
              <li key={`${hit.chapter}-${hit.anchor}-${index}`}>
                <button type="button" className="link-item" onClick={() => jump(hit.anchor)}>
                  <strong>{hit.title || hit.chapter}</strong>
                  <span
                    className="snippet"
                    dangerouslySetInnerHTML={{ __html: sanitizeSnippet(hit.snippet) }}
                  />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="encyc-layout">
        <nav className="card chapter-nav" aria-label="章节导航">
          <h2>章节导航</h2>
          {(chaptersState.data && chaptersState.data.length > 0
            ? chaptersState.data.map((item) => ({ anchor: item.anchor, label: chapterText(item) }))
            : CHAPTERS.map(([anchor, label]) => ({ anchor, label: chapterText({ anchor, title: label }) }))
          ).map(({ anchor, label }) => (
            <a
              key={anchor}
              href={frameSrc.replace(/#.*$/, '') + `#${anchor}`}
              onClick={(event) => {
                event.preventDefault();
                jump(anchor);
              }}
              className={frameHash === anchor ? 'active' : ''}
            >
              {label}
            </a>
          ))}
        </nav>
        <div className="card">
          {version ? (
            <>
              <iframe
                className="encyc-frame"
                src={frameSrc}
                title="育儿百科正文"
                sandbox="allow-scripts"
                referrerPolicy="no-referrer"
              />
              <p className="muted">{SOURCE_TEXT} · 当前版本 {version}</p>
            </>
          ) : (
            <EmptyState emoji="📚" message="百科尚未导入。请先在「设置」页导入从资料库导出的人工 HTML 文件。" />
          )}
          <Disclaimer />
        </div>
      </div>
    </section>
  );
}
