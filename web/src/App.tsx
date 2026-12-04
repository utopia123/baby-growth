// 路由表 + 全局布局 + 儿童上下文 Provider + 免责声明常驻
import type React from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import { ChildProvider } from './context/ChildContext';
import TopBar from './components/layout/TopBar';
import Disclaimer from './components/common/Disclaimer';
import ChildrenPage from './pages/ChildrenPage';
import GrowthPage from './pages/GrowthPage';
import MilestonesPage from './pages/MilestonesPage';
import PhotosPage from './pages/PhotosPage';
import RecipesPage from './pages/RecipesPage';
import EncyclopediaPage from './pages/EncyclopediaPage';
import SettingsPage from './pages/SettingsPage';

export default function App(): React.ReactElement {
  return (
    <ChildProvider>
      <div className="app-shell">
        <TopBar />
        <main className="main-content">
          <Routes>
            <Route path="/" element={<Navigate to="/growth" replace />} />
            <Route path="/children" element={<ChildrenPage />} />
            <Route path="/growth" element={<GrowthPage />} />
            <Route path="/milestones" element={<MilestonesPage />} />
            <Route path="/photos" element={<PhotosPage />} />
            <Route path="/recipes" element={<RecipesPage />} />
            <Route path="/encyclopedia" element={<EncyclopediaPage />} />
            <Route path="/settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/growth" replace />} />
          </Routes>
        </main>
        <footer className="app-footer">
          <Disclaimer />
        </footer>
      </div>
    </ChildProvider>
  );
}
