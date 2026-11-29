import { expect, it } from 'vitest'

// Fails on purpose to prove main refuses a PR whose frontend check is red. Never merge this.
it('blocks the merge when the frontend check fails', () => {
  expect(1).toBe(2)
})
