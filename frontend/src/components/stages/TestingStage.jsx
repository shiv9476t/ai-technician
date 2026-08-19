// components/stages/TestingStage.jsx
import { Button } from '@/components/ui/button'

function TestingStage({ faqSet, onFAQSetUpdated }) {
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
      <div>
        <Button onClick={handleApprove} variant="outline">
          Approve &amp; Go Live
        </Button>
      </div>
    </div>
  )
}

export default TestingStage
