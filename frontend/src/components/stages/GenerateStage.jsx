// components/stages/GenerateStage.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Info } from 'lucide-react'

const FIELDS = {
  audience: {
    label: 'Audience',
    tooltip: 'Most FAQ sets are for enrolled students — the other options support future use cases like open days.',
    options: ['Enrolled students', 'Open day visitors', 'General public'],
    default: 'Enrolled students',
  },
  detailLevel: {
    label: 'Detail level',
    options: ['Concise answers', 'Balanced answers', 'Detailed answers'],
    default: 'Balanced answers',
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

function SelectField({ id, label, onInfoClick, options, value, onChange }) {
  return (
    <div className="flex flex-col gap-1">
      <div className="flex items-center gap-1">
        <Label htmlFor={id}>{label}</Label>
        {onInfoClick && (
          <button onClick={onInfoClick} className="text-gray-400 hover:text-gray-600">
            <Info className="w-3.5 h-3.5" />
          </button>
        )}
      </div>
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
  const [audienceInfoOpen, setAudienceInfoOpen] = useState(false)
  const [additionalInstructions, setAdditionalInstructions] = useState('')
  const [values, setValues] = useState({
    audience: FIELDS.audience.default,
    detailLevel: FIELDS.detailLevel.default,
    goal: FIELDS.goal.default,
  })

  function buildCustomContext() {
    let ctx = `Audience: ${values.audience}. Detail level: ${values.detailLevel}. Goal: ${values.goal}.`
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
          body: JSON.stringify({ stage: 'to_review' }),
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
            onInfoClick={field.tooltip ? () => setAudienceInfoOpen(true) : undefined}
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

      <Dialog open={audienceInfoOpen} onOpenChange={setAudienceInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Audience</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-gray-600 mt-1 mb-4">
            {FIELDS.audience.tooltip}
          </p>
          <div className="flex justify-end">
            <Button onClick={() => setAudienceInfoOpen(false)}>Got it</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default GenerateStage
