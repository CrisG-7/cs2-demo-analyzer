import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import './i18n'
import { HomePage } from './pages/home/HomePage'
import './styles/index.css'

// 0.1.0 只有首页，访问其他网址时回到首页。
if (window.location.pathname !== '/') {
  window.history.replaceState(null, '', '/')
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <HomePage />
  </StrictMode>,
)
