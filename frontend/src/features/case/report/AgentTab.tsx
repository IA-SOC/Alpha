import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type {
  AnalysisStatus,
  Hypothesis,
  Investigation,
  ModelCandidateHypothesis,
  ModelReview,
  ModelReviewItem,
  ModelSuggestedAction,
  ReportAudienceSections,
} from '../../../api/types'
import { textActionClass } from '../../../ui/buttons'
import { formatJobTime, isWorking } from '../analysis'
import { asEvidence } from './extras'
import { modelReviewFailure } from './modelReviewFailure'
import { AlertIds, Chip, Empty, EvidenceList, Panel, PanelHeading, TextList } from './parts'
import { priorityTone } from './tone'

interface AgentTabProps {
  investigation: Investigation
  analysis?: AnalysisStatus
}

// The first thing an analyst reads: what the automatic run concluded, what Gemini said about it,
// the evidence behind each remark, and where the processing stands. Same 720 + 360 split as Summary.
export function AgentTab({ investigation, analysis }: AgentTabProps) {
  const { t } = useTranslation()
  const { report } = investigation
  const review = report.model_review as ModelReview | undefined

  return (
    <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_360px]">
      <div className="space-y-6">
        {report.audience_sections ? (
          <AudienceReport audiences={report.audience_sections} />
        ) : (
          <Panel title={t('report.summary.title')} source="rules">
            <p className="mt-2 text-base">{report.executive_summary}</p>
            <p className="mt-3 text-sm text-muted">
              {t('report.agent.counts', {
                hypotheses: t('report.agent.hypotheses', { count: report.hypotheses.length }),
                techniques: t('report.agent.techniques', { count: report.attack_mapping.length }),
                actions: t('report.agent.actions', { count: report.recommended_actions.length }),
              })}{' '}
              <Link to={{ search: '?tab=summary' }} className={textActionClass}>
                {t('report.agent.openSummary')}
              </Link>
            </p>
          </Panel>
        )}
        <SecondOpinion review={review} hypotheses={report.hypotheses} />
      </div>
      <Processing analysis={analysis} review={review} />
    </div>
  )
}

function AudienceReport({ audiences }: { audiences: ReportAudienceSections }) {
  const { t } = useTranslation()
  const management = audiences.non_technical

  return (
    <div className="space-y-6">
      <Panel title={t('report.audiences.technical')} source="rules">
        {audiences.technical.findings.length > 0 ? (
          <ul className="divide-y divide-control">
            {audiences.technical.findings.map((finding, index) => (
              <li key={`${finding.report_paths.join(':')}-${index}`} className="py-3">
                <p className="text-sm">{finding.text}</p>
                {finding.report_paths.length > 0 && (
                  <p className="mt-1 text-xs text-muted">
                    {t('report.audiences.sourcePaths')}{' '}
                    {finding.report_paths.map((path) => (
                      <code key={path} className="mr-2 font-mono text-[13px] break-all">{path}</code>
                    ))}
                  </p>
                )}
              </li>
            ))}
          </ul>
        ) : (
          <Empty>{t('report.audiences.noTechnicalFindings')}</Empty>
        )}
        <Link to={{ search: '?tab=summary' }} className={`mt-3 inline-block ${textActionClass}`}>
          {t('report.audiences.fullTechnical')}
        </Link>
      </Panel>

      <Panel title={t('report.audiences.management')} source="rules">
        <AudienceClaimGroup title={t('report.audiences.brief')} claims={management.brief} />
        <AudienceClaimGroup title={t('report.audiences.observations')} claims={management.observations} />
        <AudienceClaimGroup title={t('report.audiences.hypotheses')} claims={management.hypotheses} />
        <AudienceClaimGroup title={t('report.audiences.impact')} claims={management.potential_impact} />
        <AudienceClaimGroup title={t('report.audiences.actions')} claims={management.proposed_actions} />
        <AudienceClaimGroup title={t('report.audiences.limitations')} claims={management.limitations} />
        <AudienceClaimGroup title={t('report.audiences.review')} claims={[management.review]} />
      </Panel>
    </div>
  )
}

