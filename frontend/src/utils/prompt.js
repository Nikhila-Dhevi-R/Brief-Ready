export function confirmedPrompt(requirements) {
  const groups = new Map()
  for (const item of requirements || []) {
    if (item.status !== 'Confirmed') continue
    const category = item.category?.trim() || 'Requirements'
    if (!groups.has(category)) groups.set(category, [])
    const fact = item.source_type === 'user_clarification' ? item.user_answer : (item.source_quote || item.requirement)
    if (fact?.trim()) groups.get(category).push(fact.trim())
  }
  const sections = [...groups].filter(([, items]) => items.length).map(([heading, items]) => `## ${heading}\n${items.map(item => `- ${item}`).join('\n')}`).join('\n\n')
  return sections ? `Create the project using these details:\n\n${sections}` : ''
}
