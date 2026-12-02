import createClient from 'openapi-fetch'

import type { paths } from './generated/intake'
import type { Language } from '../i18n'
import type { AcceptedCase, AnalysisStatus, AnalystInstruction, CaseListItem, ChatEvidence, ChatHistory, ChatReply, CaseStatus, IncidentCase, Investigation, ReviewDecision, StoredCase, ValidationIssue } from './types'

// status 0 means the request never got an answer, usually because the backend is down.
export class ApiError extends Error {
  readonly status: number
  readonly detail: string | ValidationIssue[]

  constructor(status: number, detail: string | ValidationIssue[]) {
    super(typeof detail === 'string' ? detail : `Request failed with ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
  }

  get issues(): ValidationIssue[] {
    return Array.isArray(this.detail) ? this.detail : []
  }
}

type Result<T> = { data?: T; error?: unknown; response: Response }

// The Vite dev proxy answers these with an empty body when the backend is not running.
// The backend's own 502 and 504 always carry a JSON detail, so they stay as they are.
const gatewayStatuses = [502, 503, 504]

async function unwrap<T>(request: Promise<Result<T>>): Promise<T> {
  let result: Result<T>
  try {
    result = await request
  } catch (cause) {
    // fetch rejects with a TypeError only when no answer arrived. Anything else, such as a
    // body that is not JSON, is a real fault and keeps its own error.
    if (cause instanceof TypeError) throw new ApiError(0, 'network')
    throw cause
  }
  const { data, error, response } = result
  if (response.ok) return data as T
  const detail = (error as { detail?: unknown } | undefined)?.detail
  const known = typeof detail === 'string' || Array.isArray(detail)
  if (!known && gatewayStatuses.includes(response.status)) throw new ApiError(0, 'network')
  throw new ApiError(response.status, known ? (detail as string | ValidationIssue[]) : response.statusText)
}

export function createApi(fetchImpl: typeof fetch = (...args) => globalThis.fetch(...args)) {
  const client = createClient<paths>({ baseUrl: globalThis.location?.origin ?? '', fetch: fetchImpl })
  const byId = (caseId: string) => ({ params: { path: { case_id: caseId } } })

  return {
    // Sends the analyst's text exactly as written. Re-serializing it would round integers above
    // 2^53 and drop duplicate keys inside raw_alert. The backend is the validator.
    submitCase: (json: string, language?: Language) =>
      unwrap<AcceptedCase>(
        client.POST('/api/v1/cases', {
          body: json as unknown as IncidentCase,
          bodySerializer: (body) => body as unknown as string,
          headers: { 'Content-Type': 'application/json' },
          params: { query: { language } },
        }),
      ),

    listCases: async () => {
      const list = await unwrap<CaseListItem[]>(client.GET('/api/v1/cases'))
      // A 200 that is not a list means something other than the backend answered.
      if (!Array.isArray(list)) throw new ApiError(502, 'The case list had an unexpected shape')
      return list
    },

    setCaseStatus: (caseId: string, status: CaseStatus) =>
      unwrap<CaseListItem>(client.PATCH('/api/v1/cases/{case_id}', { ...byId(caseId), body: { status } })),

    getCase: (caseId: string) =>
      unwrap(client.GET('/api/v1/cases/{case_id}', byId(caseId))) as Promise<StoredCase>,

    investigate: (caseId: string, signal?: AbortSignal, force = false, language?: Language) =>
      unwrap(client.POST('/api/v1/cases/{case_id}/investigate', { params: { path: { case_id: caseId }, query: { force, language } }, signal })) as Promise<Investigation>,

    getInvestigation: (caseId: string) =>
      unwrap(client.GET('/api/v1/cases/{case_id}/investigation', byId(caseId))) as Promise<Investigation>,

    getAnalysisStatus: (caseId: string) =>
      unwrap(client.GET('/api/v1/cases/{case_id}/analysis-status', byId(caseId))) as Promise<AnalysisStatus>,

    getMessages: (caseId: string) =>
      unwrap(client.GET('/api/v1/cases/{case_id}/messages', byId(caseId))) as Promise<ChatHistory>,

    getChatEvidence: (caseId: string) =>
      unwrap(client.GET('/api/v1/cases/{case_id}/chat-evidence', byId(caseId))) as Promise<ChatEvidence>,

    // The backend checks that the header and the body name the same analyst.
    sendMessage: (caseId: string, analyst: string, message: string, evidenceRefs: string[], language?: Language) =>
      unwrap(
        client.POST('/api/v1/cases/{case_id}/messages', {
          params: { path: { case_id: caseId }, query: { language }, header: { 'X-Analyst-Id': analyst } },
          body: { analyst_id: analyst, message, evidence_refs: evidenceRefs },
        }),
      ) as Promise<ChatReply>,

    review: (caseId: string, decision: ReviewDecision) =>
      unwrap(client.POST('/api/v1/cases/{case_id}/review', { ...byId(caseId), body: decision })) as Promise<Investigation>,

    submitInstruction: (caseId: string, instruction: AnalystInstruction) =>
      unwrap(
        client.POST('/api/v1/cases/{case_id}/instructions', {
          params: {
            path: { case_id: caseId },
            header: { 'X-Analyst-Id': instruction.analyst_id },
          },
          body: instruction,
        }),
      ) as Promise<Investigation>,
  }
}

export type Api = ReturnType<typeof createApi>

export const api = createApi()
