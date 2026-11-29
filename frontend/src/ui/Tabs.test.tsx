import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'

import { type Tab, Tabs } from './Tabs'

const tabs: Tab[] = ['Agent', 'Chat', 'Summary', 'Timeline'].map((name) => ({
  id: name.toLowerCase(),
  label: name,
  content: <p>{name} panel</p>,
}))

function Harness() {
  const [selected, setSelected] = useState('agent')
  return <Tabs label="Report sections" tabs={tabs} selected={selected} onSelect={setSelected} />
}

// jsdom has no layout, so the row's scroll sizes are set by hand to act like a narrow phone.
function sizeRow(row: HTMLElement, { scrollWidth, clientWidth, scrollLeft }: Record<string, number>) {
  Object.defineProperty(row, 'scrollWidth', { configurable: true, value: scrollWidth })
  Object.defineProperty(row, 'clientWidth', { configurable: true, value: clientWidth })
  row.scrollLeft = scrollLeft
  fireEvent.scroll(row)
}

describe('Tabs', () => {
  it('moves and selects with the arrow keys, Home and End, wrapping at both ends', async () => {
    const user = userEvent.setup()
    render(<Harness />)

    await user.click(screen.getByRole('tab', { name: 'Agent' }))
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Chat' })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Chat panel')

    await user.keyboard('{End}')
    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Agent' })).toHaveAttribute('aria-selected', 'true')
    await user.keyboard('{ArrowLeft}')
    expect(screen.getByRole('tab', { name: 'Timeline' })).toHaveAttribute('aria-selected', 'true')
    await user.keyboard('{Home}')
    expect(screen.getByRole('tab', { name: 'Agent' })).toHaveAttribute('aria-selected', 'true')
  })

  it('shows the edge fade only while more tabs are out of view on the right', () => {
    render(<Harness />)
    const row = screen.getByRole('tablist')

    sizeRow(row, { scrollWidth: 600, clientWidth: 320, scrollLeft: 0 })
    expect(screen.getByTestId('tabs-more-after')).toBeInTheDocument()

    sizeRow(row, { scrollWidth: 600, clientWidth: 320, scrollLeft: 280 })
    expect(screen.queryByTestId('tabs-more-after')).not.toBeInTheDocument()
  })

  it('shows no fade when every tab fits', () => {
    render(<Harness />)
    sizeRow(screen.getByRole('tablist'), { scrollWidth: 500, clientWidth: 500, scrollLeft: 0 })
    expect(screen.queryByTestId('tabs-more-after')).not.toBeInTheDocument()
  })

  it('hides the scrollbar and wraps the row from the md breakpoint up', () => {
    render(<Harness />)
    const row = screen.getByRole('tablist')
    // Layout is not measurable in jsdom; this guards the classes that remove the desktop scrollbar.
    expect(row.className).toContain('[scrollbar-width:none]')
    expect(row.className).toContain('[&::-webkit-scrollbar]:hidden')
    expect(row.className).toContain('md:flex-wrap')
    expect(row.className).toContain('md:overflow-visible')
  })
})