function AudienceClaimGroup({ title, claims }: { title: string; claims: ReportAudienceSections['non_technical']['brief'] }) {
  const { t } = useTranslation()

  return (
    <section className="mt-4 first:mt-2">
      <h3 className="text-sm font-medium">{title}</h3>
      {claims.length > 0 ? (
        <ul className="mt-2 list-disc space-y-1 pl-5 text-sm marker:text-muted">
          {claims.map((claim, index) => <li key={`${title}-${index}`}>{claim.text}</li>)}
        </ul>
      ) : (
        <Empty>{t('report.audiences.none')}</Empty>
      )}
    </section>
  )
}

function SecondOpinion({ review, hypotheses }: { review?: ModelReview; hypotheses: Hypothesis[] }) {
  const { t } = useTranslation()
  let body: ReactNode

  if (!review) body = <Empty>{t('report.agent.noReview')}</Empty>
  else if (review.status !== 'ok') {
    body = (
      <div className="mt-3 border-l-4 border-state-warn pl-4">
        <p className="text-sm">{t('report.modelReviewUnavailable')}</p>
        <p className="mt-1 text-sm">{t(`report.agent.failure.${modelReviewFailure(review)}`)}</p>
        {review.error && (
          <details className="mt-2 text-sm text-muted">
            <summary className="cursor-pointer">{t('report.agent.technicalDetail')}</summary>
            <code className="mt-1 block font-mono text-[13px] break-all">{review.error}</code>
          </details>
        )}
      </div>
    )
  } else {
    const items = [...(review.items ?? [])].sort((a, b) => a.rank - b.rank)
    const suggestedActions = review.suggested_actions ?? []
    const candidateHypotheses = review.candidate_hypotheses ?? []
    const hasSuggestedActions = suggestedActions.length > 0
    const hasCandidateHypotheses = candidateHypotheses.length > 0
    const extrasRejectedCount = (review.suggested_actions_rejected ?? 0) + (review.candidate_hypotheses_rejected ?? 0)

    body = (
      <>
        {review.initial_assessment ? (
          <InitialAssessmentCard initial={review.initial_assessment} />
        ) : null}
        {review.initial_assessment_rejected && !review.initial_assessment ? (
          <p className="mt-4 border-l-4 border-state-warn pl-3 text-sm">
            {t('report.agent.initialRejected')}
          </p>
        ) : null}
        {items.length === 0 && hypotheses.length === 0 && !review.initial_assessment && !hasSuggestedActions && !hasCandidateHypotheses ? (
          <Empty>{t('report.agent.nothingToAssess')}</Empty>
        ) : null}
        {items.length === 0 && hypotheses.length > 0 ? (
          <Empty>{t('report.agent.noItems')}</Empty>
        ) : null}
        {items.length > 0 && (
          <div className="mt-4 space-y-4">
            {items.map((item) => (
              <OpinionCard key={item.rank} item={item} hypothesis={hypotheses.find((entry) => entry.rank === item.rank)} />
            ))}
          </div>
        )}
        {hasSuggestedActions && (
          <div className="mt-6">
            <h3 className="text-sm font-medium">{t('report.agent.actionsTitle')}</h3>
            <p className="mt-1 text-sm text-muted">{t('report.agent.actionsNote')}</p>
            <div className="mt-4 space-y-4">
              {suggestedActions.map((action, index) => (
                <SuggestedActionCard key={`${action.action}-${index}`} item={action} />
              ))}
            </div>
          </div>
        )}
        {hasCandidateHypotheses && (
          <div className="mt-6">
            <h3 className="text-sm font-medium">{t('report.agent.candidatesTitle')}</h3>
            <p className="mt-1 text-sm text-muted">{t('report.agent.candidatesNote')}</p>
            <div className="mt-4 space-y-4">
              {candidateHypotheses.map((hypothesis, index) => (
                <CandidateHypothesisCard key={`${hypothesis.statement}-${index}`} item={hypothesis} />
              ))}
            </div>
          </div>
        )}
        {extrasRejectedCount > 0 && (
          <p className="mt-4 border-l-4 border-state-warn pl-3 text-sm">
            {t('report.agent.extrasRejected', { count: extrasRejectedCount })}
          </p>
        )}
        {(review.rejected_count ?? 0) > 0 && (
          <p className="mt-4 border-l-4 border-state-warn pl-3 text-sm">
            {t('report.agent.rejected', { count: review.rejected_count })}
          </p>
        )}
      </>
    )
  }

  return (
    <section aria-labelledby="opinion-title" className="rounded-2xl bg-surface p-5">
      <PanelHeading source="gemini">
        <h2 id="opinion-title" className="text-base">
          {t('report.agent.opinionTitle')}
        </h2>
      </PanelHeading>
      <p className="mt-1 text-sm text-muted">{t('report.agent.opinionIntro')}</p>
      {body}
    </section>
  )
}

