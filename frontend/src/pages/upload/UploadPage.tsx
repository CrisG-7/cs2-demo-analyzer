import { useTranslation } from 'react-i18next'

import { Page, PageTitle } from '@/components/Page'

import { RecentAnalyses } from './RecentAnalyses'
import { UploadZone } from './UploadZone'

export function UploadPage() {
  const { t } = useTranslation()
  return (
    <Page className="gap-7 md:gap-10 md:pt-12">
      <section className="flex flex-col gap-3.5 md:gap-4">
        <div className="flex flex-col gap-1 md:gap-1.5">
          <PageTitle>{t('upload.title')}</PageTitle>
          <p className="text-text-2">{t('upload.description')}</p>
        </div>
        <UploadZone />
      </section>
      <RecentAnalyses />
    </Page>
  )
}
