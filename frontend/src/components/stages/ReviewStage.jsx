import { useState, useEffect } from 'react'
import QATable from '@/components/QATable'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Pencil, Check, X, Info } from 'lucide-react'

const INFO_KEY = 'seen_approval_explanation_review'
const INFO_TEXT = 'Approved questions are included when you test and go live — this is what the chatbot uses to answer student questions. Unapproving a question keeps it saved here but excludes it until you approve it again. Deleting a question removes it permanently.'

function ReviewStage({ faqSet, onFAQSetUpdated }) {
  const [sections, setSections] = useState([])
  const [activeSectionId, setActiveSectionId] = useState(null)
  const [search, setSearch] = useState('')
  const [adding, setAdding] = useState(false)
  const [embedding, setEmbedding] = useState(false)
  const [embedError, setEmbedError] = useState(false)
  const [verifying, setVerifying] = useState(false)
  const [verifyProgress, setVerifyProgress] = useState(null)
  const [pendingFAQSet, setPendingFAQSet] = useState(null)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [editing, setEditing] = useState(false)
  const [editTitle, setEditTitle] = useState('')
  const [infoOpen, setInfoOpen] = useState(false)

  useEffect(() => {
    if (!localStorage.getItem(INFO_KEY)) {
      setInfoOpen(true)
      localStorage.setItem(INFO_KEY, '1')
    }
  }, [])

  function fetchSections() {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/sections`)
      .then(res => res.json())
      .then(data => {
        setSections(data)
        setActiveSectionId(prev => prev ?? (data.length > 0 ? data[0].id : null))
      })
  }

  useEffect(() => {
    fetchSections()
  }, [faqSet.id])

  function switchSection(id) {
    setActiveSectionId(id)
    setSearch('')
    setAdding(false)
    setEditing(false)
  }

  function startEdit() {
    setEditTitle(activeSection.title)
    setEditing(true)
  }

  function cancelEdit() {
    setEditing(false)
    setEditTitle('')
  }

  function saveEdit() {
    const trimmed = editTitle.trim()
    if (!trimmed || trimmed === activeSection.title) {
      cancelEdit()
      return
    }
    fetch(`http://127.0.0.1:5000/sections/${activeSection.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: trimmed }),
    })
      .then(() => {
        setEditing(false)
        fetchSections()
      })
  }

  function handleEditKeyDown(e) {
    if (e.key === 'Enter') saveEdit()
    if (e.key === 'Escape') cancelEdit()
  }

  function handleApproveAll() {
    if (!activeSection) return
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/sections/${activeSection.id}/approve_all`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reviewed: !allReviewed }),
    })
      .then(() => fetchSections())
  }

  function doEmbed() {
    setConfirmOpen(false)
    setEmbedding(true)
    setEmbedError(false)
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/embed`, { method: 'POST' })
      .then(res => {
        if (!res.ok) throw new Error('embed failed')
        return fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ stage: 'to_test' }),
        })
      })
      .then(res => res.json())
      .then(updatedFAQSet =>
        fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/self_improvement_status`)
          .then(res => res.json())
          .then(status => {
            if (status.in_progress) {
              setPendingFAQSet(updatedFAQSet)
              setEmbedding(false)
              setVerifying(true)
            } else {
              onFAQSetUpdated(updatedFAQSet)
            }
          })
      )
      .catch(() => {
        setEmbedding(false)
        setEmbedError(true)
      })
  }

  useEffect(() => {
    if (!verifying || !pendingFAQSet) return
    const id = setInterval(() => {
      fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/self_improvement_status`)
        .then(res => res.json())
        .then(status => {
          if (status.progress) setVerifyProgress(status.progress)
          if (!status.in_progress) {
            setVerifying(false)
            onFAQSetUpdated(pendingFAQSet)
          }
        })
        .catch(() => {}) // silently ignore transient poll errors
    }, 4000)
    return () => clearInterval(id)
  }, [verifying, pendingFAQSet, faqSet.id, onFAQSetUpdated])

  if (embedding) {
    return (
      <div className="flex flex-col items-center justify-center py-32 text-gray-500">
        <p className="text-lg font-medium text-gray-700">Preparing FAQ set for testing…</p>
        <p className="text-sm text-gray-400 mt-2">This may take a moment.</p>
      </div>
    )
  }

  if (verifying) {
    return (
      <div className="flex flex-col items-center justify-center py-32 text-gray-500">
        <p className="text-lg font-medium text-gray-700">Improving question coverage…</p>
        <p className="text-sm text-gray-400 mt-2">The system is trying out different ways students might phrase each question, to make sure the chatbot recognizes them all. This may take a few minutes.</p>
        {verifyProgress && (
          <p className="text-sm font-mono text-gray-500 mt-3">
            Processed: {verifyProgress.processed_count} | Green: {verifyProgress.green_count} | Amber: {verifyProgress.amber_count} | Red: {verifyProgress.red_count}
          </p>
        )}
      </div>
    )
  }

  if (embedError) {
    return (
      <div className="flex flex-col items-center justify-center py-32 text-gray-500">
        <p className="text-base font-medium text-red-600 mb-3">Embedding failed. Please try again.</p>
        <Button onClick={doEmbed}>Retry</Button>
      </div>
    )
  }

  const activeSection = sections.find(s => s.id === activeSectionId)

  const filteredPairs = activeSection
    ? activeSection.qa_pairs.filter(qa => {
        const q = search.toLowerCase()
        return qa.question.toLowerCase().includes(q) || qa.answer.toLowerCase().includes(q)
      })
    : []

  const reviewedCount = activeSection ? activeSection.qa_pairs.filter(qa => qa.reviewed).length : 0
  const totalCount = activeSection ? activeSection.qa_pairs.length : 0
  const allReviewed = totalCount > 0 && reviewedCount === totalCount

  const anyReviewedGlobal = sections.some(s => s.qa_pairs.some(qa => qa.reviewed))

  // Per-section summary used in the confirmation dialog
  const sectionSummary = sections.map(s => ({
    id: s.id,
    title: s.title,
    approved: s.qa_pairs.filter(qa => qa.reviewed).length,
    total: s.qa_pairs.length,
  }))

  return (
    <div>
      {/* Zone 1: Section navigation */}
      <p className="text-xs text-gray-500 mb-1">FAQ Section</p>
      <div className="flex items-center gap-2 mb-4">
        {editing ? (
          <>
            <Input
              value={editTitle}
              onChange={e => setEditTitle(e.target.value)}
              onKeyDown={handleEditKeyDown}
              autoFocus
              className="max-w-sm"
            />
            <Button size="icon" variant="ghost" onClick={saveEdit} aria-label="Save title">
              <Check className="w-4 h-4" />
            </Button>
            <Button size="icon" variant="ghost" onClick={cancelEdit} aria-label="Cancel edit">
              <X className="w-4 h-4" />
            </Button>
          </>
        ) : (
          <>
            <select
              value={activeSectionId ?? ''}
              onChange={e => switchSection(Number(e.target.value))}
              className="border-2 border-gray-300 rounded-md px-4 py-2 text-base font-medium bg-white focus:outline-none focus:ring-2 focus:ring-ring max-w-sm"
            >
              {sections.map(section => (
                <option key={section.id} value={section.id}>
                  {section.title} ({section.qa_pairs.length})
                </option>
              ))}
            </select>
            {activeSection && (
              <Button size="icon" variant="ghost" onClick={startEdit} aria-label="Rename section" className="h-10 w-10">
                <Pencil className="w-4 h-4" />
              </Button>
            )}
          </>
        )}
      </div>

      {activeSection && (
        <>
          {/* Zone 2: Approval bar — two sub-rows */}
          <div className="flex flex-col gap-2 mb-3">
            {/* Row 2a: search + status */}
            <div className="flex items-center gap-2">
              <Input
                placeholder="Search questions and answers…"
                value={search}
                onChange={e => setSearch(e.target.value)}
                className="flex-1 max-w-sm"
              />
              <span className="text-sm font-medium text-gray-600 whitespace-nowrap flex items-center gap-1">
                {reviewedCount} of {totalCount} approved
                <button
                  onClick={() => setInfoOpen(true)}
                  className="text-gray-400 hover:text-gray-600"
                  aria-label="What does approved mean?"
                >
                  <Info className="w-3.5 h-3.5" />
                </button>
              </span>
            </div>
            {/* Row 2b: bulk action + add + primary action */}
            <div className="flex items-center gap-2">
              <Button variant="outline" onClick={handleApproveAll} className="whitespace-nowrap">
                {allReviewed ? 'Unapprove all in section' : 'Approve all in section'}
              </Button>
              <button
                aria-label="Add question"
                onClick={() => setAdding(true)}
                className="flex items-center justify-center w-8 h-8 rounded-md border border-gray-300 text-gray-500 hover:text-gray-800 hover:border-gray-400 text-lg leading-none"
              >
                +
              </button>
              <Button
                onClick={() => setConfirmOpen(true)}
                disabled={!anyReviewedGlobal}
                title={!anyReviewedGlobal ? 'Approve at least one question before testing' : undefined}
                className="ml-auto text-white hover:opacity-90"
                style={{ backgroundColor: '#582C83' }}
              >
                Apply & Test
              </Button>
            </div>
          </div>

          <div className="overflow-y-auto max-h-[calc(100vh-20rem)]">
            <QATable
              sectionId={activeSection.id}
              qaPairs={filteredPairs}
              onChanged={fetchSections}
              isAdding={adding}
              onAddingChange={setAdding}
            />
          </div>
        </>
      )}

      {/* Info dialog */}
      <Dialog open={infoOpen} onOpenChange={setInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Approved vs. deleted questions</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-gray-600 mt-1 mb-4">{INFO_TEXT}</p>
          <div className="flex justify-end">
            <Button onClick={() => setInfoOpen(false)}>Got it</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Confirmation dialog */}
      <Dialog open={confirmOpen} onOpenChange={setConfirmOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Ready to begin testing?</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-gray-500 mt-1 mb-4">
            Only approved questions will be searchable by students. Sections with no approved questions won't be included.
          </p>
          <div className="flex flex-col gap-2 mb-6">
            {sectionSummary.map(s => {
              const empty = s.approved === 0
              return (
                <div
                  key={s.id}
                  className={`flex items-center justify-between rounded-md px-3 py-2 text-sm ${
                    empty ? 'bg-amber-50 text-amber-800' : 'bg-gray-50 text-gray-700'
                  }`}
                >
                  <span className="font-medium truncate mr-3">{s.title}</span>
                  <span className="shrink-0">
                    {empty
                      ? 'not included'
                      : `${s.approved} of ${s.total} approved`}
                  </span>
                </div>
              )
            })}
          </div>
          <div className="flex gap-2 justify-end">
            <Button variant="outline" onClick={() => setConfirmOpen(false)}>
              Cancel
            </Button>
            <Button onClick={doEmbed}>
              Confirm and Begin Testing
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default ReviewStage
