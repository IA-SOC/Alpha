import { expect, it } from 'vitest'

import { priorityTone } from './tone'

it('colors only the priorities that need attention first', () => {
  expect(priorityTone('urgent')).toBe('urgent')
  expect(priorityTone('high')).toBe('high')
  expect(priorityTone('medium')).toBe('medium')
  expect(priorityTone('low')).toBe('neutral')
  expect(priorityTone('something new')).toBe('neutral')
})
