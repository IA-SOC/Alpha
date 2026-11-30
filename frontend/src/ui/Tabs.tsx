import { type KeyboardEvent, type ReactNode, useCallback, useEffect, useRef, useState } from 'react'

export interface Tab {
  id: string
  label: string
  content: ReactNode
}

interface TabsProps {
  label: string
  tabs: Tab[]
  selected: string
  onSelect: (id: string) => void
}

// WAI-ARIA tabs with automatic activation: arrows, Home and End move and select at once.
// From the md breakpoint up the row wraps, so every tab is visible and there is no scrollbar.
// On a phone the row slides sideways inside itself, never the page, with the scrollbar hidden
// and a fade on the right edge while more tabs are out of view.
export function Tabs({ label, tabs, selected, onSelect }: TabsProps) {
  const buttons = useRef<(HTMLButtonElement | null)[]>([])
  const row = useRef<HTMLDivElement>(null)
  const [moreAfter, setMoreAfter] = useState(false)
  const current = Math.max(
    0,
    tabs.findIndex((tab) => tab.id === selected),
  )

  const measure = useCallback(() => {
    const element = row.current
    if (!element) return
    // One pixel of slack, because browsers round scroll positions on zoomed screens.
    setMoreAfter(element.scrollLeft + element.clientWidth < element.scrollWidth - 1)
  }, [])

  useEffect(() => {
    measure()
    if (typeof ResizeObserver === 'undefined' || !row.current) return
    const observer = new ResizeObserver(measure)
    observer.observe(row.current)
    return () => observer.disconnect()
  }, [measure, tabs.length])

  function onKeyDown(event: KeyboardEvent) {
    const last = tabs.length - 1
    const next = { ArrowRight: current + 1, ArrowLeft: current - 1, Home: 0, End: last }[event.key]
    if (next === undefined) return
    event.preventDefault()
    const index = next < 0 ? last : next > last ? 0 : next
    onSelect(tabs[index].id)
    const button = buttons.current[index]
    button?.focus()
    // On a phone the chosen tab may sit outside the visible part of the row.
    button?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' })
  }

  return (
    <div>
      <div className="relative">
        <div
          ref={row}
          role="tablist"
          aria-label={label}
          onKeyDown={onKeyDown}
          onScroll={measure}
          className="flex gap-x-6 overflow-x-auto border-b border-rule [scrollbar-width:none] md:flex-wrap md:overflow-visible [&::-webkit-scrollbar]:hidden"
        >
          {tabs.map((tab, index) => {
            const active = index === current
            return (
              <button
                key={tab.id}
                ref={(element) => {
                  buttons.current[index] = element
                }}
                type="button"
                role="tab"
                id={`tab-${tab.id}`}
                aria-selected={active}
                // Only the selected panel is rendered, so only its tab points at it.
                aria-controls={active ? `panel-${tab.id}` : undefined}
                tabIndex={active ? 0 : -1}
                onClick={() => onSelect(tab.id)}
                className={`-mb-px flex-none whitespace-nowrap border-b-2 py-3 text-sm font-medium ${
                  active ? 'border-aligo-blanco text-aligo-blanco' : 'border-transparent text-muted hover:text-aligo-blanco'
                }`}
              >
                {tab.label}
              </button>
            )
          })}
        </div>
        {moreAfter && (
          <div
            data-testid="tabs-more-after"
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 w-10 bg-gradient-to-l from-aligo-negro md:hidden"
          />
        )}
      </div>
      <div role="tabpanel" id={`panel-${tabs[current].id}`} aria-labelledby={`tab-${tabs[current].id}`} tabIndex={0} className="pt-6 focus-visible:outline-offset-4">
        {tabs[current].content}
      </div>
    </div>
  )
}
