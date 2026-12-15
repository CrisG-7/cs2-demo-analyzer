import { useLayoutEffect, useState, type MouseEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { LanguageSwitch } from '@/components/LanguageSwitch'
import { RoundTags } from '@/components/RoundTags'
import { Brand } from '@/components/TopNav'
import { buttonVariants } from '@/components/ui/button'
import { example, UPLOAD } from '@/lib/routes'

import './home.css'
import roster from './roster.json'

const sections = ['brief', 'economy', 'positions', 'players'] as const
const solo = [14, 15, 17, 21]
const ramp = [1, 10, 11]
const forces = [5, 8, 17]
const attacks = [ramp, [3], [9], [2, 4, 5, 6, 7, 8, 12]]
const defenses = [solo, [19, 20], [13, 16, 18]]

function Mark() {
  return (
    <svg width="18" height="15" aria-hidden="true" className="fill-brand">
      <path d="M5 0H10L5 15H0ZM13 0H18L13 15H8Z" />
    </svg>
  )
}

function Arrow({ path }: { path: string }) {
  return (
    <svg aria-hidden="true" width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d={path} />
    </svg>
  )
}

// 原生片段跳转会与报告返回时的滚动恢复竞争。站内锚点直接移动焦点及视窗。
function jump(event: MouseEvent<HTMLAnchorElement>) {
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return
  const target = document.getElementById(event.currentTarget.hash.slice(1))
  if (target) {
    event.preventDefault()
    target.focus({ preventScroll: true })
    target.scrollIntoView({ block: 'start' })
  }
}

function Navigation() {
  const { t } = useTranslation()
  const [active, select] = useState(-1)
  useLayoutEffect(() => {
    const header = document.querySelector('.home-bar')!
    const chapters = sections.map((id) => document.getElementById(id)!)
    function follow() {
      const edge = header.getBoundingClientRect().bottom + (window.innerHeight - header.clientHeight) * 0.35
      const bottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2
      select(bottom ? chapters.length - 1 : chapters.filter((el) => el.getBoundingClientRect().top <= edge).length - 1)
    }
    follow()
    window.addEventListener('scroll', follow, { passive: true })
    const resize = new ResizeObserver(follow)
    chapters.forEach((chapter) => resize.observe(chapter))
    return () => {
      resize.disconnect()
      window.removeEventListener('scroll', follow)
    }
  }, [])
  return (
    <header className="home-bar">
      <div className="home-width">
        <a onClick={jump} href="#start" aria-label={t('home.topLabel')}><Brand /></a>
        <nav aria-label={t('home.featuresLabel')}>
          {sections.map((id, i) => (
            <a key={id} onClick={jump} href={'#' + id} aria-current={i === active ? 'location' : undefined}>
              <span>0{i + 1}</span>{t(`home.${id}.label`)}
            </a>
          ))}
        </nav>
        <LanguageSwitch />
      </div>
    </header>
  )
}

function Hero() {
  const { t } = useTranslation()
  return (
    <section className="home-hero">
      <div className="home-width">
        <div>
          <div className="home-kicker"><Mark />{t('home.kicker')}</div>
          <h1>{t('home.line1')} <span>{t('home.line2')}</span></h1>
          <p>{t('home.subtitle')}</p>
          <div className="home-actions">
            <Link to={UPLOAD} className={buttonVariants({ variant: 'primary' })}>
              <Arrow path="M12 16V3M5 10L12 3L19 10M3 15V21H21V15" />{t('home.upload')}
            </Link>
            <Link to={example}>
              {t('home.explore')}<Arrow path="M5 19L19 5M5 5H19V19" />
            </Link>
          </div>
        </div>
      </div>
    </section>
  )
}

function Section({ id, defense, children }: {
  id: (typeof sections)[number]; defense?: boolean; children: ReactNode
}) {
  const { t } = useTranslation()
  const n = '0' + (sections.indexOf(id) + 1)
  const key = defense ? 'defense' : id
  return (
    <section className="chapter" id={id} aria-labelledby={id + '-title'} tabIndex={-1}>
      <div className="home-width">
        <div aria-hidden="true" className="chapter-art">
          <span>{n}</span><i /><Mark />
        </div>
        <div className="chapter-demo">
          <header>
            <div className="chapter-label">
              <span>{n}</span>{t(`home.${id}.label`)}
              <small>{t(id === 'brief' ? 'home.plannedSample' : 'home.sample')}</small>
            </div>
            <h2 id={id + '-title'}>{t(`home.${key}.title`)}</h2>
          </header>
          <p>{t(`home.${key}.intro`)}</p>
          {children}
        </div>
      </div>
    </section>
  )
}

function Rounds({ rounds }: { rounds: number[] }) {
  return <RoundTags shown={rounds.map((n) => 'R' + String(n).padStart(2, '0'))} />
}

function Brief() {
  const { t } = useTranslation()
  const [current, set] = useState(0)
  return (
    <Section id="brief">
      <div className="home-brief">
        {[forces, ramp, solo].map((rounds, i) => (
          <div key={i}>
            <button aria-expanded={i === current} onClick={() => set(i === current ? -1 : i)}>
              <span>0{i + 1}</span>{t(`home.insights.${i}.title`)}
              <Arrow path={i === current ? 'M3 12H21' : 'M3 12H21M12 3V21'} />
            </button>
            {i === current && <div>{t(`home.insights.${i}.evidence`)}<Rounds rounds={rounds} /></div>}
          </div>
        ))}
      </div>
    </Section>
  )
}

function Options({ label, items, current, onChange }: {
  label: string; items: string[]; current: number; onChange: (i: number) => void
}) {
  return (
    <div role="group" className="home-options" aria-label={label}>
      {items.map((item, i) => (
        <button key={i} aria-pressed={current === i} onClick={() => onChange(i)}>{item}</button>
      ))}
    </div>
  )
}

function Economy() {
  const { t } = useTranslation()
  const [index, set] = useState(0)
  const rounds = [[2], forces, [14]][index]
  return (
    <Section id="economy">
      <Options label={t('home.scenarioLabel')} items={[0, 1, 2].map((i) => t(`home.buys.${i}.name`))}
        current={index} onChange={set} />
      <div aria-live="polite">
        <div className="home-buy">
          <div>{t('home.buyLabel')}<strong>{t(`home.buys.${index}.type`)}</strong></div>
          <div>{t('home.resultLabel')}<strong>1 <span>/</span> {rounds.length - 1}</strong></div>
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 text-body">
          {t(`home.buys.${index}.note`)}<Rounds rounds={rounds} />
        </div>
      </div>
    </Section>
  )
}

function Positions() {
  const { t } = useTranslation()
  const [side, setSide] = useState(0)
  const [selected, set] = useState(0)
  const rows = side ? defenses : attacks
  const total = rows.flat().length
  return (
    <Section id="positions" defense={side === 1}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <Options label={t('home.sideLabel')} items={[t('home.attack'), t('home.ct')]} current={side}
          onChange={(i) => { if (side !== i) { setSide(i); set(0) } }} />
        <span className="font-mono text-label text-text-2">{side ? 'R13 – R21' : 'R01 – R12'}</span>
      </div>
      {rows.map((rounds, i) => (
        <button className="home-route" key={i} aria-pressed={selected === i} onClick={() => set(i)}>
          <span>{t(`home.${side ? 'defenses' : 'attacks'}.${i}`)}</span>
          <span aria-hidden="true">
            {Array.from({ length: total }, (_, j) => <i key={j} className={j < rounds.length ? 'filled' : ''} />)}
          </span>
          <strong>{rounds.length} <small>/ {total}</small></strong>
        </button>
      ))}
      <div aria-live="polite" className="pt-2"><Rounds rounds={rows[selected]} /></div>
    </Section>
  )
}

function Players() {
  const { t, i18n } = useTranslation()
  const [index, set] = useState(0)
  const player = roster[index]
  return (
    <Section id="players">
      <div role="group" aria-label={t('home.athLabel')}>
        <div className="home-player">
          <span>{t('home.nameLabel')}</span><span aria-label={t('home.kdaLabel')}>K / D / A</span>
          <span>{t('home.firstLabel')}</span><span>{t('home.sniperLabel')}</span>
        </div>
        {roster.map((p, i) => (
          <button className="home-player" key={p.name} aria-pressed={i === index} onClick={() => set(i)}>
            <span><Arrow path="M8 4L16 12L8 20" />{p.name}</span>
            <span>{p.k} <i>/</i> {p.d} <i>/</i> <span aria-label={t('home.noAssist')}>—</span></span>
            <span>{p.first.length} <i>/</i> {p.fd}</span>
            <span>{p.sniper}</span>
          </button>
        ))}
      </div>
      <div className="home-spots" aria-live="polite">
        {(['CT', 'T'] as const).map((side) => (
          <div key={side}>
            {t(`home.spot.${side}`)}
            <strong>{player[side].map((p) => p[i18n.language === 'zh' ? 'zh' : 'en']).join(' / ')}</strong>
          </div>
        ))}
        <div>{t('home.openingRounds')}<Rounds rounds={player.first} /></div>
      </div>
    </Section>
  )
}

export function HomePage() {
  const { t } = useTranslation()
  return (
    <div id="start" className="home" tabIndex={-1}>
      <Navigation />
      <main>
        <Hero />
        <Brief />
        <Economy />
        <Positions />
        <Players />
      </main>
      <footer>
        <div className="home-width">
          <Link to={UPLOAD}><Mark />{t('home.upload')}<Arrow path="M4 12H20M13 5L20 12 13 19" /></Link>
          <a onClick={jump} href="#start">{t('home.back')}<Arrow path="M12 21V3M4 11L12 3 20 11" /></a>
        </div>
      </footer>
    </div>
  )
}