function InitialAssessmentCard({ initial }: { initial: NonNullable<ModelReview['initial_assessment']> }) {
  const { t } = useTranslation()

  return (
    <article className="mt-4 rounded-xl border border-ai-line p-4">
      <h3 className="text-sm font-medium">{t('report.agent.initialAssessment')}</h3>
      <p className="mt-2 text-sm">{initial.assessment}</p>
      {initial.gaps && initial.gaps.length > 0 ? (
        <div className="mt-4">
          <h4 className="text-xs text-muted">{t('report.agent.initialGaps')}</h4>
          <TextList items={initial.gaps} empty="" />
        </div>
      ) : null}
      {initial.cited_alert_ids && initial.cited_alert_ids.length > 0 ? (
        <div className="mt-4">
          <h4 className="text-xs text-muted">{t('report.agent.cited', { count: initial.cited_alert_ids.length })}</h4>
          <p className="mt-2 text-sm">
            <AlertIds ids={initial.cited_alert_ids} />
          </p>
        </div>
      ) : null}
    </article>
  )
}

// One remark from Gemini on one hypothesis, with the evidence it cited shown in full. The
// explanation is the model's own text, printed as it came.
function OpinionCard({ item, hypothesis }: { item: ModelReviewItem; hypothesis?: Hypothesis }) {
  const { t } = useTranslation()
  const cited = new Set(item.cited_alert_ids)
  const evidence = hypothesis
    ? [...asEvidence(hypothesis.evidence_for), ...asEvidence(hypothesis.evidence_against)].filter((entry) =>
        cited.has(entry.alert_id),
      )
    : []
  const shown = new Set(evidence.map((entry) => entry.alert_id))
  const loose = item.cited_alert_ids.filter((id) => !shown.has(id))

  return (
    <article className="rounded-xl border border-ai-line p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <h3 className="text-sm font-medium">
          <span className="tabular-nums text-muted">{item.rank}.</span>{' '}
          {hypothesis?.statement ?? t('report.agent.unknownHypothesis')}
        </h3>
        <Chip tone="ai">{t(`report.agent.assessment.${item.assessment}`)}</Chip>
      </div>
      <p className="mt-2 text-sm">{item.explanation}</p>
      <h4 className="mt-4 text-xs text-muted">{t('report.agent.cited', { count: item.cited_alert_ids.length })}</h4>
      {evidence.length > 0 && <EvidenceList items={evidence} empty="" />}
      {loose.length > 0 && (
        <p className="mt-2 text-sm">
          <AlertIds ids={loose} />
        </p>
      )}
    </article>
  )
}

