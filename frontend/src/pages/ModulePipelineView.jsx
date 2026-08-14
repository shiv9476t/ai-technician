import { useParams } from 'react-router-dom'
import Sidebar from '@/components/Sidebar'

function ModulePipelineView() {
  const { id } = useParams()
  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto p-8">
        <p>Pipeline view for module {id} — to be built</p>
      </main>
    </div>
  )
}

export default ModulePipelineView
