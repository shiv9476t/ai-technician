import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ChevronDown, ChevronUp, Trash2 } from 'lucide-react'
import { Card, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

const STAGE_LABELS = {
  to_upload: 'Upload',
  to_generate: 'Generate',
  to_review: 'Review',
  to_test: 'Test',
  to_approve: 'Approve',
  live: 'Live',
}

function getStageBadgeVariant(stage) {
  if (stage === 'to_upload') return 'new'
  return 'secondary'
}

function FAQSetCard({ faqSet, onDeleted }) {
  const navigate = useNavigate()
  const [expanded, setExpanded] = useState(false)

  const metadata = [
    { label: 'Created', value: '—' },
    { label: 'Stage', value: STAGE_LABELS[faqSet.stage] ?? faqSet.stage },
  ]

  function handleDelete(e) {
    e.stopPropagation()
    if (!window.confirm(`Delete "${faqSet.name}"? This cannot be undone.`)) return
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, { method: 'DELETE' })
      .then(res => {
        if (res.status === 409) {
          window.alert('Self-improvement is in progress — please try again shortly.')
          return
        }
        if (!res.ok) throw new Error()
        onDeleted(faqSet.id)
      })
  }

  return (
    <Card
      className="hover:shadow-md transition-shadow duration-150 cursor-pointer"
      onClick={() => navigate(faqSet.stage === 'live' ? `/faq_sets/${faqSet.id}/manage` : `/faq_sets/${faqSet.id}`)}
    >
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="text-sm font-semibold text-gray-900 leading-snug">
            {faqSet.name}
          </CardTitle>
          <div className="flex items-center gap-1.5 shrink-0">
            <Badge variant={getStageBadgeVariant(faqSet.stage)}>
              {STAGE_LABELS[faqSet.stage] ?? faqSet.stage}
            </Badge>
            <button
              onClick={handleDelete}
              className="text-gray-300 hover:text-red-500 transition-colors"
              aria-label={`Delete ${faqSet.name}`}
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </CardHeader>
      <div className="px-6 pb-4">
        <button
          onClick={e => { e.stopPropagation(); setExpanded(prev => !prev) }}
          className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600 transition-colors"
        >
          {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          {expanded ? 'Hide details' : 'Show details'}
        </button>
        {expanded && (
          <dl className="mt-3 flex flex-col gap-1.5">
            {metadata.map(({ label, value }) => (
              <div key={label} className="flex items-center gap-2">
                <dt className="text-xs text-gray-400 w-16 shrink-0">{label}</dt>
                <dd className="text-xs text-gray-700 capitalize">{value}</dd>
              </div>
            ))}
          </dl>
        )}
      </div>
    </Card>
  )
}

export default FAQSetCard
