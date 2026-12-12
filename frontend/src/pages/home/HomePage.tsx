import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { BuyTag } from '@/components/BuyTag'
import { RoundTags } from '@/components/RoundTags'
import { SectionLabel } from '@/components/SectionLabel'
import { SideTag } from '@/components/SideTag'
import { TopNav } from '@/components/TopNav'
import { buttonVariants } from '@/components/ui/button'

import { ExampleMap } from './ExampleMap'
import { ExamplePanel } from './ExamplePanel'
import { economyRows, playerRows, positionFindings, summaryPoints } from './homeData'

const RESULT_CLASS = 'min-w-12 text-right font-display text-num leading-[1.2] font-semibold whitespace-nowrap'

export function HomePage() {
  return (
    <div className="min-h-screen">
      <TopNav atHome />
      <main>
        <Hero />
        <Evidence />
      </main>
    </div>
  )
}

function Hero() {
  const { t } = useTranslation()
  return (
    <section className="relative overflow-hidden border-b border-border bg-bg-hero">
      <svg aria-hidden="true" viewBox="0 0 600 400" preserveAspectRatio="xMidYMid slice" className="absolute inset-0 size-full">
        <path
          d="M0 80H600M0 160H600M0 240H600M0 320H600M100 0V400M200 0V400M300 0V400M400 0V400M500 0V400"
          className="fill-none stroke-raised"
          strokeWidth="0.6"
        />
      </svg>
      <div className="page-container relative flex flex-wrap items-center gap-x-12 gap-y-10 py-[clamp(40px,5.6vw,72px)]">
        <div className="min-w-0 flex-[1_1_320px]">
          <SectionLabel variant="intro" className="text-accent">{t('home.hero.label')}</SectionLabel>
          <h1 className="mt-4 mb-6 font-cjk text-hero-zh leading-[1.1] font-semibold en:font-display en:text-hero-en en:leading-[0.95] en:font-bold en:uppercase">
            <span className="block">{t('home.hero.titleLine1')}</span>
            <span className="block text-accent">{t('home.hero.titleLine2')}</span>
          </h1>
          <p className="mb-6 max-w-[30em] text-lead text-text-2">{t('home.hero.description')}</p>
          <Link to="/upload" className={buttonVariants({ variant: 'primary' })}>
            {t('home.hero.upload')}
          </Link>
        </div>
        <ExamplePanel
          label="home.summary.label"
          title="home.summary.title"
          titleClassName="text-summary leading-[1.2]"
          heading="h2"
          className="min-w-0 flex-[1_1_320px] border-border-strong"
        >
          <ol>
            {summaryPoints.map(({ no, text, rounds }) => (
              <li key={no} className="flex gap-4 border-t border-border py-3.5">
                <span className="font-mono text-body text-accent">{no}</span>
                <div className="min-w-0 text-point leading-[1.5]">
                  {t(text)}
                  <RoundTags {...rounds} />
                </div>
              </li>
            ))}
          </ol>
        </ExamplePanel>
      </div>
    </section>
  )
}

function Evidence() {
  const { t } = useTranslation()
  return (
    <section className="page-container py-[clamp(40px,5vw,64px)]">
      <div className="mb-6 flex flex-wrap items-baseline justify-between gap-x-6 gap-y-2">
        <h2 className="font-display text-intro leading-[1.2] font-semibold">{t('home.evidence.title')}</h2>
        <span className="text-text-2">{t('home.evidence.note')}</span>
      </div>
      <div className="flex flex-wrap gap-6">
        <PositionsPanel />
        <div className="flex min-w-[min(100%,320px)] flex-[1_1_340px] flex-col gap-6">
          <EconomyPanel />
          <PlayersPanel />
        </div>
      </div>
    </section>
  )
}

function PositionsPanel() {
  const { t } = useTranslation()
  const titleId = 'positions-title'
  return (
    <ExamplePanel
      label="home.positions.label"
      title="home.positions.title"
      titleId={titleId}
      className="min-w-[min(100%,320px)] flex-[999_1_560px]"
    >
      <div className="flex flex-1 flex-col justify-center">
        <ExampleMap labelledBy={titleId} />
      </div>
      <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-aux text-text-2">
        <span className="flex items-center gap-2">
          <span className="size-2.5 bg-side-ct" />
          {t('home.positions.legendCt')}
        </span>
        <span className="flex items-center gap-2">
          <span className="h-[3px] w-4 bg-side-t" />
          {t('home.positions.legendT')}
        </span>
        <span>{t('home.positions.legendCount')}</span>
      </div>
      <ul className="mt-4 flex flex-wrap gap-x-6">
        {positionFindings.map(({ side, text, rounds }) => (
          <li key={side} className="mb-1 flex-[1_1_260px] border-t border-border pt-3">
            <span className="flex items-center gap-2">
              <SideTag side={side} />
              {t(text)}
            </span>
            <RoundTags {...rounds} />
          </li>
        ))}
      </ul>
    </ExamplePanel>
  )
}

function ColumnName({ name }: { name: string }) {
  const { t } = useTranslation()
  return <SectionLabel variant="intro" className="-mt-1 mb-1.5 text-right">{t(name)}</SectionLabel>
}

function EconomyPanel() {
  const { t } = useTranslation()
  return (
    <ExamplePanel label="home.economy.label" title="home.economy.title">
      <ColumnName name="home.economy.column" />
      <ul>
        {economyRows.map(({ text, buy, result, rounds }) => (
          <li key={text} className="flex items-start gap-3 border-t border-border py-2.5">
            <div className="min-w-0 flex-1">
              {t(text)}
              <RoundTags {...rounds} />
            </div>
            <BuyTag buy={buy} />
            <span className={RESULT_CLASS}>{result}</span>
          </li>
        ))}
      </ul>
    </ExamplePanel>
  )
}

function PlayersPanel() {
  const { t } = useTranslation()
  return (
    <ExamplePanel label="home.players.label" title="home.players.title">
      <ColumnName name="home.players.column" />
      <ul>
        {playerRows.map(({ name, role, result, rounds }) => (
          <li key={name} className="flex items-center gap-3 border-t border-border py-2.5">
            <div className="min-w-0 flex-1">
              <div className="font-display text-card leading-[1.2] font-semibold">{name}</div>
              <div className="text-aux text-text-2">{t(role)}</div>
              <RoundTags {...rounds} />
            </div>
            <span className={RESULT_CLASS}>{result}</span>
          </li>
        ))}
      </ul>
    </ExamplePanel>
  )
}
