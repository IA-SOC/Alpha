import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import i18n from '../../i18n'
import { sampleCase } from '../../test/fixtures'
import { renderApp } from '../../test/render'

// Bodies copied from the real backend's answers to the same requests.
const accepted = {
  case_id: '1b5f7505-6433-430d-9f1f-aba1da31d5a2',
  submitted_case_id: 'SPRINT2-DEMO-001',
  status: 'accepted',
}
const duplicate = {
  detail: [
    { rule: 'VR-04', loc: ['body', 'case_id'], msg: 'This submitted case_id has already been accepted', type: 'case_id_conflict' },
  ],
}

const jsonHeaders = { 'Content-Type': 'application/json' }

// The returned mock sees only the case requests. The sidebar's case list gets an empty list.
function backendAnswers(status: number, body: unknown) {
  const fetch = vi.fn<typeof globalThis.fetch>().mockImplementation(
    async () => new Response(JSON.stringify(body), { status, headers: jsonHeaders }),
  )
  vi.stubGlobal(
    'fetch',
    vi.fn<typeof globalThis.fetch>(async (input, init) => {
      const request = input as Request
      const isList = request.method === 'GET' && new URL(request.url).pathname === '/api/v1/cases'
      return isList ? new Response('[]', { status: 200, headers: jsonHeaders }) : fetch(input, init)
    }),
  )
  return fetch
}

async function pasteAndSubmit(text: string) {
  const user = userEvent.setup()
  renderApp('/cases/new')
  await user.click(screen.getByLabelText('Case JSON'))
  await user.paste(text)
  await user.click(screen.getByRole('button', { name: 'Submit case' }))
  return user
}

afterEach(async () => {
  vi.unstubAllGlobals()
  await i18n.changeLanguage('en')
})

