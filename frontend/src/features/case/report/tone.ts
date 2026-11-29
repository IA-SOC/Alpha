export type ChipTone = 'neutral' | 'ai' | 'rules' | 'urgent' | 'high' | 'medium'

// Urgent and high share the strong red, medium is amber and low stays neutral, so color only
// ever points at what needs attention first.
export function priorityTone(priority: string): ChipTone {
  return priority === 'urgent' || priority === 'high' || priority === 'medium' ? priority : 'neutral'
}
