import { Routes, Route } from 'react-router-dom'
import Dashboard from '@/pages/Dashboard'
import FAQSetPipelineView from '@/pages/FAQSetPipelineView'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/faq_sets/:id" element={<FAQSetPipelineView />} />
    </Routes>
  )
}

export default App
