// pages/TestChat.jsx
import { useState, useEffect, useRef } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

function TestChat() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [faqSet, setFaqSet] = useState(null)
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [loading, setLoading] = useState(false)
  const [selectedMsgId, setSelectedMsgId] = useState(null)
  const bottomRef = useRef(null)
  const nextId = useRef(0)

  useEffect(() => {
    fetch(`http://127.0.0.1:5000/faq_sets/${id}`)
      .then(res => res.json())
      .then(data => setFaqSet(data))
  }, [id])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  function sendMessage() {
    const text = input.trim()
    if (!text || loading) return

    const userMsg = { id: nextId.current++, role: 'user', text }
    setMessages(prev => [...prev, userMsg])
    setInput('')
    setLoading(true)
    setSelectedMsgId(null)

    fetch(`http://127.0.0.1:5000/faq_sets/${id}/query`, {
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

  // Diagnostics: show selected AI message, or the most recent AI message
  const aiMessages = messages.filter(m => m.role === 'ai')
  const diagMsg = selectedMsgId != null
    ? messages.find(m => m.id === selectedMsgId)
    : aiMessages[aiMessages.length - 1] ?? null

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
          <Button variant="outline" onClick={() => navigate(`/faq_sets/${id}`)}>
            Back to Review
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
            disabled={loading}
            className="flex-1"
          />
          <Button
            onClick={sendMessage}
            disabled={!input.trim() || loading}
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
          <p className="text-xs font-semibold text-gray-500 uppercase tracking-wide">
            Diagnostics
          </p>
          <p className="text-xs text-gray-400 mt-0.5">
            {selectedMsgId != null ? 'Selected message' : 'Most recent answer'}
          </p>
        </div>
        <div className="flex-1 overflow-y-auto px-4 py-4">
          {!diagMsg ? (
            <p className="text-xs text-gray-400">No results yet.</p>
          ) : (
            <div className="flex flex-col gap-3">
              {diagMsg.matches.length === 0 ? (
                <p className="text-xs text-gray-400">No matches returned.</p>
              ) : (
                diagMsg.matches.map(m => (
                  <div key={m.id} className="bg-white border border-gray-200 rounded-md p-3">
                    <p className="text-xs text-gray-700 mb-1.5">"{m.question}"</p>
                    <p className="text-xs text-gray-500">
                      {m.confidence_label}{' '}
                      <span className="text-gray-400">({m.confidence_percent}%)</span>
                    </p>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

export default TestChat
