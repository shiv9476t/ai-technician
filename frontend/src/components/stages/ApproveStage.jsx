// components/stages/ApproveStage.jsx
import { Button } from '@/components/ui/button'

function ApproveStage({ faqSet, onFAQSetUpdated }) {
  function goLive() {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/go_live`, {
      method: 'POST',
    })
      .then(res => res.json())
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
  }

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
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-6">
        Before going live, make sure you've tested a representative range of
        questions students might ask — including edge cases and common
        variations in phrasing.
      </p>
      <div className="flex gap-2">
        <Button onClick={goLive}>
          Go Live
        </Button>
        <Button onClick={() => patchStage('to_test')} variant="outline">
          Go Back to Testing
        </Button>
      </div>
    </div>
  )
}

export default ApproveStage
