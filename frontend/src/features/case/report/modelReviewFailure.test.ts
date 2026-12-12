import { describe, expect, it } from 'vitest'

import type { ModelReview } from '../../../api/types'
import { modelReviewFailure } from './modelReviewFailure'

const failed = (outcomes: string[], error = 'RuntimeError: boom'): ModelReview => ({
  status: 'error',
  provider: 'gemini',
  error,
  attempts: outcomes.map((outcome) => ({ model: 'gemini-3.6-flash', outcome })),
})

describe('modelReviewFailure', () => {
  it('says Gemini is not set up when the provider is unavailable', () => {
    expect(modelReviewFailure({ status: 'unavailable', error: 'GEMINI_API_KEY es obligatoria para Gemini' })).toBe('notConfigured')
  })

  it.each([['timeout'], ['http_504'], ['http_408']])('treats %s as no answer in time', (outcome) => {
    expect(modelReviewFailure(failed(['http_503', outcome]))).toBe('timeout')
  })

  it('treats the 400 for a deadline that is too short as a timeout', () => {
    const error = "ClientError: 400 INVALID_ARGUMENT. {'error': {'message': 'Manually set deadline 6s is too short'}}"
    expect(modelReviewFailure(failed(['http_503', 'http_503', 'http_400'], error))).toBe('timeout')
    expect(modelReviewFailure({ status: 'error', error: 'TimeoutError: ' })).toBe('timeout')
  })

  it.each([['http_503'], ['http_429'], ['http_500'], ['http_502'], ['connection']])('treats %s as Gemini being busy', (outcome) => {
    expect(modelReviewFailure(failed(['ok', outcome]))).toBe('busy')
  })

  it('says the answer could not be read when Gemini broke the format', () => {
    expect(modelReviewFailure(failed(['invalid_response']))).toBe('unreadable')
    expect(modelReviewFailure({ status: 'error', error: 'InvalidModelResponse: not JSON' })).toBe('unreadable')
  })

  it('falls back to a generic error for anything else', () => {
    expect(modelReviewFailure(failed(['error']))).toBe('other')
    expect(modelReviewFailure(failed(['http_400'], 'ClientError: 400 API key not valid'))).toBe('other')
    expect(modelReviewFailure({ status: 'error' })).toBe('other')
  })
})
