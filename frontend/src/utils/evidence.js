/** Return only an actual matching substring from the original request. */
export function findEvidence(original, quote) {
  if (!original || !quote) return null
  const offset = original.toLocaleLowerCase().indexOf(quote.toLocaleLowerCase())
  return offset < 0 ? null : { start: offset, end: offset + quote.length }
}
