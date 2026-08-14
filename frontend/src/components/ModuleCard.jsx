import { useNavigate } from 'react-router-dom'
import { Card, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'

function getStageBadgeVariant(stage) {
  if (stage === 'new') return 'new'
  return 'secondary'
}

function ModuleCard({ module }) {
  const navigate = useNavigate()
  return (
    <Card
      className="hover:shadow-md transition-shadow duration-150 cursor-pointer"
      onClick={() => navigate(`/modules/${module.id}`)}
    >
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="text-sm font-semibold text-gray-900 leading-snug">
            {module.name}
          </CardTitle>
          <Badge variant={getStageBadgeVariant(module.stage)} className="shrink-0 capitalize">
            {module.stage}
          </Badge>
        </div>
      </CardHeader>
    </Card>
  )
}

export default ModuleCard
