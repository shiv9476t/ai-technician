// components/QATable.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

function QATable({ sectionId, qaPairs, onChanged }) {
  const [editingId, setEditingId] = useState(null)
  const [editQuestion, setEditQuestion] = useState('')
  const [editAnswer, setEditAnswer] = useState('')

  const [adding, setAdding] = useState(false)
  const [newQuestion, setNewQuestion] = useState('')
  const [newAnswer, setNewAnswer] = useState('')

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
      .then(() => {
        setEditingId(null)
        onChanged()
      })
  }

  function deleteQA(id) {
    fetch(`http://127.0.0.1:5000/qa_pairs/${id}`, { method: 'DELETE' })
      .then(() => onChanged())
  }

  function saveNew() {
    if (!newQuestion.trim() || !newAnswer.trim()) return
    fetch(`http://127.0.0.1:5000/sections/${sectionId}/qa_pairs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: newQuestion, answer: newAnswer }),
    })
      .then(() => {
        setAdding(false)
        setNewQuestion('')
        setNewAnswer('')
        onChanged()
      })
  }

  return (
    <div className="flex flex-col gap-3">
      {qaPairs.map(qa => (
        <div key={qa.id} className="border border-gray-200 rounded-md p-4">
          {editingId === qa.id ? (
            <div className="flex flex-col gap-2">
              <Input value={editQuestion} onChange={(e) => setEditQuestion(e.target.value)} />
              <Input value={editAnswer} onChange={(e) => setEditAnswer(e.target.value)} />
              <div className="flex gap-2">
                <Button onClick={() => saveEdit(qa.id)}>Save</Button>
                <Button variant="outline" onClick={() => setEditingId(null)}>Cancel</Button>
              </div>
            </div>
          ) : (
            <div>
              <p className="font-medium text-sm text-gray-900">{qa.question}</p>
              <p className="text-sm text-gray-600 mt-1">{qa.answer}</p>
              <div className="flex gap-2 mt-3">
                <Button variant="outline" onClick={() => startEdit(qa)}>Edit</Button>
                <Button variant="outline" onClick={() => deleteQA(qa.id)}>Delete</Button>
              </div>
            </div>
          )}
        </div>
      ))}

      {adding ? (
        <div className="border border-gray-200 rounded-md p-4">
          <div className="flex flex-col gap-2">
            <Input
              placeholder="Question"
              value={newQuestion}
              onChange={(e) => setNewQuestion(e.target.value)}
              autoFocus
            />
            <Input
              placeholder="Answer"
              value={newAnswer}
              onChange={(e) => setNewAnswer(e.target.value)}
            />
            <div className="flex gap-2">
              <Button onClick={saveNew} disabled={!newQuestion.trim() || !newAnswer.trim()}>
                Add
              </Button>
              <Button variant="outline" onClick={() => setAdding(false)}>
                Cancel
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <Button variant="outline" onClick={() => setAdding(true)} className="self-start">
          + Add Question
        </Button>
      )}
    </div>
  )
}

export default QATable