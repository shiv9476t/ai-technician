import { useState, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import Sidebar from '@/components/Sidebar'
import UploadStage from '@/components/stages/UploadStage'
import GenerateStage from '@/components/stages/GenerateStage'

function ModulePipelineView() {
  const { id } = useParams()
  const [module, setModule] = useState(null)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/modules/${id}`)
      .then(res => res.json())
      .then(data => setModule(data))
  }, [id])

  if (!module) {
    return <p>Loading...</p>
  }

    // ModulePipelineView.jsx
    function renderStage() {
      switch (module.stage) {
        case 'new':
          return <UploadStage module={module} onModuleUpdated={setModule} />
        case 'documents_uploaded':
          return <GenerateStage module={module} onModuleUpdated={setModule} />
        default:
          return <p>Unknown stage: {module.stage}</p>
      }
    }

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto p-8">
        <h1 className="text-xl font-bold text-gray-900 mb-1">{module.name}</h1>
        <p className="text-sm text-gray-500 mb-6 capitalize">Stage: {module.stage}</p>
        {renderStage()}
      </main>
    </div>
  )
}

export default ModulePipelineView