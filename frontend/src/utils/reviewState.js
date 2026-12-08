export function isReviewed(reviews, item) {
  const oldFingerprint = JSON.stringify([item.requirement, item.category, item.status, item.source_quote, item.source_type, item.user_answer, item.clarification_status, item.ambiguity_reason])
  return reviews[item.id] === JSON.stringify(item) || reviews[item.id] === oldFingerprint
}

export function setReviewed(reviews, item, checked) {
  const next = { ...reviews }
  if (checked) next[item.id] = JSON.stringify(item)
  else delete next[item.id]
  return next
}
