import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import type { AnalysisStatus, Investigation, ModelReview, Report } from '../../../api/types'
import { reportLanguage } from '../../../i18n'
import { TextButton } from '../../../ui/buttons'
import { type Tab, Tabs } from '../../../ui/Tabs'
import { ChatTab } from '../chat/ChatTab'
import { AgentTab } from './AgentTab'
import { AssetsTab } from './AssetsTab'
import { EvidenceTab } from './EvidenceTab'
import { timeWindow } from './extras'
import { formatUtc, formatUtcRange, parseUtc } from './format'
import { MitreTab } from './MitreTab'
import { InstructionsTab } from './InstructionsTab'
import { ReviewTab } from './ReviewTab'
import { type SubmittedCaseState, SubmittedCaseContext } from './submittedCase'
import { SummaryTab } from './SummaryTab'
import { TimelineTab } from './TimelineTab'

interface ReportViewProps {
  investigation: Investigation
  caseState: SubmittedCaseState
  // The backend job behind the report, when the backend reports one.
  analysis?: AnalysisStatus
  // Starts a new run of the agent, for a review the current run can no longer take.
  onRerun: () => void
}

export function ReportView({ investigation, caseState, analysis, onRerun }: ReportViewProps) {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  const { report } = investigation
  const modelReview = report.model_review
  const modelStatus = modelReview?.status
  const activeLanguage = reportLanguage()
  const savedLanguage = investigation.language
  const languageMismatch = Boolean(savedLanguage && savedLanguage !== activeLanguage)
  // The agent's own tab opens first, since that is what the automatic run produced.
  const selected = params.get('tab') ?? 'agent'

  const tabs: Tab[] = [
    { id: 'agent', label: t('report.tabs.agent'), content: <AgentTab investigation={investigation} analysis={analysis} /> },
    { id: 'chat', label: t('report.tabs.chat'), content: <ChatTab investigation={investigation} /> },
    { id: 'summary', label: t('report.tabs.summary'), content: <SummaryTab report={report} /> },
    { id: 'timeline', label: t('report.tabs.timeline'), content: <TimelineTab investigation={investigation} /> },
    { id: 'evidence', label: t('report.tabs.evidence'), content: <EvidenceTab investigation={investigation} /> },
    { id: 'mitre', label: t('report.tabs.mitre'), content: <MitreTab report={report} /> },
    { id: 'assets', label: t('report.tabs.assets'), content: <AssetsTab report={report} /> },
    { id: 'review', label: t('report.tabs.review'), content: <ReviewTab investigation={investigation} onRerun={onRerun} /> },
    { id: 'instructions', label: t('report.tabs.instructions'), content: <InstructionsTab investigation={investigation} /> },
  ]

  return (
    <SubmittedCaseContext value={caseState}>
      <div className="space-y-6">
        {/* The agent tab explains this itself, with the reason, so the banner is for the other tabs. */}
        {(modelStatus === 'error' || modelStatus === 'unavailable') && selected !== 'agent' && (
          <p role="status" className="border-l-4 border-state-warn bg-surface px-4 py-3 text-sm">
            {t('report.modelReviewUnavailable')}
          </p>
        )}
        {languageMismatch && savedLanguage && (
          <div role="status" className="flex flex-wrap items-center justify-between gap-3 border-l-4 border-state-warn bg-surface px-4 py-3 text-sm">
            <p>{t('report.savedLanguageMismatch', { savedLanguage: t(`language.${savedLanguage}`) })}</p>
            <TextButton onClick={onRerun}>
              {t('report.rerunInLanguage', { language: t(`language.${activeLanguage}`) })}
            </TextButton>
          </div>
        )}
        {modelStatus === 'ok' && modelReview && <ModelReviewDetails modelReview={modelReview} />}
        <Facts report={report} />
        {/* Both files come from the backend for this case ID, named after it, so a download always
            matches the case on screen. */}
        <div className="flex flex-wrap gap-3">
          <a className="inline-block rounded-xl border border-control px-4 py-2 text-sm"
             href={`/api/v1/cases/${encodeURIComponent(investigation.case_id)}/export/pdf`}
             download={`investigation-${investigation.case_id}.pdf`}>
            {t('report.exportPdf')}
          </a>
          <a className="inline-block rounded-xl border border-control px-4 py-2 text-sm"
             href={`/api/v1/cases/${encodeURIComponent(investigation.case_id)}/export`}>
            {t('report.exportJson')}
          </a>
        </div>
        <Tabs
          label={t('report.tabs.label')}
          tabs={tabs}
          selected={selected}
          onSelect={(tab) => setParams(tab === 'agent' ? {} : { tab }, { replace: true })}
        />
      </div>
    </SubmittedCaseContext>
  )
}

