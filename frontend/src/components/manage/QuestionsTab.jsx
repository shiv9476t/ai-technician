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

const INFO_KEY = 'seen_approval_explanation_manage'
const INFO_TEXT = 'Active questions are included when you publish — this is what the chatbot uses to answer student questions. Marking a question inactive keeps it saved here but excludes it until you mark it active again. Deleting a question removes it permanently.'

function QuestionsTab({ faqSet }) {
  const [sections, setSections] = useState([])
  const [activeSectionId, setActiveSectionId] = useState(null)
  const [search, setSearch] = useState('')
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState(false)
  const [editTitle, setEditTitle] = useState('')
  const [publishing, setPublishing] = useState(false)
  const [publishMsg, setPublishMsg] = useState(null)
  const [publishError, setPublishError] = useState(false)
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
    if (!trimmed || trimmed === activeSection.title) { cancelEdit(); return }
    fetch(`http://127.0.0.1:5000/sections/${activeSection.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ title: trimmed }),
    }).then(() => { setEditing(false); fetchSections() })
  }

  function handleEditKeyDown(e) {
    if (e.key === 'Enter') saveEdit()
    if (e.key === 'Escape') cancelEdit()
  }

  function publishChanges() {
    setPublishing(true)
    setPublishMsg(null)
    setPublishError(false)
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/embed`, { method: 'POST' })
      .then(res => { if (!res.ok) throw new Error() })
      .then(() => {
        setPublishMsg('Live questions updated')
        setTimeout(() => setPublishMsg(null), 4000)
      })
      .catch(() => setPublishError(true))
      .finally(() => setPublishing(false))
  }

  function handleApproveAll() {
    if (!activeSection) return
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/sections/${activeSection.id}/approve_all`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reviewed: !allReviewed }),
    }).then(() => fetchSections())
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

  return (
    <div>
      {/* Single toolbar row: section selector + pencil on left, search/actions on right */}
      <div className="flex items-center justify-between gap-4 mb-4">
        <div className="flex items-center gap-2 flex-shrink-0">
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
                className="border border-gray-300 rounded-md px-3 py-1.5 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-ring max-w-sm"
              >
                {sections.map(section => (
                  <option key={section.id} value={section.id}>
                    {section.title} ({section.qa_pairs.length})
                  </option>
                ))}
              </select>
              {activeSection && (
                <Button size="icon" variant="ghost" onClick={startEdit} aria-label="Rename section">
                  <Pencil className="w-4 h-4" />
                </Button>
              )}
            </>
          )}
        </div>

        {activeSection && (
          <div className="flex items-center gap-2">
            <Input
              placeholder="Search questions and answers…"
              value={search}
              onChange={e => setSearch(e.target.value)}
              className="w-48"
            />
            <span className="text-sm text-gray-400 whitespace-nowrap shrink-0 flex items-center gap-1">
              {reviewedCount} of {totalCount} active
              <button
                onClick={() => setInfoOpen(true)}
                className="text-gray-400 hover:text-gray-600"
                aria-label="What does active mean?"
              >
                <Info className="w-3.5 h-3.5" />
              </button>
            </span>
            <Button
              variant="outline"
              onClick={handleApproveAll}
              className="whitespace-nowrap shrink-0"
              title="Active questions appear in student search results"
            >
              {allReviewed ? 'Mark all inactive' : 'Mark all active'}
            </Button>
            <button
              aria-label="Add question"
              onClick={() => setAdding(true)}
              className="flex items-center justify-center w-8 h-8 rounded-md border border-gray-300 text-gray-500 hover:text-gray-800 hover:border-gray-400 text-lg leading-none shrink-0"
            >
              +
            </button>
          </div>
        )}
      </div>

      {/* Info dialog */}
      <Dialog open={infoOpen} onOpenChange={setInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Active vs. deleted questions</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-gray-600 mt-1 mb-4">{INFO_TEXT}</p>
          <div className="flex justify-end">
            <Button onClick={() => setInfoOpen(false)}>Got it</Button>
          </div>
        </DialogContent>
      </Dialog>

      {/* Publish row */}
      <div className="flex items-center justify-end gap-3 mb-3">
        {publishMsg && <span className="text-xs text-green-600">{publishMsg}</span>}
        {publishError && <span className="text-xs text-red-500">Publish failed — try again.</span>}
        <Button size="sm" onClick={publishChanges} disabled={publishing}>
          {publishing ? 'Publishing…' : 'Publish Changes'}
        </Button>
      </div>

      {activeSection && (
        <div className="overflow-y-auto max-h-[calc(100vh-14rem)]">
          <QATable
            sectionId={activeSection.id}
            qaPairs={filteredPairs}
            onChanged={fetchSections}
            isAdding={adding}
            onAddingChange={setAdding}
          />
        </div>
      )}
    </div>
  )
}

export default QuestionsTab
