import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Button, buttonVariants } from '@/components/ui/button'
import { UPLOAD } from '@/lib/routes'
import { cn } from '@/lib/utils'

import { TopNav } from './TopNav'

// 介绍页以外的页面外壳：顶部导航加内容区。
export function Page({ className, children }: { className?: string; children: ReactNode }) {
  return (
    <div className="min-h-screen">
      <TopNav />
      <main className={cn('page-container flex flex-col gap-6 pt-6 pb-10 md:pt-10 md:pb-16', className)}>{children}</main>
    </div>
  )
}

export function PageTitle({ children }: { children: ReactNode }) {
  return <h1 className="font-cjk text-section leading-[1.2] font-semibold md:text-summary">{children}</h1>
}

export function NotFound() {
  const { t } = useTranslation()
  return (
    <Page>
      <PageTitle>{t('notFound.title')}</PageTitle>
      <div>
        <Link to={UPLOAD} className={buttonVariants({ variant: 'primary' })}>
          {t('notFound.back')}
        </Link>
      </div>
    </Page>
  )
}

export function Loading() {
  const { t } = useTranslation()
  return (
    <p role="status" className="text-text-2">
      {t('common.loading')}
    </p>
  )
}

export function LoadFailed({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex flex-wrap items-center gap-4">
      <p role="alert" className="text-danger">
        {t('common.loadFailed')}
      </p>
      <Button variant="secondary" onClick={onRetry}>
        {t('common.retry')}
      </Button>
    </div>
  )
}
