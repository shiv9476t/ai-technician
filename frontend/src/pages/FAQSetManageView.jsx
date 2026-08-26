import { useState, useEffect } from 'react'
import { useParams } from 'react-router-dom'
import Sidebar from '@/components/Sidebar'
import { Badge } from '@/components/ui/badge'
import QuestionsTab from '@/components/manage/QuestionsTab'
import GreyListTab from '@/components/manage/GreyListTab'
import StatsTab from '@/components/manage/StatsTab'
import TestTab from '@/components/manage/TestTab'

function FAQSetManageView() {
  const { id } = useParams()
  const [faqSet, setFaqSet] = useState(null)
  const [activeTab, setActiveTab] = useState('questions')
  const [unresolvedCount, setUnresolvedCount] = useState(0)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}`)
      .then(res => res.json())
      .then(data => setFaqSet(data))
  }, [id])

  if (!faqSet) return <p>Loading...</p>

  const tabs = [
    { key: 'questions', label: 'Questions' },
    { key: 'greylist', label: unresolvedCount > 0 ? `Grey List (${unresolvedCount})` : 'Grey List' },
    { key: 'stats', label: 'Stats' },
    { key: 'test', label: 'Test' },
  ]

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto p-8">
        <div className="flex items-center gap-3 mb-4">
          <h1 className="text-xl font-bold text-gray-900">{faqSet.name}</h1>
          <Badge variant="secondary" className="capitalize">Live</Badge>
        </div>

        <div className="flex gap-1 border-b border-gray-200 mb-6">
          {tabs.map(tab => (
            <button
              key={tab.key}
              onClick={() => setActiveTab(tab.key)}
              className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px transition-colors ${
                activeTab === tab.key
                  ? 'border-[#582C83] text-[#582C83]'
                  : 'border-transparent text-gray-500 hover:text-gray-700'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === 'questions' && <QuestionsTab faqSet={faqSet} />}
        {activeTab === 'greylist' && (
          <GreyListTab faqSet={faqSet} onUnresolvedCountChange={setUnresolvedCount} />
        )}
        {activeTab === 'stats' && <StatsTab />}
        {activeTab === 'test' && <TestTab faqSet={faqSet} />}
      </main>
    </div>
  )
}

export default FAQSetManageView
