import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { Outlet, RouterProvider, ScrollRestoration, createBrowserRouter } from 'react-router'

import { NotFound } from './components/Page'
import './i18n'
import { HomePage } from './pages/home/HomePage'
import { ChooseTeamPage } from './pages/match/ChooseTeamPage'
import { ProgressPage } from './pages/match/ProgressPage'
import { EconomyTab } from './pages/report/EconomyTab'
import { OverviewTab } from './pages/report/OverviewTab'
import { ReportPage } from './pages/report/ReportPage'
import { UploadPage } from './pages/upload/UploadPage'
import './styles/index.css'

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
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/upload', element: <UploadPage /> },
      { path: '/matches/:id', element: <ChooseTeamPage /> },
      { path: '/matches/:id/progress', element: <ProgressPage /> },
      { path: '/matches/:id/:team/progress', element: <ProgressPage /> },
      {
        path: '/matches/:id/:team',
        element: <ReportPage />,
        children: [
          { index: true, element: <OverviewTab /> },
          { path: 'economy', element: <EconomyTab /> },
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
