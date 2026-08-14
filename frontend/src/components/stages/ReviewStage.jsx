import { useState, useEffect } from 'react'
import QATable from '@/components/QATable'

function ReviewStage({ module }) {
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

  return (
    <div>
      <div className="flex gap-2 border-b border-gray-200 mb-4">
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

        {activeSection && (
          <QATable sectionId={activeSection.id} qaPairs={activeSection.qa_pairs} onChanged={fetchSections} />
        )}
    </div>
  )
}

export default ReviewStage