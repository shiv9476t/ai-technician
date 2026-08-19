import { useNavigate } from 'react-router-dom'
import { Card, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

function getStageBadgeVariant(stage) {
  if (stage === 'new') return 'new'
  return 'secondary'
}

function FAQSetCard({ faqSet }) {
  const navigate = useNavigate()
  return (
    <Card
      className="hover:shadow-md transition-shadow duration-150 cursor-pointer"
      onClick={() => navigate(`/faq_sets/${faqSet.id}`)}
    >
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="text-sm font-semibold text-gray-900 leading-snug">
            {faqSet.name}
          </CardTitle>
          <Badge variant={getStageBadgeVariant(faqSet.stage)} className="shrink-0 capitalize">
            {faqSet.stage}
          </Badge>
        </div>
      </CardHeader>
    </Card>
  )
}

export default FAQSetCard
