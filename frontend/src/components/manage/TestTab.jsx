import { Button } from '@/components/ui/button'

function TestTab({ faqSet }) {
  return (
    <div>
      <p className="text-sm text-gray-500 mb-3">
        Test how the system responds to student questions, using the current live content.
      </p>
      <Button onClick={() => window.open(`/faq_sets/${faqSet.id}/test`, '_blank')}>
        Open Test Chat
      </Button>
    </div>
  )
}

export default TestTab
