import { useMutation, useQueryClient } from '@tanstack/react-query'
import { type FormEvent, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { api, ApiError } from '../../../api/client'
import type { AnalystInstruction, Investigation } from '../../../api/types'
import { useSession } from '../../../session/session'
import { PrimaryButton, TextButton } from '../../../ui/buttons'
import { Empty, Panel } from './parts'

export function InstructionsTab({ investigation }: { investigation: Investigation }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const session = useSession()
  const caseId = investigation.case_id
  const revision = investigation.revision ?? 1
  const instructionId = useId()
  const contextId = useId()
  const feedbackId = useId()
  const [instruction, setInstruction] = useState('')
  const [context, setContext] = useState('')
  const [feedback, setFeedback] = useState('')
  const [localError, setLocalError] = useState(false)

  const submit = useMutation<Investigation, Error, AnalystInstruction>({
    mutationFn: (guidance) => api.submitInstruction(caseId, guidance),
    onSuccess: (updated) => {
      queryClient.setQueryData(['investigation', caseId], updated)
      setInstruction('')
      setContext('')
      setFeedback('')
      setLocalError(false)
    },
  })

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!instruction.trim() || !session) {
      setLocalError(true)
      return
    }

    submit.mutate({
      analyst_id: session.analyst,
      instruction,
      context: context.trim() ? context : undefined,
      feedback: feedback.trim() ? feedback : undefined,
      revision,
    })
  }

  function reload() {
    submit.reset()
    void queryClient.invalidateQueries({ queryKey: ['investigation', caseId] })
  }

  const error = submit.error
  const stale = error instanceof ApiError && error.status === 409
  const history = [...(investigation.instruction_history ?? [])].reverse()

  return (
    <div className="max-w-4xl space-y-6">
      <Panel title={t('instructions.title')}>
        <p className="mt-2 text-sm text-muted">{t('instructions.intro')}</p>
        <p className="mt-2 text-sm text-muted">
          {t('instructions.analyst', { analyst: session?.analyst ?? t('instructions.unknownAnalyst') })}
        </p>

        {localError && (
          <p role="alert" className="mt-4 border-l-4 border-state-error pl-3 text-sm">
            {session ? t('instructions.required') : t('instructions.sessionRequired')}
          </p>
        )}

        {error && (
          <div role="alert" className="mt-4 border-l-4 border-state-error pl-3 text-sm">
            <p>{errorMessage(error, t)}</p>
            {error instanceof ApiError && typeof error.detail === 'string' && error.status !== 0 && (
              <p className="mt-1 text-muted">{error.detail}</p>
            )}
            <TextButton onClick={reload} className="mt-2">
              {t('instructions.reload')}
            </TextButton>
          </div>
        )}

        {submit.isPending && (
          <p role="status" className="mt-4 text-sm text-muted">
            {t('instructions.submitting')}
          </p>
        )}
        {submit.data && (
          <p role="status" className="mt-4 border-l-4 border-state-ok pl-3 text-sm">
            {t('instructions.updated', { revision: submit.data.revision ?? revision + 1 })}
          </p>
        )}

        <form noValidate onSubmit={onSubmit} className="mt-5 space-y-4">
          <div>
            <label htmlFor={instructionId} className="block text-sm font-medium">
              {t('instructions.instruction')}
            </label>
            <textarea
              id={instructionId}
              required
              maxLength={4000}
              value={instruction}
              onChange={(event) => {
                setInstruction(event.target.value)
                setLocalError(false)
              }}
              disabled={submit.isPending || stale}
              rows={4}
              className="mt-1 w-full rounded-xl border border-control bg-ground px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor={contextId} className="block text-sm font-medium">
              {t('instructions.context')}
            </label>
            <textarea
              id={contextId}
              maxLength={8000}
              value={context}
              onChange={(event) => setContext(event.target.value)}
              disabled={submit.isPending || stale}
              rows={3}
              className="mt-1 w-full rounded-xl border border-control bg-ground px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label htmlFor={feedbackId} className="block text-sm font-medium">
              {t('instructions.feedback')}
            </label>
            <textarea
              id={feedbackId}
              maxLength={8000}
              value={feedback}
              onChange={(event) => setFeedback(event.target.value)}
              disabled={submit.isPending || stale}
              rows={3}
              className="mt-1 w-full rounded-xl border border-control bg-ground px-3 py-2 text-sm"
            />
          </div>
          <PrimaryButton type="submit" disabled={submit.isPending || stale || !session}>
            {t(submit.isPending ? 'instructions.submittingButton' : 'instructions.submit')}
          </PrimaryButton>
        </form>
      </Panel>

      <Panel title={t('instructions.current', { revision })}>
        <p className="mt-2 text-sm whitespace-pre-wrap">{investigation.report.executive_summary}</p>
        <h3 className="mt-5 text-sm font-medium">{t('instructions.currentHypotheses')}</h3>
        {investigation.report.hypotheses.length > 0 ? (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">
            {investigation.report.hypotheses.map((hypothesis, index) => (
              <li key={`${hypothesis.statement}-${index}`}>{hypothesis.statement}</li>
            ))}
          </ul>
        ) : (
          <Empty>{t('instructions.noHypotheses')}</Empty>
        )}
        <dl className="mt-5 grid gap-2 text-xs sm:grid-cols-2">
          <div>
            <dt className="text-muted">{t('instructions.revision')}</dt>
            <dd>{revision}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('instructions.runId')}</dt>
            <dd className="break-all font-mono">{investigation.run_id}</dd>
          </div>
        </dl>
      </Panel>

      <Panel title={t('instructions.history')}>
        {history.length === 0 ? (
          <Empty>{t('instructions.noHistory')}</Empty>
        ) : (
          <ol className="mt-3 space-y-4">
            {history.map((entry) => (
              <li key={`${entry.revision}-${entry.run_id}`} className="rounded-xl border border-control p-4">
                <h3 className="text-sm font-medium">{t('instructions.historyRevision', { revision: entry.revision })}</h3>
                <dl className="mt-2 space-y-2 text-sm">
                  <HistoryField label={t('instructions.analystLabel')} value={entry.analyst_id} />
                  <HistoryField label={t('instructions.instruction')} value={entry.instruction} />
                  {entry.context && <HistoryField label={t('instructions.context')} value={entry.context} />}
                  {entry.feedback && <HistoryField label={t('instructions.feedback')} value={entry.feedback} />}
                  <HistoryField label={t('instructions.runId')} value={entry.run_id} />
                  <div>
                    <dt className="text-xs text-muted">{t('instructions.recorded')}</dt>
                    <dd>
                      <time dateTime={entry.recorded_at}>{entry.recorded_at}</time>
                    </dd>
                  </div>
                </dl>
              </li>
            ))}
          </ol>
        )}
      </Panel>
    </div>
  )
}

function HistoryField({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className="whitespace-pre-wrap break-words">{value}</dd>
    </div>
  )
}

function errorMessage(error: Error, t: ReturnType<typeof useTranslation>['t']) {
  if (!(error instanceof ApiError)) return t('instructions.errors.failed')
  if (error.status === 0) return t('instructions.errors.offline')
  if (error.status === 403) return t('instructions.errors.analyst')
  if (error.status === 409) return t('instructions.errors.conflict')
  if (error.status === 422) return t('instructions.errors.validation')
  if (error.status === 504) return t('instructions.errors.timeout')
  return t('instructions.errors.failed')
}
