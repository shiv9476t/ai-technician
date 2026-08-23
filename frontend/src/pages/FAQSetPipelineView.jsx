import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import Sidebar from '@/components/Sidebar'
import UploadStage from '@/components/stages/UploadStage'
import GenerateStage from '@/components/stages/GenerateStage'
import ReviewStage from '@/components/stages/ReviewStage'
import TestingStage from '@/components/stages/TestingStage'
import ApproveStage from '@/components/stages/ApproveStage'
import StageProgress from '@/components/StageProgress'

function FAQSetPipelineView() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [faqSet, setFAQSet] = useState(null)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}`)
      .then(res => res.json())
      .then(data => setFAQSet(data))
  }, [id])

  if (!faqSet) {
    return <p>Loading...</p>
  }

  function renderStage() {
    switch (faqSet.stage) {
      case 'to_upload':
        return <UploadStage faqSet={faqSet} onFAQSetUpdated={setFAQSet} />
      case 'to_generate':
        return <GenerateStage faqSet={faqSet} onFAQSetUpdated={setFAQSet} />
      case 'to_review':
        return <ReviewStage faqSet={faqSet} onFAQSetUpdated={setFAQSet} />
      case 'to_test':
        return <TestingStage faqSet={faqSet} onFAQSetUpdated={setFAQSet} />
      case 'to_approve':
        return <ApproveStage faqSet={faqSet} onFAQSetUpdated={setFAQSet} />
      case 'live':
        navigate(`/faq_sets/${id}/manage`, { replace: true })
        return null
      default:
        return <p>Unknown stage: {faqSet.stage}</p>
    }
  }

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto p-8">
        <h1 className="text-xl font-bold text-gray-900 mb-1">{faqSet.name}</h1>
        <StageProgress currentStage={faqSet.stage} />
        {renderStage()}
      </main>
    </div>
  )
}

export default FAQSetPipelineView
