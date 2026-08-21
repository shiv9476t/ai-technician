import { useState, useEffect } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import Sidebar from '@/components/Sidebar'
import ReviewStage from '@/components/stages/ReviewStage'
import StageProgress from '@/components/StageProgress'

function FAQSetReviewView() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [faqSet, setFaqSet] = useState(null)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}`)
      .then(res => res.json())
      .then(data => setFaqSet(data))
  }, [id])

  if (!faqSet) return <p>Loading...</p>

  // "Apply & Test" in ReviewStage PATCHes the stage to "embedded" and calls
  // this. Navigate to the pipeline view, which will now show TestingStage.
  function handleFAQSetUpdated() {
    navigate(`/faq_sets/${id}`)
  }

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto p-8">
        <h1 className="text-xl font-bold text-gray-900 mb-1">{faqSet.name}</h1>
        <StageProgress currentStage={faqSet.stage} />
        <ReviewStage faqSet={faqSet} onFAQSetUpdated={handleFAQSetUpdated} />
      </main>
    </div>
  )
}

export default FAQSetReviewView
