import type { ModelReview } from '../../../api/types'

// Why Gemini's second opinion is missing, in words an analyst can act on. The raw provider error
// stays available as technical detail, but the default view only shows one of these.
export type ModelReviewFailure = 'notConfigured' | 'timeout' | 'busy' | 'unreadable' | 'other'

const TIMEOUT = new Set(['timeout', 'http_408', 'http_504'])
const BUSY = new Set(['http_429', 'http_500', 'http_502', 'http_503', 'connection'])

// Outcomes come from agent/llm.py: ok, http_<status>, timeout, connection, invalid_response or error.
// The last failed attempt decides, since it is the one that ended the review.
export function modelReviewFailure(review: ModelReview): ModelReviewFailure {
  if (review.status === 'unavailable') return 'notConfigured'
  const error = review.error ?? ''
  const failed = (review.attempts ?? []).filter((attempt) => attempt.outcome !== 'ok')
  const last = failed.at(-1)?.outcome

  // Gemini refuses a request whose own deadline is too short with a 400, so that is a timeout too.
  if ((last && TIMEOUT.has(last)) || /deadline/i.test(error) || error.startsWith('TimeoutError')) return 'timeout'
  if (last && BUSY.has(last)) return 'busy'
  if (last === 'invalid_response' || error.startsWith('InvalidModelResponse')) return 'unreadable'
  return 'other'
}
