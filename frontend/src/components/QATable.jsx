// components/QATable.jsx
import { useState } from 'react'
import { ChevronDown, ChevronUp, Info } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'

function QARow({ qa, variants, isEditing, onStartEdit, onSaveEdit, onCancelEdit, onDelete, onToggleReviewed, editQuestion, editAnswer, onEditQuestionChange, onEditAnswerChange }) {
  const [expanded, setExpanded] = useState(false)
  const [variantsOpen, setVariantsOpen] = useState(false)

  const showExpanded = expanded || isEditing
  const hasVariants = variants && variants.length > 0

  function handleHeaderClick() {
    if (!isEditing) setExpanded(prev => !prev)
  }

  function handleCheckbox(e) {
    e.stopPropagation()
    onToggleReviewed(qa.id, !qa.reviewed)
  }

  function handleVariantsToggle(e) {
    e.stopPropagation()
    setVariantsOpen(prev => !prev)
  }

  return (
    <div className={`border rounded-md transition-colors ${qa.reviewed ? 'border-gray-100 bg-gray-50/60' : 'border-gray-200 bg-white'}`}>
      <div
        className="flex items-center gap-3 px-4 py-3 cursor-pointer select-none"
        onClick={handleHeaderClick}
      >
        <input
          type="checkbox"
          checked={qa.reviewed}
          onChange={handleCheckbox}
          onClick={e => e.stopPropagation()}
          className="shrink-0 h-4 w-4 accent-[#582C83] cursor-pointer"
        />
        <span className={`flex-1 text-sm font-medium truncate ${qa.reviewed ? 'text-gray-400' : 'text-gray-900'}`}>
          {qa.question}
        </span>
        {hasVariants && (
          <button
            onClick={handleVariantsToggle}
            className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-600 shrink-0 mr-1"
          >
            {variantsOpen ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
            {variants.length} AI variant{variants.length !== 1 ? 's' : ''}
          </button>
        )}
        {showExpanded
          ? <ChevronUp className="h-4 w-4 text-gray-400 shrink-0" />
          : <ChevronDown className="h-4 w-4 text-gray-400 shrink-0" />}
      </div>

      {showExpanded && (
        <div className="px-4 pb-4 pl-11">
          {isEditing ? (
            <div className="flex flex-col gap-2">
              <Input value={editQuestion} onChange={e => onEditQuestionChange(e.target.value)} />
              <Input value={editAnswer} onChange={e => onEditAnswerChange(e.target.value)} />
              <div className="flex gap-2 mt-1">
                <Button onClick={() => onSaveEdit(qa.id)}>Save</Button>
                <Button variant="outline" onClick={onCancelEdit}>Cancel</Button>
              </div>
            </div>
          ) : (
            <>
              <p className="text-sm text-gray-600 mb-3">{qa.answer}</p>
              <div className="flex gap-2">
                <Button variant="outline" onClick={() => { setExpanded(true); onStartEdit(qa) }}>Edit</Button>
                <Button variant="outline" onClick={() => onDelete(qa.id)}>Delete</Button>
              </div>
            </>
          )}
        </div>
      )}

      {variantsOpen && hasVariants && (
        <div className="border-t border-gray-100 px-4 pt-2 pb-3 pl-11 flex flex-col gap-1">
          <p className="text-xs text-gray-400 mb-1 flex items-center gap-1">
            AI-generated variants
            <Tooltip>
              <TooltipTrigger asChild>
                <button type="button" className="cursor-help text-gray-400 hover:text-gray-600">
                  <Info className="h-3 w-3" />
                </button>
              </TooltipTrigger>
              <TooltipContent>
                AI-generated variants are automatically replaced if you edit this question's wording — you don't need to manage them manually unless you want to remove one you think is incorrect.
              </TooltipContent>
            </Tooltip>
          </p>
          {variants.map(v => (
            <div key={v.id} className="flex items-center gap-2 py-0.5">
              <span className="flex-1 text-xs text-gray-500">{v.question}</span>
              <Button variant="outline" size="sm" onClick={() => onDelete(v.id)}>Delete</Button>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function QATable({ sectionId, qaPairs, onChanged, isAdding, onAddingChange }) {
  const [editingId, setEditingId] = useState(null)
  const [editQuestion, setEditQuestion] = useState('')
  const [editAnswer, setEditAnswer] = useState('')
  const [newQuestion, setNewQuestion] = useState('')
  const [newAnswer, setNewAnswer] = useState('')
  const [verificationError, setVerificationError] = useState(false)

  function showVerificationError() {
    setVerificationError(true)
    setTimeout(() => setVerificationError(false), 5000)
  }

  function startEdit(qa) {
    setEditingId(qa.id)
    setEditQuestion(qa.question)
    setEditAnswer(qa.answer)
  }

  function saveEdit(id) {
    fetch(`http://127.0.0.1:5000/qa_pairs/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: editQuestion, answer: editAnswer }),
    })
      .then(res => {
        if (res.status === 409) { showVerificationError(); return }
        setEditingId(null)
        onChanged()
      })
  }

  function deleteQA(id) {
    fetch(`http://127.0.0.1:5000/qa_pairs/${id}`, { method: 'DELETE' })
      .then(res => {
        if (res.status === 409) { showVerificationError(); return }
        onChanged()
      })
  }

  function toggleReviewed(id, value) {
    fetch(`http://127.0.0.1:5000/qa_pairs/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ reviewed: value }),
    })
      .then(res => {
        if (res.status === 409) { showVerificationError(); return }
        onChanged()
      })
  }

  function saveNew() {
    if (!newQuestion.trim() || !newAnswer.trim()) return
    fetch(`http://127.0.0.1:5000/sections/${sectionId}/qa_pairs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: newQuestion, answer: newAnswer }),
    })
      .then(res => {
        if (res.status === 409) { showVerificationError(); return }
        onAddingChange(false)
        setNewQuestion('')
        setNewAnswer('')
        onChanged()
      })
  }

  return (
    <div className="flex flex-col gap-2">
      {verificationError && (
        <p className="text-sm text-amber-600 mb-1">
          Self-improvement is in progress — please try again shortly.
        </p>
      )}
      {isAdding && (
        <div className="border border-gray-200 rounded-md p-4 bg-white">
          <div className="flex flex-col gap-2">
            <Input
              placeholder="Question"
              value={newQuestion}
              onChange={e => setNewQuestion(e.target.value)}
              autoFocus
            />
            <Input
              placeholder="Answer"
              value={newAnswer}
              onChange={e => setNewAnswer(e.target.value)}
            />
            <div className="flex gap-2">
              <Button onClick={saveNew} disabled={!newQuestion.trim() || !newAnswer.trim()}>
                Add
              </Button>
              <Button variant="outline" onClick={() => onAddingChange(false)}>
                Cancel
              </Button>
            </div>
          </div>
        </div>
      )}

      {qaPairs.map(qa => (
        <QARow
          key={qa.id}
          qa={qa}
          variants={qa.variants ?? []}
          isEditing={editingId === qa.id}
          onStartEdit={startEdit}
          onSaveEdit={saveEdit}
          onCancelEdit={() => setEditingId(null)}
          onDelete={deleteQA}
          onToggleReviewed={toggleReviewed}
          editQuestion={editQuestion}
          editAnswer={editAnswer}
          onEditQuestionChange={setEditQuestion}
          onEditAnswerChange={setEditAnswer}
        />
      ))}
    </div>
  )
}

export default QATable
