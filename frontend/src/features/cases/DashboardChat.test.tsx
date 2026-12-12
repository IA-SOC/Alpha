import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { CaseListItem, ChatMessage } from '../../api/types'
import { fakeBackend, json } from '../../test/backend'
import { sampleCase, sampleInvestigation } from '../../test/fixtures'
import { renderApp } from '../../test/render'

const summary = { status: 'pending_review', revision: 1, run_id: sampleInvestigation.run_id, review_status: 'pending' }

const first: CaseListItem = {
  case_id: sampleInvestigation.case_id,
  submitted_case_id: 'WAZUH-0001',
  status: 'open',
  created_at: '2026-11-10T08:30:00Z',
  investigation: summary,
}
const second: CaseListItem = {
  case_id: '44444444-4444-4444-8444-444444444444',
  submitted_case_id: 'ELASTIC-0009',
  status: 'open',
  created_at: '2026-11-09T08:30:00Z',
  investigation: { ...summary, run_id: 'run-second' },
}
const fresh: CaseListItem = {
  case_id: '55555555-5555-4555-8555-555555555555',
  submitted_case_id: 'WAZUH-0003',
  status: 'open',
  created_at: '2026-11-08T08:30:00Z',
  investigation: null,
}

const message = (content: string, role: ChatMessage['role'] = 'user'): ChatMessage => ({
  role,
  analyst_id: role === 'user' ? 'Test Analyst' : undefined,
  content,
  evidence_refs: [],
  created_at: '2026-11-29T09:00:00+00:00',
})

// Each case keeps its own thread, like app/services/chat_service.py, and a POST adds the
// question and Gemini's answer to that case only.
function backendWith(threads: Record<string, ChatMessage[]>) {
  const routes: Record<string, Response | (() => Response)> = {
    'GET /api/v1/cases': json(200, [first, second, fresh]),
    [`GET /api/v1/cases/${fresh.case_id}/investigation`]: json(404, { detail: 'No investigation for this case' }),
  }
  for (const item of [first, second]) {
    const base = `/api/v1/cases/${item.case_id}`
    const investigation = { ...sampleInvestigation, case_id: item.case_id, run_id: item.investigation!.run_id }
    routes[`GET ${base}`] = json(200, { case_id: item.case_id, submitted_case: sampleCase })
    routes[`GET ${base}/investigation`] = json(200, investigation)
    routes[`GET ${base}/chat-evidence`] = json(200, { case_id: item.case_id, evidence: {} })
    routes[`GET ${base}/messages`] = () => json(200, { case_id: item.case_id, messages: threads[item.case_id] })
    routes[`POST ${base}/messages`] = () => {
      const answer = message(`Answer for ${item.submitted_case_id}`, 'assistant')
      threads[item.case_id] = [...threads[item.case_id], message('What changed?'), answer]
      return json(200, { case_id: item.case_id, message: answer })
    }
  }
  return fakeBackend(routes)
}

const chatRegion = () => screen.getByRole('region', { name: /^Chat about/ })
const threadTexts = async () =>
  within(await within(chatRegion()).findByRole('list', { name: 'Conversation' }))
    .getAllByRole('article')
    .map((article) => article.querySelector('p')?.textContent)

afterEach(() => vi.unstubAllGlobals())

