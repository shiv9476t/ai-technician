import { useState, useEffect } from 'react'
import { CheckCircle } from 'lucide-react'
import { Button } from '@/components/ui/button'

function GreyListTab({ faqSet, onUnresolvedCountChange }) {
  const [questions, setQuestions] = useState([])
  const [loading, setLoading] = useState(true)
  const [sections, setSections] = useState([])
  const [answeringId, setAnsweringId] = useState(null)
  const [questionText, setQuestionText] = useState('')
  const [answerText, setAnswerText] = useState('')
  const [selectedSectionId, setSelectedSectionId] = useState(null)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/unanswered_questions`)
      .then(res => res.json())
      .then(data => { setQuestions(data); setLoading(false) })
  }, [faqSet.id])

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/sections`)
      .then(res => res.json())
      .then(data => setSections(data))
  }, [faqSet.id])

  const unresolved = questions.filter(q => q.status === 'unresolved')

  useEffect(() => {
    onUnresolvedCountChange(unresolved.length)
  }, [unresolved.length])

  function markIrrelevant(id) {
    fetch(`http://127.0.0.1:5000/unanswered_questions/${id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: 'irrelevant' }),
    }).then(() => setQuestions(prev => prev.filter(q => q.id !== id)))
  }

  function openAnswerForm(q) {
    setAnsweringId(q.id)
    setQuestionText(q.question_text)
    setAnswerText('')
    setSelectedSectionId(sections[0]?.id ?? null)
  }

  function cancelAnswer() {
    setAnsweringId(null)
    setQuestionText('')
    setAnswerText('')
  }

  function saveAnswer(q) {
    if (!questionText.trim() || !answerText.trim() || !selectedSectionId) return
    fetch(`http://127.0.0.1:5000/sections/${selectedSectionId}/qa_pairs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: questionText.trim(), answer: answerText.trim(), reviewed: true }),
    })
      .then(res => { if (!res.ok) throw new Error() })
      .then(() =>
        fetch(`http://127.0.0.1:5000/unanswered_questions/${q.id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ status: 'answered' }),
        })
      )
      .then(() => setQuestions(prev => prev.filter(uq => uq.id !== q.id)))
      .catch(() => {})
  }

  if (loading) return <p className="text-sm text-gray-400">Loading…</p>

  if (unresolved.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-24 text-gray-400">
        <CheckCircle className="h-9 w-9 mb-3 opacity-30" />
        <p className="text-sm">No unanswered questions right now — nice work!</p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-3 max-w-2xl">
      {unresolved.map(q => (
        <div key={q.id} className="bg-white border border-gray-200 rounded-md p-4">
          <p className="text-sm text-gray-900 mb-3">{q.question_text}</p>
          <p className="text-xs text-gray-400 mb-2">
            Asked {new Date(q.asked_at).toLocaleString()}
          </p>

          {answeringId === q.id ? (
            <div className="flex flex-col gap-2">
              <textarea
                value={questionText}
                onChange={e => setQuestionText(e.target.value)}
                placeholder="Question…"
                rows={2}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring resize-none"
              />
              <textarea
                value={answerText}
                onChange={e => setAnswerText(e.target.value)}
                placeholder="Write an answer…"
                rows={3}
                className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring resize-none"
              />
              {sections.length > 0 && (
                <div>
                  <p className="text-xs text-gray-500 mb-1">Add to section:</p>
                  <select
                    value={selectedSectionId ?? ''}
                    onChange={e => setSelectedSectionId(Number(e.target.value))}
                    className="border border-gray-300 rounded-md px-3 py-1.5 text-sm bg-white focus:outline-none focus:ring-1 focus:ring-ring max-w-sm"
                  >
                    {sections.map(s => (
                      <option key={s.id} value={s.id}>{s.title}</option>
                    ))}
                  </select>
                </div>
              )}
              <div className="flex gap-2">
                <Button
                  size="sm"
                  onClick={() => saveAnswer(q)}
                  disabled={!questionText.trim() || !answerText.trim() || !selectedSectionId}
                >
                  Save &amp; Add to FAQ
                </Button>
                <Button size="sm" variant="outline" onClick={cancelAnswer}>
                  Cancel
                </Button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <Button size="sm" onClick={() => openAnswerForm(q)}>
                Answer this
              </Button>
              <Button size="sm" variant="outline" onClick={() => markIrrelevant(q.id)}>
                Mark as irrelevant
              </Button>
            </div>
          )}
        </div>
      ))}
    </div>
  )
}

export default GreyListTab
