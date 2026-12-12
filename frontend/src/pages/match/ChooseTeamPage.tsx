import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router'

import { LoadFailed, Loading, NotFound, Page, PageTitle } from '@/components/Page'
import { SectionLabel } from '@/components/SectionLabel'
import { SideTag } from '@/components/SideTag'
import { Button, buttonVariants } from '@/components/ui/button'
import { type MatchDetail, type Team, startAnalysis } from '@/lib/api'
import { mapTitle } from '@/lib/format'
import * as routes from '@/lib/routes'
import { useApi } from '@/lib/useApi'
import { useTeamName } from '@/lib/useTeamName'

// 读名单只要几秒，每秒看一次。
const pollWhileReading = (match: MatchDetail) => (match.status === 'reading' ? 1000 : null)

export function ChooseTeamPage() {
  const { t } = useTranslation()
  const { id = '' } = useParams()
  const { data: match, error, retry } = useApi<MatchDetail>(`/api/matches/${id}`, pollWhileReading)

  if (error === 'not_found') return <NotFound />
  return (
    <Page>
      {error ? (
        <LoadFailed onRetry={retry} />
      ) : match === null ? (
        <Loading />
      ) : (
        <>
          <div className="flex flex-col gap-1.5">
            <SectionLabel className="wrap-anywhere normal-case!">
              {`[ ${[match.map && mapTitle(match.map), match.filename].filter(Boolean).join(' · ')} ]`}
            </SectionLabel>
            <PageTitle>{t('choose.title')}</PageTitle>
            <p className="text-text-2">{t('choose.description')}</p>
          </div>
          {match.status === 'ready' && <TeamForm match={match} />}
          {match.status === 'reading' && (
            <>
              <p role="status" className="border border-border bg-panel p-5 text-text-2">
                {t('choose.reading')}
              </p>
              <AnotherFile />
            </>
          )}
          {match.status === 'failed' && (
            <>
              <p role="alert" className="border border-border bg-panel p-5 text-danger">
                {t(`error.${match.failure}`)}
              </p>
              <div>
                <Link to={routes.UPLOAD} className={buttonVariants({ variant: 'primary' })}>
                  {t('progress.again')}
                </Link>
              </div>
            </>
          )}
        </>
      )}
    </Page>
  )
}

function AnotherFile() {
  const { t } = useTranslation()
  return (
    <Link to={routes.UPLOAD} className="text-aux text-text-2 underline hover:text-text">
      {t('choose.another')}
    </Link>
  )
}

function TeamForm({ match }: { match: MatchDetail }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [chosen, setChosen] = useState<Team | null>(null)
  const [problem, setProblem] = useState<string | null>(null)

  async function start() {
    if (chosen === null) {
      setProblem('choose.hint')
      return
    }
    try {
      await startAnalysis(match.id, chosen)
      void navigate(routes.analysisProgress(match.id, chosen))
    } catch {
      setProblem('common.loadFailed')
    }
  }

  return (
    <>
      <fieldset className="flex min-w-0 flex-wrap gap-4">
        <legend className="sr-only">{t('choose.legend')}</legend>
        {(['A', 'B'] as const).map((team) => (
          <TeamCard
            key={team}
            match={match}
            team={team}
            checked={chosen === team}
            onChoose={() => {
              setChosen(team)
              setProblem(null)
            }}
          />
        ))}
      </fieldset>
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-4">
          <Button variant="primary" onClick={() => void start()}>
            {t('choose.start')}
          </Button>
          <AnotherFile />
        </div>
        {problem && (
          <p role="alert" className="text-danger">
            {t(problem)}
          </p>
        )}
      </div>
    </>
  )
}

type TeamCardProps = { match: MatchDetail; team: Team; checked: boolean; onChoose: () => void }

function TeamCard({ match, team, checked, onChoose }: TeamCardProps) {
  const { t } = useTranslation()
  const teamName = useTeamName()
  const side = team === 'A' ? 'CT' : 'T' // A 就是上半场打 CT 的一方
  return (
    <label className="flex min-w-0 flex-[1_1_320px] cursor-pointer flex-col gap-3.5 border border-border bg-panel p-5 hover:bg-raised has-checked:border-accent has-checked:border-b-[3px] has-checked:bg-raised has-checked:pb-[18px]">
      <span className="flex items-center justify-between gap-3">
        <span className="inline-flex min-w-0 items-center gap-2.5">
          <input
            type="radio"
            name="team"
            checked={checked}
            onChange={onChoose}
            className="size-4.5 shrink-0 cursor-pointer accent-accent"
          />
          <span className="min-w-0 font-display text-card leading-[1.2] font-semibold tracking-[0.02em] wrap-anywhere">
            {teamName(match.teams, team)}
          </span>
        </span>
        <SideTag side={side}>{t('choose.firstHalf', { side })}</SideTag>
      </span>
      <ul className="grid grid-cols-[repeat(auto-fit,minmax(min(120px,100%),1fr))] gap-2">
        {match.teams[team]?.players.map((player, index) => (
          <li
            key={index}
            title={player}
            className="truncate border border-border bg-bg px-2.5 py-2 font-display text-lead font-semibold tracking-[0.03em] uppercase"
          >
            {player}
          </li>
        ))}
      </ul>
    </label>
  )
}