describe('Chat on the dashboard', () => {
  it('opens the chat of the picked case under the list', async () => {
    backendWith({ [first.case_id]: [message('Is this a brute force?')], [second.case_id]: [] })
    const user = userEvent.setup()
    renderApp('/cases')

    await user.click(await screen.findByRole('button', { name: 'Open the chat: WAZUH-0001' }))

    expect(screen.getByRole('heading', { level: 2, name: 'Chat about WAZUH-0001' })).toHaveFocus()
    expect(await threadTexts()).toEqual(['Is this a brute force?'])
    expect(screen.getByRole('button', { name: 'Open the chat: WAZUH-0001' })).toHaveAttribute('aria-pressed', 'true')
    // Still on the dashboard: the case list stays on screen.
    expect(screen.getByRole('heading', { level: 1, name: 'Cases' })).toBeInTheDocument()
    expect(screen.getByRole('table')).toBeInTheDocument()
  })

  it('switches between cases without mixing their conversations', async () => {
    backendWith({
      [first.case_id]: [message('Only about the first case')],
      [second.case_id]: [message('Only about the second case')],
    })
    const user = userEvent.setup()
    renderApp('/cases')

    await user.click(await screen.findByRole('button', { name: 'Open the chat: WAZUH-0001' }))
    expect(await threadTexts()).toEqual(['Only about the first case'])
    await user.type(within(chatRegion()).getByRole('textbox', { name: 'Your question' }), 'A draft for the first case')

    await user.click(screen.getByRole('button', { name: 'Open the chat: ELASTIC-0009' }))
    expect(screen.getByRole('heading', { level: 2, name: 'Chat about ELASTIC-0009' })).toBeInTheDocument()
    expect(await threadTexts()).toEqual(['Only about the second case'])
    // The draft belonged to the other case, so it does not follow.
    expect(within(chatRegion()).getByRole('textbox', { name: 'Your question' })).toHaveValue('')

    // Both reports are cached now, so going back swaps the case without any loading step.
    await user.type(within(chatRegion()).getByRole('textbox', { name: 'Your question' }), 'A draft for the second case')
    await user.click(screen.getByRole('button', { name: 'Open the chat: WAZUH-0001' }))
    expect(await threadTexts()).toEqual(['Only about the first case'])
    expect(within(chatRegion()).getByRole('textbox', { name: 'Your question' })).toHaveValue('')
  })

  it('sends to the picked case only and the case page shows the same thread', async () => {
    const threads = { [first.case_id]: [] as ChatMessage[], [second.case_id]: [message('Untouched')] }
    const backend = backendWith(threads)
    const user = userEvent.setup()
    renderApp(`/cases?case=${second.case_id}`)

    const region = await screen.findByRole('region', { name: 'Chat about ELASTIC-0009' })
    const box = await within(region).findByRole('textbox', { name: 'Your question' })
    await user.type(box, 'What changed?')
    await user.click(within(chatRegion()).getByRole('button', { name: 'Send' }))

    expect(await within(chatRegion()).findByText('Answer for ELASTIC-0009')).toBeInTheDocument()
    expect(backend.calls(`POST /api/v1/cases/${second.case_id}/messages`)).toBe(1)
    expect(backend.calls(`POST /api/v1/cases/${first.case_id}/messages`)).toBe(0)
    expect(threads[first.case_id]).toEqual([])

    await user.click(within(chatRegion()).getByRole('link', { name: 'Open in the case' }))
    const tab = await screen.findByRole('region', { name: 'Ask Gemini about this case' })
    expect(within(tab).getByText('Answer for ELASTIC-0009')).toBeInTheDocument()
    expect(within(tab).getByText('Untouched')).toBeInTheDocument()
  })

  it('says the chat waits for the investigation on a case the agent has not run', async () => {
    backendWith({ [first.case_id]: [], [second.case_id]: [] })
    const user = userEvent.setup()
    renderApp('/cases')

    await user.click(await screen.findByRole('button', { name: 'Open the chat: WAZUH-0003' }))

    expect(await within(chatRegion()).findByText(/opens once the agent has investigated/)).toBeInTheDocument()
    expect(within(chatRegion()).getByRole('link', { name: 'Open the case' })).toHaveAttribute('href', `/cases/${fresh.case_id}`)
  })

  it('closes the chat and keeps the status filter', async () => {
    backendWith({ [first.case_id]: [], [second.case_id]: [] })
    const user = userEvent.setup()
    const { router } = renderApp(`/cases?status=open&case=${first.case_id}`)

    await user.click(await within(await screen.findByRole('region', { name: /^Chat about/ })).findByRole('button', { name: 'Close the chat' }))

    expect(screen.queryByRole('region', { name: /^Chat about/ })).not.toBeInTheDocument()
    expect(router.state.location.search).toBe('?status=open')
  })
})
