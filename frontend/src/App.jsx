import { Routes, Route } from 'react-router-dom'
import Dashboard from '@/pages/Dashboard'
import FAQSetPipelineView from '@/pages/FAQSetPipelineView'
import TestChat from '@/pages/TestChat'

function App() {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/faq_sets/:id" element={<FAQSetPipelineView />} />
      <Route path="/faq_sets/:id/test" element={<TestChat />} />
    </Routes>
  )
}

export default App
