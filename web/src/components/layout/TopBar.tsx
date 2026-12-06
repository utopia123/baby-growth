// 顶部全局栏：应用名 + 儿童切换器 + 导航 + 设置入口
import type React from 'react';
import { NavLink } from 'react-router-dom';
import ChildSwitcher from './ChildSwitcher';

const NAV_ITEMS = [
  { to: '/growth', label: '成长曲线', icon: '📈' },
  { to: '/milestones', label: '大事记', icon: '🎈' },
  { to: '/photos', label: '相册', icon: '📷' },
  { to: '/recipes', label: '食谱', icon: '🍲' },
  { to: '/encyclopedia', label: '育儿百科', icon: '📖' },
  { to: '/children', label: '档案', icon: '🐣' },
];

export default function TopBar(): React.ReactElement {
  return (
    <header className="topbar">
      <NavLink className="brand" to="/growth">
        <img className="brand-logo" src="/favicon.svg" alt="" />
        成长记录
      </NavLink>
      <ChildSwitcher />
      <nav className="main-nav" aria-label="主导航">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}
          >
            <span aria-hidden="true">{item.icon}</span> {item.label}
          </NavLink>
        ))}
      </nav>
      <NavLink
        to="/settings"
        className={({ isActive }) => (isActive ? 'nav-link active settings-link' : 'nav-link settings-link')}
      >
        ⚙️ 设置
      </NavLink>
    </header>
  );
}
