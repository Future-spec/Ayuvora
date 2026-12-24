import { useState } from 'react'
import { getDiseaseReply } from '../services/diseaseSandbox'

const starterQuestions = [
  'Dengue situation: what precautions should we take?',
  'How is malaria treated?',
  'What should I know about influenza?',
  'What should I know about COVID-19?',
  'What should we do about cholera?'
]

function AssistantReply({ reply }) {
  return (
    <div className="space-y-3 rounded-lg bg-slate-50 p-3 text-sm">
      <h3 className="font-bold text-[#201c4a]">{reply.title}</h3>
      {reply.sections.map((section) => (
        <section key={section.title}>
          <h4 className="font-semibold text-slate-800">{section.title}</h4>
          {section.text && <p className="mt-1 leading-relaxed text-slate-700">{section.text}</p>}
          {section.points && (
            <ul className="mt-1 list-disc space-y-1 pl-5 text-slate-700">
              {section.points.map((point) => <li key={point}>{point}</li>)}
            </ul>
          )}
        </section>
      ))}
      <div className="border-t border-slate-200 pt-2">
        <p className="font-semibold text-slate-700">Learn more</p>
        <ul className="mt-1 list-disc pl-5">
          {reply.sources.map((source) => (
            <li key={source.href}>
              <a className="text-blue-700 underline" href={source.href} target="_blank" rel="noreferrer">
                {source.label}
              </a>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

export default function DiseaseSandbox() {
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])

  const ask = (value) => {
    const trimmed = value.trim()
    if (!trimmed) return
    setMessages((current) => [
      ...current,
      { id: `${Date.now()}-${current.length}`, question: trimmed, reply: getDiseaseReply(trimmed) }
    ])
    setQuestion('')
  }

  return (
    <section className="flex flex-col rounded-xl bg-white/95 p-3 shadow-md" aria-labelledby="disease-sandbox-title">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 id="disease-sandbox-title" className="font-bold text-[#201c4a]">Infectious disease response sandbox</h2>
              <p className="mb-2 text-xs text-slate-500">Prototype · static reference guidance · no live case feed</p>
        </div>
          <span className="rounded-full bg-amber-100 px-2 py-1 text-xs font-semibold text-amber-900">DEMO</span>
      </div>

      <div className="mb-3 flex flex-wrap gap-1" aria-label="Example questions">
        {starterQuestions.map((starter) => (
          <button
            key={starter}
            type="button"
            className="rounded-full border border-indigo-200 px-2 py-1 text-left text-xs text-[#201c4a] hover:bg-indigo-50"
            onClick={() => ask(starter)}
          >
            {starter}
          </button>
        ))}
      </div>

      <div className="mb-3 max-h-96 space-y-3 overflow-y-auto" role="log" aria-live="polite" aria-label="Sandbox conversation">
        {messages.length === 0 && (
          <p className="rounded-lg bg-slate-50 p-3 text-sm text-slate-600">
            Ask about dengue, malaria, influenza, COVID-19, or cholera to see disease-specific precautions, care, warning signs, and what this demo can and cannot say about local spread.
          </p>
        )}
        {messages.map((message) => (
          <article key={message.id} className="space-y-2">
            <p className="ml-auto w-fit max-w-[90%] rounded-lg bg-[#201c4a] px-3 py-2 text-sm text-white">{message.question}</p>
            <AssistantReply reply={message.reply} />
          </article>
        ))}
      </div>

      <form
        className="flex gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          ask(question)
        }}
      >
        <label className="sr-only" htmlFor="disease-question">Ask about an infectious disease</label>
        <input
          id="disease-question"
          className="min-w-0 flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder="Describe a disease situation…"
          maxLength={400}
        />
        <button type="submit" className="rounded-lg bg-[#201c4a] px-3 py-2 text-sm font-bold text-white">
          Ask
        </button>
      </form>
      <p className="mt-2 text-xs text-slate-500">
        Not a diagnosis or medical advice. No current local spread figures are connected.
      </p>
    </section>
  )
}
