import React from 'react'

function inlineFormatting(text) {
  return text.split(/(\*\*[^*]+\*\*)/g).map((part, index) =>
    part.startsWith('**') && part.endsWith('**')
      ? <strong key={index}>{part.slice(2, -2)}</strong>
      : part
  )
}

export default function PromptDocument({ text }) {
  return <div className="prompt-document">{text.split('\n').map((line, index) => {
    if (line.startsWith('## ')) return <h3 key={index}>{inlineFormatting(line.slice(3))}</h3>
    if (line.startsWith('- ')) return <p key={index} className="prompt-bullet">{inlineFormatting(line.slice(2))}</p>
    return line.trim() ? <p key={index}>{inlineFormatting(line)}</p> : null
  })}</div>
}
