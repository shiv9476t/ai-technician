import { useState, useEffect } from 'react'
import { BookOpen } from 'lucide-react'
import Sidebar from '@/components/Sidebar'
import ModuleCard from '@/components/ModuleCard'
import NewModuleDialog from '@/components/NewModuleDialog'

function Dashboard() {
  const [modules, setModules] = useState([])

  function fetchModules() {
    fetch('http://127.0.0.1:5000/modules')
      .then(res => res.json())
      .then(data => setModules(data))
  }

  useEffect(() => {
    fetchModules()
  }, [])

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto">
        <div className="p-8">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-xl font-bold text-gray-900">Modules</h1>
              <p className="text-sm text-gray-500 mt-0.5">
                {modules.length} module{modules.length !== 1 ? 's' : ''}
              </p>
            </div>
            <NewModuleDialog onCreated={fetchModules} />
          </div>

          {modules.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-gray-400">
              <BookOpen className="h-9 w-9 mb-3 opacity-30" />
              <p className="text-sm">No modules yet. Create one to get started.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {modules.map(m => (
                <ModuleCard key={m.id} module={m} />
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  )
}

export default Dashboard
