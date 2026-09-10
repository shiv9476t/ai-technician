// pages/TestChat.jsx
import { useState, useEffect, useRef } from 'react'
import { useParams } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Info } from 'lucide-react'

function TestChat() {
  const { id } = useParams()
  const [faqSet, setFaqSet] = useState(null)
  const [sections, setSections] = useState([])
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedMsgId, setSelectedMsgId] = useState(null)
  const bottomRef = useRef(null)
  const nextId = useRef(0)

  const [conversationId, setConversationId] = useState(null)
  const [diagInfoOpen, setDiagInfoOpen] = useState(false)

  // Inline edit/add form state
  // activeForm: null | 'add' | matchId (string — means editing that match)
  const [activeForm, setActiveForm] = useState(null)
  const [formQ, setFormQ] = useState('')
  const [formA, setFormA] = useState('')
  const [formSectionId, setFormSectionId] = useState(null)
  const [saveMsg, setSaveMsg] = useState(null)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}`)
      .then(res => res.json())
      .then(data => setFaqSet(data))
  }, [id])

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}/sections`)
      .then(res => res.json())
      .then(data => setSections(data))
  }, [id])

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}/conversations`, { method: 'POST' })
      .then(res => res.json())
      .then(data => setConversationId(data.id))
  }, [id])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  // Diagnostics: show selected AI message, or the most recent AI message
  const aiMessages = messages.filter(m => m.role === 'ai')
  const diagMsg = selectedMsgId != null
    ? messages.find(m => m.id === selectedMsgId)
    : aiMessages[aiMessages.length - 1] ?? null

  // Reset the inline form whenever the diagnostics message changes
  useEffect(() => {
    setActiveForm(null)
    setFormQ('')
    setFormA('')
    setSaveMsg(null)
  }, [diagMsg?.id])

  function sendMessage() {
    const text = input.trim()
    if (!text || loading || !conversationId) return

    const userMsg = { id: nextId.current++, role: 'user', text }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    setLoading(true)
    setSelectedMsgId(null)

    fetch(`http://127.0.0.1:5000/faq_sets/${id}/conversations/${conversationId}/query`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: text }),
    })
      .then(res => res.json())
      .then(data => {
        const aiMsg = {
          id: nextId.current++,
          role: 'ai',
          text: data.answer,
          matches: data.matches ?? [],
          tier: data.tier ?? null,
          source: data.source ?? 'faq_set',
          globalCategory: data.global_category ?? null,
          question: text,
        }
        setMessages(prev => [...prev, aiMsg])
      })
      .finally(() => setLoading(false))
  }

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      sendMessage()
    }
  }

  // --- Inline form helpers ---

  function openEditForm(m) {
    setActiveForm(m.id)
    setFormQ(m.question)
    setFormA(m.answer)
    setSaveMsg(null)
  }

  function openAddForm() {
    setActiveForm('add')
    setFormQ(diagMsg?.question ?? '')
    setFormA('')
    const defaultSectionId = diagMsg?.matches[0]?.section_id ?? sections[0]?.id ?? null
    setFormSectionId(defaultSectionId)
    setSaveMsg(null)
  }

  function cancelForm() {
    setActiveForm(null)
    setFormQ('')
    setFormA('')
    setSaveMsg(null)
  }

  function showSaved() {
    setActiveForm(null)
    setSaveMsg('Saved — you can ask this again now')
    setTimeout(() => setSaveMsg(null), 4000)
  }

  function saveEdit(matchId) {
    fetch(`http://127.0.0.1:5000/qa_pairs/${matchId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: formQ.trim(), answer: formA.trim(), reviewed: true }),
    })
      .then(res => { if (!res.ok) throw new Error(); showSaved() })
  }

  function saveAdd() {
    fetch(`http://127.0.0.1:5000/sections/${formSectionId}/qa_pairs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question: formQ.trim(), answer: formA.trim(), reviewed: true }),
    })
      .then(res => { if (!res.ok) throw new Error(); showSaved() })
  }

  return (
    <div className="flex h-screen bg-white">
      {/* Chat area */}
      <div className="flex flex-col flex-1 min-w-0">
        {/* Header */}
        <div className="border-b border-gray-200 px-6 py-4 flex-shrink-0 flex items-center justify-between">
          <div>
            <p className="text-xs text-gray-400 uppercase tracking-wide mb-0.5">Test Chat</p>
            <h1 className="text-lg font-semibold text-gray-900">
              {faqSet ? faqSet.name : 'Loading…'}
            </h1>
          </div>
          <Button
            variant="outline"
            onClick={() => window.open(`/faq_sets/${id}/modify`, '_blank')}
          >
            Modify Questions
          </Button>
        </div>

        {/* Messages */}
        <div className="flex-1 overflow-y-auto px-6 py-6 flex flex-col gap-4">
          {messages.length === 0 && (
            <p className="text-sm text-gray-400 text-center mt-12">
              Ask a question to start testing.
            </p>
          )}
          {messages.map(msg => (
            <div
              key={msg.id}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                onClick={() => msg.role === 'ai' && setSelectedMsgId(msg.id)}
                className={[
                  'max-w-[70%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed',
                  msg.role === 'user'
                    ? 'text-white'
                    : 'bg-gray-100 text-gray-900',
                  msg.role === 'ai' ? 'cursor-pointer hover:bg-gray-200 transition-colors' : '',
                  msg.role === 'ai' && selectedMsgId === msg.id
                    ? 'ring-2 ring-offset-1 ring-[#582C83]'
                    : '',
                ].join(' ')}
                style={msg.role === 'user' ? { backgroundColor: '#582C83' } : {}}
              >
                {msg.text}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex justify-start">
              <div className="bg-gray-100 rounded-2xl px-4 py-2.5 text-sm text-gray-400">
                Thinking…
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        {/* Input bar */}
        <div className="border-t border-gray-200 px-6 py-4 flex gap-2 flex-shrink-0">
          <Input
            placeholder="Type a question…"
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            disabled={loading || !conversationId}
            className="flex-1"
          />
          <Button
            onClick={sendMessage}
            disabled={!input.trim() || loading || !conversationId}
            style={{ backgroundColor: '#582C83' }}
            className="text-white hover:opacity-90"
          >
            Send
          </Button>
        </div>
      </div>

      {/* Diagnostics sidebar */}
      <div className="w-80 flex-shrink-0 bg-gray-50 border-l border-gray-200 flex flex-col">
        <div className="px-4 py-4 border-b border-gray-200 flex-shrink-0">
          <div className="flex items-center gap-1">
            <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
              Diagnostics
            </p>
            <button
              onClick={() => setDiagInfoOpen(true)}
              className="text-gray-400 hover:text-gray-600"
              aria-label="What is shown here?"
            >
              <Info className="w-3.5 h-3.5" />
            </button>
          </div>
          <p className="text-xs text-gray-400 mt-0.5">
            {selectedMsgId != null ? 'Selected message' : 'Most recent answer'}
          </p>
        </div>
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {!diagMsg ? (
            <p className="text-xs text-gray-400">No results yet.</p>
          ) : diagMsg.source === 'global_phrase' ? (
            <div className="flex flex-col gap-1">
              <p className="text-xs text-gray-500">
                Answered by <span className="font-medium text-gray-700">Tier 1</span> — built-in response
              </p>
              <p className="text-xs text-gray-400">
                {diagMsg.globalCategory === 'rude'
                  ? 'Matched a rude or inappropriate phrase. No FAQ content was used.'
                  : 'Matched a conversational phrase. No FAQ content was used.'}
              </p>
            </div>
          ) : (
            <div className="flex flex-col gap-3">
              {/* Tier label */}
              {diagMsg.tier != null && (
                <p className="text-xs text-gray-500">
                  Answered by{' '}
                  <span className="font-medium text-gray-700">Tier {diagMsg.tier}</span>
                  {diagMsg.tier === 1 && ' — embedding lookup'}
                  {diagMsg.tier === 2 && ' — local LLM'}
                  {diagMsg.tier === 3 && ' — cloud LLM'}
                </p>
              )}

              {/* Retrieved matches */}
              {diagMsg.matches.length === 0 ? (
                <p className="text-xs text-gray-400">No matches returned.</p>
              ) : (
                diagMsg.matches.map(m => (
                  <div key={m.id} className="bg-white border border-gray-200 rounded-md p-3">
                    <p className="text-xs text-gray-700 mb-1.5">"{m.question}"</p>
                    <p className="text-xs text-gray-500 flex items-center gap-2 flex-wrap">
                      <span>{m.confidence_label}{' '}<span className="text-gray-400">({m.confidence_percent}%)</span></span>
                      {m.source === 'technician' && (
                        <span className="text-[10px] text-gray-400 bg-gray-100 rounded px-1.5 py-0.5 leading-none">Original</span>
                      )}
                      {m.source === 'generated' && (
                        <span className="text-[10px] text-gray-400 bg-gray-100 rounded px-1.5 py-0.5 leading-none">AI variant</span>
                      )}
                    </p>
                  </div>
                ))
              )}

              {/* Edit / Add section */}
              <div className="pt-3 border-t border-gray-200">
                <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide mb-2">Fix This Answer</p>

                {/* Edit button + inline form per match — only for canonical (non-generated) pairs.
                    AI variants are read-only here; they can only be deleted via Modify Questions. */}
                <div className="flex flex-col gap-2 mb-2">
                  {diagMsg.matches.map(m => {
                    if (m.source === 'generated') return null
                    const label = m.question.length > 35
                      ? m.question.slice(0, 35) + '…'
                      : m.question
                    return (
                      <div key={m.id}>
                        {activeForm !== m.id && (
                          <button
                            className="text-xs text-left hover:underline"
                            style={{ color: '#582C83' }}
                            onClick={() => openEditForm(m)}
                          >
                            Edit "{label}"
                          </button>
                        )}
                        {activeForm === m.id && (
                          <div className="flex flex-col gap-2 bg-white border border-gray-200 rounded-md p-3">
                            <Input
                              value={formQ}
                              onChange={e => setFormQ(e.target.value)}
                              placeholder="Question"
                              className="text-xs h-8"
                            />
                            <textarea
                              value={formA}
                              onChange={e => setFormA(e.target.value)}
                              placeholder="Answer"
                              rows={3}
                              className="w-full rounded-md border border-input bg-background px-3 py-2 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring resize-none"
                            />
                            <div className="flex gap-1">
                              <Button
                                size="sm"
                                onClick={() => saveEdit(m.id)}
                                disabled={!formQ.trim() || !formA.trim()}
                                className="text-white"
                                style={{ backgroundColor: '#582C83' }}
                              >
                                Save
                              </Button>
                              <Button size="sm" variant="ghost" onClick={cancelForm}>
                                Cancel
                              </Button>
                            </div>
                          </div>
                        )}
                      </div>
                    )
                  })}
                </div>

                {/* Add new question */}
                {activeForm !== 'add' && (
                  <button
                    className="text-xs hover:underline"
                    style={{ color: '#582C83' }}
                    onClick={openAddForm}
                  >
                    + Add this as a new question
                  </button>
                )}
                {activeForm === 'add' && (
                  <div className="flex flex-col gap-2 bg-white border border-gray-200 rounded-md p-3">
                    <Input
                      value={formQ}
                      onChange={e => setFormQ(e.target.value)}
                      placeholder="Question"
                      className="text-xs h-8"
                    />
                    <textarea
                      value={formA}
                      onChange={e => setFormA(e.target.value)}
                      placeholder="Answer"
                      rows={3}
                      className="w-full rounded-md border border-input bg-background px-3 py-2 text-xs shadow-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring resize-none"
                    />
                    {sections.length > 0 && (
                      <select
                        value={formSectionId ?? ''}
                        onChange={e => setFormSectionId(Number(e.target.value))}
                        className="border border-gray-300 rounded-md px-2 py-1 text-xs bg-white focus:outline-none focus:ring-1 focus:ring-ring"
                      >
                        {sections.map(s => (
                          <option key={s.id} value={s.id}>{s.title}</option>
                        ))}
                      </select>
                    )}
                    <div className="flex gap-1">
                      <Button
                        size="sm"
                        onClick={saveAdd}
                        disabled={!formQ.trim() || !formA.trim() || !formSectionId}
                        className="text-white"
                        style={{ backgroundColor: '#582C83' }}
                      >
                        Save
                      </Button>
                      <Button size="sm" variant="ghost" onClick={cancelForm}>
                        Cancel
                      </Button>
                    </div>
                  </div>
                )}

                {saveMsg && (
                  <p className="text-xs text-green-600 mt-2">{saveMsg}</p>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      <Dialog open={diagInfoOpen} onOpenChange={setDiagInfoOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Diagnostics</DialogTitle>
          </DialogHeader>
          <p className="text-sm text-gray-600 mt-1 mb-4">
            Shows which FAQ entries were matched to the student's question, and how confident the system is in each match. Low confidence means the system may not have a good answer for this question.
          </p>
          <div className="flex justify-end">
            <Button onClick={() => setDiagInfoOpen(false)}>Got it</Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

export default TestChat
