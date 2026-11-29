import { useQueries } from '@tanstack/react-query'

import { api } from '../../api/client'
import type { CaseListItem, StoredCase } from '../../api/types'
import { isCritical } from '../case/report/severity'

export interface CriticalCounts {
  // Critical alerts inside closed cases, so an analyst already dealt with them.
  handled: number
  // Open cases that hold at least one critical alert.
  openCases: number
}

export function countCritical(cases: CaseListItem[], stored: Map<string, StoredCase>): CriticalCounts {
  let handled = 0
  let openCases = 0
  for (const item of cases) {
    const alerts = stored.get(item.case_id)?.submitted_case.alerts ?? []
    const critical = alerts.filter((alert) => isCritical(alert.raw_alert)).length
    if (item.status === 'closed') handled += critical
    else if (critical > 0) openCases += 1
  }
  return { handled, openCases }
}

export type CriticalState =
  | { state: 'loading' }
  | { state: 'failed' }
  | { state: 'ready'; counts: CriticalCounts }

// The case list carries no severity, so each stored case is read once. The key matches the case
// page, so opening a case after the dashboard costs no second request.
export function useCriticalCounts(cases: CaseListItem[]): CriticalState {
  return useQueries({
    queries: cases.map((item) => ({
      queryKey: ['case', item.case_id],
      queryFn: () => api.getCase(item.case_id),
      staleTime: Infinity, // A submitted case never changes once stored.
    })),
    combine: (results): CriticalState => {
      if (results.some((result) => result.isError)) return { state: 'failed' }
      if (results.some((result) => result.isPending)) return { state: 'loading' }
      const stored = new Map(results.map((result, index) => [cases[index].case_id, result.data!]))
      return { state: 'ready', counts: countCritical(cases, stored) }
    },
  })
}
