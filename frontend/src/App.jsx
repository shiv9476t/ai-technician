import { Routes, Route } from 'react-router-dom'
import Dashboard from '@/pages/Dashboard'
import ModulePipelineView from '@/pages/ModulePipelineView'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/modules/:id" element={<ModulePipelineView />} />
    </Routes>
  )
}

export default App