function SuggestedActionCard({ item }: { item: ModelSuggestedAction }) {
  const { t } = useTranslation()

  return (
    <article className="rounded-xl border border-ai-line p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <h4 className="text-sm font-bold">{item.action}</h4>
        <div className="flex flex-wrap items-center gap-1.5">
          <Chip tone={priorityTone(item.priority)}>{t(`report.agent.priority.${item.priority}`)}</Chip>
          {item.requires_human_approval && <Chip>{t('report.agent.needsApproval')}</Chip>}
        </div>
      </div>
      <p className="mt-2 text-sm">{item.rationale}</p>
      {item.cited_alert_ids && item.cited_alert_ids.length > 0 ? (
        <div className="mt-4">
          <h4 className="text-xs text-muted">{t('report.agent.cited', { count: item.cited_alert_ids.length })}</h4>
          <p className="mt-2 text-sm">
            <AlertIds ids={item.cited_alert_ids} />
          </p>
        </div>
      ) : null}
    </article>
  )
}

function CandidateHypothesisCard({ item }: { item: ModelCandidateHypothesis }) {
  const { t } = useTranslation()

  return (
    <article className="rounded-xl border border-ai-line p-4">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2">
        <h4 className="text-sm font-medium">{item.statement}</h4>
        <Chip tone="ai">{t('report.agent.candidate')}</Chip>
      </div>
      <p className="mt-2 text-sm">{item.rationale}</p>
      {item.cited_alert_ids && item.cited_alert_ids.length > 0 ? (
        <div className="mt-4">
          <h4 className="text-xs text-muted">{t('report.agent.cited', { count: item.cited_alert_ids.length })}</h4>
          <p className="mt-2 text-sm">
            <AlertIds ids={item.cited_alert_ids} />
          </p>
        </div>
      ) : null}
    </article>
  )
}

function Processing({ analysis, review }: { analysis?: AnalysisStatus; review?: ModelReview }) {
  const { t } = useTranslation()
  const rows: { label: string; value?: ReactNode }[] = [
    { label: t('report.agent.state'), value: analysis && t(`report.agent.states.${analysis.status}`) },
    { label: t('report.agent.updated'), value: formatJobTime(analysis?.updated_at) },
    { label: t('report.agent.model'), value: review?.model },
    { label: t('report.agent.prompt'), value: review?.prompt_version },
    {
      label: t('report.agent.latency'),
      value: review?.latency_ms !== undefined ? t('report.agent.seconds', { value: (review.latency_ms / 1000).toFixed(1) }) : undefined,
    },
    { label: t('report.agent.alertsSent'), value: review?.context_stats?.alerts_sent },
  ]

  return (
    <Panel title={t('report.agent.processingTitle')}>
      {analysis && isWorking(analysis.status) && (
        <p className="mt-3 border-l-4 border-state-warn pl-3 text-sm">{t('report.agent.rerunning')}</p>
      )}
      {analysis?.status === 'error' && (
        <p className="mt-3 border-l-4 border-state-error pl-3 text-sm">
          {analysis.error ? t('case.auto.failedReason', { reason: analysis.error }) : t('case.auto.failedNoReason')}
        </p>
      )}
      <dl className="mt-3 divide-y divide-control text-sm">
        {rows.map(({ label, value }) => (
          <div key={label} className="flex justify-between gap-4 py-2">
            <dt className="text-muted">{label}</dt>
            <dd className={`text-right tabular-nums break-all ${value === undefined || value === null ? 'text-muted' : ''}`}>
              {value ?? '-'}
            </dd>
          </div>
        ))}
      </dl>
      {review?.attempts && review.attempts.length > 0 && (
        <>
          <h3 className="mt-4 text-sm font-medium">{t('report.agent.attempts', { count: review.attempts.length })}</h3>
          <ol className="mt-2 space-y-1 text-sm">
            {review.attempts.map((attempt, index) => (
              <li key={index} className="flex justify-between gap-4">
                <code className="font-mono text-[13px] break-all">{attempt.model}</code>
                <span className="text-muted">{attempt.outcome}</span>
              </li>
            ))}
          </ol>
        </>
      )}
    </Panel>
  )
}
