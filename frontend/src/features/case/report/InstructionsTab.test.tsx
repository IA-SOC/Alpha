import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { Investigation } from '../../../api/types'
import { fakeBackend, json } from '../../../test/backend'
import { sampleCase, sampleInvestigation } from '../../../test/fixtures'
import { renderApp } from '../../../test/render'

const caseId = sampleInvestigation.case_id
const base = `/api/v1/cases/${caseId}`

function open(answers: Record<string, Response | (() => Response)> = {}) {
  const backend = fakeBackend({
    [`GET ${base}`]: json(200, { case_id: caseId, submitted_case: sampleCase }),
    [`GET ${base}/investigation`]: json(200, sampleInvestigation),
    ...answers,
  })
  renderApp(`/cases/${caseId}?tab=instructions`)
  return backend
}

function updatedInvestigation(): Investigation {
  const updated = structuredClone(sampleInvestigation)
  updated.run_id = 'follow-up-run'
  updated.revision = 2
  updated.report.executive_summary = 'The updated analysis focuses on the finance server.'
  updated.report.hypotheses[0].statement = 'The finance server was targeted.'
  updated.instruction_history = [{
    analyst_id: 'Test Analyst',
    instruction: 'Focus on the finance server.',
    context: 'It hosts the finance application.',
    feedback: 'The previous scope was too broad.',
    revision: 2,
    run_id: 'follow-up-run',
    recorded_at: '2026-11-29T18:00:00Z',
  }]
  return updated
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Investigation instructions', () => {
  it('submits analyst guidance and shows the updated analysis and traceable history', async () => {
    const updated = updatedInvestigation()
    const backend = open({
      [`POST ${base}/instructions`]: json(200, updated),
    })
    const user = userEvent.setup()

    await screen.findByRole('heading', { name: 'Guide the investigation' })
    await user.click(screen.getByRole('textbox', { name: 'Instruction for the agent' }))
    await user.paste('Focus on the finance server.')
    await user.click(screen.getByRole('textbox', { name: 'Additional context (optional)' }))
    await user.paste('It hosts the finance application.')
    await user.click(screen.getByRole('textbox', { name: 'Feedback on the previous analysis (optional)' }))
    await user.paste('The previous scope was too broad.')
    await user.click(screen.getByRole('button', { name: 'Run updated analysis' }))

    expect(await screen.findByText('The updated analysis focuses on the finance server.')).toBeInTheDocument()
    expect(screen.getByText('The finance server was targeted.')).toBeInTheDocument()
    expect(screen.getByText('The investigation was updated and saved as revision 2.')).toBeInTheDocument()
    expect(screen.getByText('Revision 2')).toBeInTheDocument()
    expect(screen.getAllByText('follow-up-run')).toHaveLength(2)
    expect(screen.getAllByText('Test Analyst')).toHaveLength(2)
    expect(screen.getByText('The previous scope was too broad.')).toBeInTheDocument()

    const request = backend.fetch.mock.calls
      .map(([input]) => input as Request)
      .find((item) => new URL(item.url).pathname.endsWith('/instructions'))
    expect(request?.headers.get('X-Analyst-Id')).toBe('Test Analyst')
    await expect(request?.clone().json()).resolves.toEqual({
      analyst_id: 'Test Analyst',
      instruction: 'Focus on the finance server.',
      context: 'It hosts the finance application.',
      feedback: 'The previous scope was too broad.',
      revision: 1,
    })
  })

  it('handles a stale revision and lets the analyst reload before retrying', async () => {
    const backend = open({
      [`POST ${base}/instructions`]: json(409, { detail: 'The investigation revision has changed; reload' }),
    })
    const user = userEvent.setup()

    await screen.findByRole('heading', { name: 'Guide the investigation' })
    await user.type(screen.getByRole('textbox', { name: 'Instruction for the agent' }), 'Recheck the host.')
    await user.click(screen.getByRole('button', { name: 'Run updated analysis' }))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'This investigation changed after it was loaded. Reload the latest revision before submitting.',
    )
    expect(screen.getByRole('alert')).toHaveTextContent('The investigation revision has changed; reload')
    await user.click(screen.getByRole('button', { name: 'Reload latest investigation' }))

    await waitFor(() => expect(backend.calls(`GET ${base}/investigation`)).toBe(2))
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(backend.calls(`POST ${base}/instructions`)).toBe(1)
  })
})