function ModelReviewDetails({ modelReview }: { modelReview: ModelReview }) {
  const { t } = useTranslation()
  const model = modelReview.model ?? modelReview.primary_model
  if (!model) return null

  const failedAttempt = modelReview.attempts?.find((attempt) => attempt.outcome !== 'ok')
  const primaryModel = modelReview.primary_model ?? failedAttempt?.model
  const analyzedAt = modelReview.analyzed_at && new Date(parseUtc(modelReview.analyzed_at))
  const date = analyzedAt && !Number.isNaN(analyzedAt.getTime()) && formatUtc(modelReview.analyzed_at)

  return (
    <div className="space-y-1 text-sm text-muted">
      <p>{date
        ? t('report.modelReview.secondOpinion', { model, date })
        : t('report.modelReview.secondOpinionNoDate', { model })}</p>
      {modelReview.fallback_used && (
        <p role="status">
          {failedAttempt && primaryModel && primaryModel !== model
            ? t('report.modelReview.fallbackUsed', {
                model,
                primaryModel,
                reason: t([`report.modelReview.outcomes.${failedAttempt.outcome}`, 'report.modelReview.outcomes.error']),
              })
            : t('report.modelReview.fallbackUsedUnknown', { model })}
        </p>
      )}
    </div>
  )
}

// One divided strip rather than a tile per fact: these are the report's header fields.
function Facts({ report }: { report: Report }) {
  const { t } = useTranslation()
  const window = timeWindow(report)
  const facts: { label: string; value?: ReactNode }[] = [
    { label: t('report.facts.sources'), value: t(`report.sourceFormat.${report.input.source_format}`) },
    {
      label: t('report.facts.alerts'),
      value: t('report.facts.alertsValue', { processed: report.input.processed_alert_count, total: report.input.alert_count }),
    },
    { label: t('report.facts.window'), value: window.start && window.end && <TimeRange start={window.start} end={window.end} /> },
    {
      label: t('report.facts.generated'),
      value: report.generated_at && <span className="whitespace-nowrap">{formatUtc(report.generated_at)}</span>,
    },
    { label: t('report.facts.review'), value: t(`report.reviewStatus.${report.review.status}`) },
  ]

  return (
    <dl className="grid gap-px overflow-hidden rounded-2xl bg-ground sm:grid-cols-2 lg:grid-cols-[repeat(2,minmax(0,1fr))_minmax(0,1.6fr)_repeat(2,minmax(0,1fr))]">
      {facts.map(({ label, value }) => (
        <div key={label} className="bg-surface px-5 py-4 sm:last:col-span-2 lg:last:col-span-1">
          <dt className="text-xs text-muted">{label}</dt>
          <dd className={`mt-1 text-sm tabular-nums ${value ? 'font-medium' : 'text-muted'}`}>{value || '-'}</dd>
        </div>
      ))}
    </dl>
  )
}

function TimeRange({ start, end }: { start: string; end: string }) {
  const { t } = useTranslation()
  const { from, to } = formatUtcRange(start, end)

  return (
    <>
      <span className="whitespace-nowrap">{from}</span> {t('report.facts.to')} <span className="whitespace-nowrap">{to}</span>
    </>
  )
}
