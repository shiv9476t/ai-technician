// components/stages/TestingStage.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

function TestingStage({ faqSet, onFAQSetUpdated }) {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)

  function handleAsk() {
    if (!question.trim()) return
    setLoading(true)
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question }),
    })
      .then(res => res.json())
      .then(data => setResult(data))
      .finally(() => setLoading(false))
  }

  function handleApprove() {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stage: 'live' }),
    })
      .then(res => res.json())
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
  }

  return (
    <div className="max-w-2xl">
      <p className="text-sm text-gray-600 mb-4">
        Test how the system responds to student questions before approving it for live use.
      </p>
      <div className="flex gap-2 mb-4">
        <Input
          placeholder="Type a test question..."
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
        />
        <Button onClick={handleAsk} disabled={!question.trim() || loading}>
          {loading ? 'Asking…' : 'Ask'}
        </Button>
      </div>

      {result && (
        <div className="border border-gray-200 rounded-md p-4 mb-6">
          <p className="text-sm font-medium text-gray-900 mb-2">Answer:</p>
          <p className="text-sm text-gray-700 mb-4">{result.answer}</p>

          <p className="text-xs font-medium text-gray-500 mb-2">Retrieved matches (diagnostics):</p>
          {result.matches.map(m => (
            <div key={m.id} className="text-xs text-gray-500 mb-1">
              "{m.question}" — distance: {m.distance.toFixed(3)}
            </div>
          ))}
        </div>
      )}

      <Button onClick={handleApprove} variant="outline">
        Approve & Go Live
      </Button>
    </div>
  )
}

export default TestingStage
