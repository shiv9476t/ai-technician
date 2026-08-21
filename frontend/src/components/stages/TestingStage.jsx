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
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-4">
        Test how the system responds to student questions before approving it for live use.
      </p>
      <Button
        className="mb-6"
        onClick={() => window.open(`/faq_sets/${faqSet.id}/test`, '_blank')}
      >
        Open Test Chat
      </Button>
      <div className="flex gap-2">
        <Button onClick={() => patchStage('live')} variant="outline">
          Approve &amp; Go Live
        </Button>
        <Button
          onClick={() =>
            fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
              method: 'PATCH',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ stage: 'faqs_generated' }),
            }).then(() => window.open(`/faq_sets/${faqSet.id}`, '_blank'))
          }
          variant="outline"
        >
          Back to Review
        </Button>
      </div>
    </div>
  )
}

export default TestingStage
