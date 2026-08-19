// components/stages/GenerateStage.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'

const FIELDS = {
  audience: {
    label: 'Audience',
    options: ['Enrolled students', 'Open day visitors', 'General public'],
    default: 'Enrolled students',
  },
  tone: {
    label: 'Tone',
    options: ['Formal', 'Casual', 'Friendly'],
    default: 'Formal',
  },
  detailLevel: {
    label: 'Detail level',
    options: ['Concise answers', 'Detailed answers'],
    default: 'Concise answers',
  },
  goal: {
    label: 'Goal',
    options: [
      'Prioritize safety and procedure',
      'Prioritize conceptual understanding',
      'Balanced',
    ],
    default: 'Balanced',
  },
}

function SelectField({ id, label, options, value, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        value={value}
        onChange={e => onChange(e.target.value)}
        className="border border-gray-300 rounded-md px-3 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-ring"
      >
        {options.map(opt => (
          <option key={opt} value={opt}>{opt}</option>
        ))}
      </select>
    </div>
  )
}

function GenerateStage({ faqSet, onFAQSetUpdated }) {
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')
  const [advancedOpen, setAdvancedOpen] = useState(false)
  const [additionalInstructions, setAdditionalInstructions] = useState('')
  const [values, setValues] = useState({
    audience: FIELDS.audience.default,
    tone: FIELDS.tone.default,
    detailLevel: FIELDS.detailLevel.default,
    goal: FIELDS.goal.default,
  })

  function buildCustomContext() {
    let ctx = `Audience: ${values.audience}. Tone: ${values.tone}. Detail level: ${values.detailLevel}. Goal: ${values.goal}.`
    if (additionalInstructions.trim()) {
      ctx += ` Additional instructions: ${additionalInstructions.trim()}.`
    }
    return ctx
  }

  function handleGenerate() {
    setGenerating(true)
    setError('')

    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/generate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ custom_context: buildCustomContext() }),
    })
      .then(res => res.json())
      .then(() => {
        return fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ stage: 'faqs_generated' }),
        })
      })
      .then(res => res.json())
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
      .catch(() => setError('Generation failed. Please try again.'))
      .finally(() => setGenerating(false))
  }

  return (
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-4">
        Generate FAQ sections from the uploaded document(s). This may take
        a minute for larger documents.
      </p>

      <div className="flex flex-col gap-3 mb-4">
        {Object.entries(FIELDS).map(([key, field]) => (
          <SelectField
            key={key}
            id={key}
            label={field.label}
            options={field.options}
            value={values[key]}
            onChange={val => setValues(prev => ({ ...prev, [key]: val }))}
          />
        ))}
      </div>

      <div className="mb-4">
        <button
          type="button"
          onClick={() => setAdvancedOpen(prev => !prev)}
          className="text-sm text-gray-500 hover:text-gray-700 flex items-center gap-1"
        >
          <span>{advancedOpen ? '▾' : '▸'}</span> Advanced
        </button>
        {advancedOpen && (
          <div className="mt-2 flex flex-col gap-1">
            <Label htmlFor="additionalInstructions">
              Additional instructions (optional)
            </Label>
            <textarea
              id="additionalInstructions"
              value={additionalInstructions}
              onChange={e => setAdditionalInstructions(e.target.value)}
              rows={3}
              className="border border-gray-300 rounded-md px-3 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-ring resize-none w-full"
              placeholder="e.g. Emphasise safety precautions for each step."
            />
          </div>
        )}
      </div>

      <Button onClick={handleGenerate} disabled={generating}>
        {generating ? 'Generating…' : 'Generate FAQs'}
      </Button>
      {error && <p className="text-sm text-red-500 mt-3">{error}</p>}
    </div>
  )
}

export default GenerateStage
