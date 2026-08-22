// components/StageProgress.jsx
const STAGES = [
  { key: 'new', label: 'Upload' },
  { key: 'documents_uploaded', label: 'Generate' },
  { key: 'faqs_generated', label: 'Review' },
  { key: 'embedded', label: 'Test' },
  { key: 'tested', label: 'Approve' },
]

function StageProgress({ currentStage }) {
  // Normalize transient/alias stages for display purposes:
  // 'embedding' is a transient state during embed — show as 'embedded' (Test step)
  // 'live' has no step of its own — show as 'tested' (Approve step, current)
  const displayStage =
    currentStage === 'embedding' ? 'embedded' :
    currentStage === 'live' ? 'tested' :
    currentStage
  const currentIndex = STAGES.findIndex(s => s.key === displayStage)

  return (
    <div className="flex items-center mb-8">
      {STAGES.map((stage, index) => {
        const isComplete = index < currentIndex
        const isCurrent = index === currentIndex

        return (
          <div key={stage.key} className="flex items-center flex-1 last:flex-none">
            <div className="flex flex-col items-center">
              <div
                className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-medium ${
                  isComplete
                    ? 'bg-[#582C83] text-white'
                    : isCurrent
                    ? 'border-2 border-[#582C83] text-[#582C83]'
                    : 'border-2 border-gray-200 text-gray-400'
                }`}
              >
                {isComplete ? '✓' : index + 1}
              </div>
              <span className={`text-xs mt-1 ${isCurrent ? 'text-[#582C83] font-medium' : 'text-gray-400'}`}>
                {stage.label}
              </span>
            </div>
            {index < STAGES.length - 1 && (
              <div className={`flex-1 h-0.5 mx-2 ${isComplete ? 'bg-[#582C83]' : 'bg-gray-200'}`} />
            )}
          </div>
        )
      })}
    </div>
  )
}

export default StageProgress
