import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Outlet, RouterProvider, ScrollRestoration, createBrowserRouter } from 'react-router'

// 先注册 Tailwind 层叠顺序，避免页面样式先声明 utilities 导致基础重置覆盖按钮和布局。
import './styles/index.css'
import { Loading, NotFound, Page } from './components/Page'
import './i18n'
import { HomePage } from './pages/home/HomePage'
import { ChooseTeamPage } from './pages/match/ChooseTeamPage'
import { ProgressPage } from './pages/match/ProgressPage'
import { UploadPage } from './pages/upload/UploadPage'

function Root() {
  return (
    <>
      <Outlet />
      <ScrollRestoration />
    </>
  )
}

// 地址的写法和 lib/routes.ts 对应。
const router = createBrowserRouter([
  {
    element: <Root />,
    hydrateFallbackElement: <Page><Loading /></Page>,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/upload', element: <UploadPage /> },
      { path: '/matches/:id', element: <ChooseTeamPage /> },
      { path: '/matches/:id/progress', element: <ProgressPage /> },
      { path: '/matches/:id/:team/progress', element: <ProgressPage /> },
      {
        path: '/matches/:id/:team',
        lazy: async () => ({ Component: (await import('./pages/report/ReportPage')).ReportPage }),
        children: [
          { index: true, lazy: async () => ({ Component: (await import('./pages/report/OverviewTab')).OverviewTab }) },
          { path: 'economy', lazy: async () => ({ Component: (await import('./pages/report/EconomyTab')).EconomyTab }) },
          // 地图由 ReportPage 保持挂载，便于点选手后返回继续比较。
          { path: 'positions', element: <></> },
          { path: 'players', lazy: async () => ({ Component: (await import('./pages/report/PlayersTab')).PlayersTab }) },
        ],
      },
      { path: '*', element: <NotFound /> },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
