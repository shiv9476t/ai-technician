import { useState, useEffect } from 'react'
import QATable from '@/components/QATable'
import { Button } from '@/components/ui/button'

function ReviewStage({ module, onModuleUpdated }) {
  const [sections, setSections] = useState([])
  const [activeSectionId, setActiveSectionId] = useState(null)

  function fetchSections() {
    fetch(`http://127.0.0.1:5000/modules/${module.id}/sections`)
      .then(res => res.json())
      .then(data => {
        setSections(data)
        setActiveSectionId(prev => prev ?? (data.length > 0 ? data[0].id : null))
      })
  }

  useEffect(() => {
    fetchSections()
  }, [module.id])

  const activeSection = sections.find(s => s.id === activeSectionId)
  
    function handleContinue() {
      fetch(`http://127.0.0.1:5000/modules/${module.id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ stage: 'embedding' }),
      })
        .then(res => res.json())
        .then(updatedModule => onModuleUpdated(updatedModule))
    }

  return (
    <div>
        <div className="flex items-center justify-between mb-4">
        <div className="flex gap-2 border-b border-gray-200 mb-4 overflow-x-auto [&::-webkit-scrollbar]:h-2 [&::-webkit-scrollbar-thumb]:bg-gray-300 [&::-webkit-scrollbar-thumb]:rounded-full">
            {sections.map(section => (
              <button
                key={section.id}
                onClick={() => setActiveSectionId(section.id)}
                className={`px-3 py-2 text-sm font-medium border-b-2 ${
                  activeSectionId === section.id
                    ? 'border-[#582C83] text-[#582C83]'
                    : 'border-transparent text-gray-500'
                }`}
              >
                {section.title}
              </button>
            ))}
          </div>
    
            <Button onClick={handleContinue}>Continue to Embedding</Button>
          </div>

        {activeSection && (
          <QATable sectionId={activeSection.id} qaPairs={activeSection.qa_pairs} onChanged={fetchSections} />
        )}
    </div>
  )
}

export default ReviewStage