describe('New case', () => {
  it('lists what the backend requires before anything is submitted', () => {
    renderApp('/cases/new')
    expect(screen.getByRole('heading', { name: 'What the backend checks' })).toBeInTheDocument()
    expect(screen.getByText('schema_version')).toBeInTheDocument()
    expect(screen.getByText('raw_alert')).toBeInTheDocument()
  })

  it('sends a valid case and shows its application ID on 201', async () => {
    const fetch = backendAnswers(201, accepted)

    await pasteAndSubmit(JSON.stringify(sampleCase, null, 2))

    expect(await screen.findByRole('heading', { name: 'Case accepted' })).toHaveFocus()
    expect(screen.getByText(accepted.case_id)).toBeInTheDocument()
    expect(screen.getByText(/SPRINT2-DEMO-001 is stored/)).toBeInTheDocument()
    expect(await (fetch.mock.calls[0][0] as Request).json()).toEqual(sampleCase)
  })

  it('explains a duplicate on 409', async () => {
    backendAnswers(409, duplicate)

    await pasteAndSubmit(JSON.stringify(sampleCase))

    expect(await screen.findByRole('heading', { name: 'This case was already submitted' })).toBeInTheDocument()
  })

  it('lists every 422 issue with its rule and field, and shows it in the JSON', async () => {
    const text = '{\n  "schema_version": "1.0",\n  "case_id": "X-1",\n  "alerts": [\n    { "alert_id": "a", "source_system": "splunk", "raw_alert": {} }\n  ]\n}'
    backendAnswers(422, {
      detail: [
        { rule: 'VR-05', loc: ['body', 'submitted_at'], msg: 'Field required', type: 'missing' },
        { rule: 'VR-13', loc: ['body', 'alerts', 0, 'source_system'], msg: "Input should be 'elastic' or 'wazuh'", type: 'enum' },
      ],
    })

    const user = await pasteAndSubmit(text)

    expect(await screen.findByRole('heading', { name: '2 problems to fix' })).toBeInTheDocument()
    const issues = screen.getAllByRole('listitem').filter((item) => item.textContent?.includes('VR-'))
    expect(issues).toHaveLength(2)
    expect(within(issues[1]).getByText('alerts[0].source_system')).toBeInTheDocument()

    await user.click(within(issues[1]).getByRole('button', { name: 'Show in JSON' }))
    const editor = screen.getByLabelText<HTMLTextAreaElement>('Case JSON')
    expect(editor).toHaveFocus()
    expect(text.slice(editor.selectionStart, editor.selectionEnd)).toBe('"source_system": "splunk"')
  })

  it('stops invalid JSON before it reaches the backend', async () => {
    const fetch = backendAnswers(201, accepted)

    await pasteAndSubmit('{\n  "case_id": "X-1",\n}')

    expect(screen.getByText('This is not valid JSON. Check line 3, column 1.')).toBeInTheDocument()
    expect(screen.getByLabelText('Case JSON')).toHaveAttribute('aria-invalid', 'true')
    expect(fetch).not.toHaveBeenCalled()
  })

  it('asks for a case when the editor is empty', async () => {
    const fetch = backendAnswers(201, accepted)

    await pasteAndSubmit('')

    expect(screen.getByText('Paste or upload a case first.')).toBeInTheDocument()
    expect(fetch).not.toHaveBeenCalled()
  })

  it('says the backend is down when the request never gets an answer', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))

    await pasteAndSubmit(JSON.stringify(sampleCase))

    expect(await screen.findByRole('heading', { name: "Can't reach the backend" })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('loads an uploaded file into the editor', async () => {
    const user = userEvent.setup()
    renderApp('/cases/new')
    const file = new File([JSON.stringify(sampleCase)], 'case.json', { type: 'application/json' })

    await user.upload(screen.getByLabelText('Upload JSON file'), file)

    expect(screen.getByLabelText<HTMLTextAreaElement>('Case JSON').value).toBe(JSON.stringify(sampleCase))
    expect(screen.getByText('Loaded case.json')).toBeInTheDocument()
  })

  it('clears an accepted result as soon as the text changes', async () => {
    backendAnswers(201, accepted)
    const user = await pasteAndSubmit(JSON.stringify(sampleCase))
    await screen.findByRole('heading', { name: 'Case accepted' })

    await user.type(screen.getByLabelText('Case JSON'), ' ')

    expect(screen.queryByRole('heading', { name: 'Case accepted' })).not.toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'What the backend checks' })).toBeInTheDocument()
  })

  it('keeps the 422 list while fixing, marked as older than the text', async () => {
    backendAnswers(422, { detail: [{ rule: 'VR-05', loc: ['body', 'submitted_at'], msg: 'Field required', type: 'missing' }] })
    const user = await pasteAndSubmit('{"case_id": "X-1"}')
    await screen.findByRole('heading', { name: '1 problem to fix' })

    await user.type(screen.getByLabelText('Case JSON'), ' ')

    expect(screen.getByRole('heading', { name: '1 problem to fix' })).toBeInTheDocument()
    expect(screen.getByText('You changed the case after this check. Submit again to recheck it.')).toBeInTheDocument()
  })

  it('still explains a 422 that lists no issues', async () => {
    backendAnswers(422, { detail: [] })

    await pasteAndSubmit(JSON.stringify(sampleCase))

    expect(await screen.findByRole('heading', { name: 'The backend answered 422' })).toBeInTheDocument()
    expect(screen.getByText('It sent no details. The backend terminal log should say more.')).toBeInTheDocument()
  })

  it.each(['en', 'es'] as const)('sends language=%s when submitting a case', async (language) => {
    await i18n.changeLanguage(language)
    const fetch = backendAnswers(201, accepted)
    const user = userEvent.setup()
    renderApp('/cases/new')
    await user.click(screen.getByLabelText(language === 'en' ? 'Case JSON' : 'JSON del caso'))
    await user.paste(JSON.stringify(sampleCase))
    await user.click(screen.getByRole('button', { name: language === 'en' ? 'Submit case' : 'Enviar caso' }))

    await screen.findByRole('heading', { name: language === 'en' ? 'Case accepted' : 'Caso aceptado' })
    const request = fetch.mock.calls[0][0] as Request
    expect(new URL(request.url).searchParams.get('language')).toBe(language)
    expect(await request.clone().json()).toEqual(sampleCase)
  })
})
