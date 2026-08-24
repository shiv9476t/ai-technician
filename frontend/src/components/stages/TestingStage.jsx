// components/stages/TestingStage.jsx
import { Button } from '@/components/ui/button'

function TestingStage({ faqSet, onFAQSetUpdated }) {
  function patchStage(stage) {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stage }),
    })
      .then(res => res.json())
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
  }

  return (
    <div className="max-w-sm">
      {/* Primary action */}
      <div className="mb-3">
        <p className="text-xs text-gray-400 mb-1">Ask questions as a student would</p>
        <Button onClick={() => window.open(`/faq_sets/${faqSet.id}/test`, '_blank')}>
          Open Test Chat
        </Button>
      </div>

      {/* Secondary action */}
      <div>
        <p className="text-xs text-gray-400 mb-1">Edit questions in a new tab</p>
        <Button
          onClick={() => window.open(`/faq_sets/${faqSet.id}/modify`, '_blank')}
          variant="outline"
        >
          Modify Questions
        </Button>
      </div>

      {/* Concluding action */}
      <div className="mt-4 pt-3 border-t border-gray-200">
        <Button onClick={() => patchStage('to_approve')} variant="outline">
          Done Testing
        </Button>
      </div>
    </div>
  )
}

export default TestingStage
