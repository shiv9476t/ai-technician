// components/stages/GenerateStage.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'

function GenerateStage({ faqSet, onFAQSetUpdated }) {
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState('')

  function handleGenerate() {
    setGenerating(true)
    setError('')

    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/generate`, {
      method: 'POST',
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
      <Button onClick={handleGenerate} disabled={generating}>
        {generating ? 'Generating…' : 'Generate FAQs'}
      </Button>
      {error && <p className="text-sm text-red-500 mt-3">{error}</p>}
    </div>
  )
}

export default GenerateStage
