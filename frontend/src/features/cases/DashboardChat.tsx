import { useQuery } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { api, ApiError } from '../../api/client'
import type { CaseListItem } from '../../api/types'
import { TextButton, textActionClass } from '../../ui/buttons'
import { ChatTab } from '../case/chat/ChatTab'

const answered = (error: Error | null) => error instanceof ApiError && error.status >= 400 && error.status < 500

// The chat of the case picked in the list, right under it. It is the same ChatTab the case page
// shows, on the same query keys, so a message sent here is already there and the other way round.
export function DashboardChat({ item, onClose }: { item: CaseListItem; onClose: () => void }) {
  const { t } = useTranslation()
  const heading = useRef<HTMLHeadingElement>(null)
  const investigation = useQuery({
    queryKey: ['investigation', item.case_id],
    queryFn: () => api.getInvestigation(item.case_id),
    retry: (count, error) => count < 2 && !answered(error),
  })
  // Picking a case moves the reader to its chat, which may sit below a long list.
  useEffect(() => {
    heading.current?.focus()
    heading.current?.scrollIntoView?.({ block: 'start' })
  }, [item.case_id])

  let body
  if (investigation.data) body = <ChatTab key={item.case_id} investigation={investigation.data} />
  else if (investigation.isPending) body = <p className="text-sm text-muted">{t('cases.chat.loading')}</p>
  else if (answered(investigation.error))
    body = (
      <p className="rounded-xl border border-dashed border-control px-4 py-3 text-sm text-muted">
        {t('cases.chat.notInvestigated')}{' '}
        <Link to={`/cases/${item.case_id}`} className={textActionClass}>
          {t('cases.chat.openCase')}
        </Link>
      </p>
    )
  else
    body = (
      <div role="alert" className="border-l-4 border-state-error pl-4">
        <p className="text-sm">{t('cases.chat.failed')}</p>
        <TextButton onClick={() => void investigation.refetch()} className="mt-2">
          {t('cases.error.retry')}
        </TextButton>
      </div>
    )

  return (
    <section aria-labelledby="dashboard-chat-title" className="mt-8 scroll-mt-6 border-t border-rule pt-6">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-3">
        <h2 id="dashboard-chat-title" ref={heading} tabIndex={-1} className="text-lg break-all">
          {t('cases.chat.title', { id: item.submitted_case_id })}
        </h2>
        <div className="flex items-baseline gap-4">
          <Link to={`/cases/${item.case_id}?tab=chat`} className={textActionClass}>
            {t('cases.chat.openFull')}
          </Link>
          <TextButton onClick={onClose}>{t('cases.chat.close')}</TextButton>
        </div>
      </div>
      {body}
    </section>
  )
}
