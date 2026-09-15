import { useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { X } from 'lucide-react'

let nextLocalId = 0

function UploadStage({ faqSet, onFAQSetUpdated }) {
  const [files, setFiles] = useState([])
  const [isDragging, setIsDragging] = useState(false)
  const [proceedError, setProceedError] = useState(null)
  const fileInputRef = useRef(null)

  const canProceed = files.some(f => f.status === 'done' && f.role === 'lab_script')

  function updateFile(localId, patch) {
    setFiles(prev => prev.map(f => f.localId === localId ? { ...f, ...patch } : f))
  }

  function uploadFile(file) {
    const localId = nextLocalId++
    setFiles(prev => [...prev, { localId, docId: null, name: file.name, status: 'uploading', summary: '', role: 'lab_script' }])

    const formData = new FormData()
    formData.append('file', file)
    formData.append('role', 'lab_script')

    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/documents`, {
      method: 'POST',
      body: formData,
    })
      .then(res => { if (!res.ok) throw new Error(); return res.json() })
      .then(data => {
        const pages = data.page_count != null ? `${data.page_count} pages, ` : ''
        const words = `~${data.word_count.toLocaleString()} words`
        updateFile(localId, { docId: data.id, status: 'done', summary: `${pages}${words}` })
      })
      .catch(() => updateFile(localId, { status: 'error' }))
  }

  function handleFiles(fileList) {
    Array.from(fileList).forEach(uploadFile)
  }

  function handleInputChange(e) {
    handleFiles(e.target.files)
    e.target.value = ''
  }

  function handleDragOver(e) {
    e.preventDefault()
    setIsDragging(true)
  }

  function handleDragLeave(e) {
    if (!e.currentTarget.contains(e.relatedTarget)) {
      setIsDragging(false)
    }
  }

  function handleDrop(e) {
    e.preventDefault()
    setIsDragging(false)
    handleFiles(e.dataTransfer.files)
  }

  function changeRole(localId, docId, role) {
    updateFile(localId, { role })
    if (docId != null) {
      fetch(`http://127.0.0.1:5000/documents/${docId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ role }),
      })
    }
  }

  function deleteFile(localId, docId) {
    if (docId == null) {
      setFiles(prev => prev.filter(f => f.localId !== localId))
      return
    }
    fetch(`http://127.0.0.1:5000/documents/${docId}`, { method: 'DELETE' })
      .then(res => { if (!res.ok) throw new Error() })
      .then(() => setFiles(prev => prev.filter(f => f.localId !== localId)))
  }

  function handleDoneUploading() {
    setProceedError(null)
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stage: 'to_generate' }),
    })
      .then(res => res.ok ? res.json() : res.json().then(e => Promise.reject(e.error)))
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
      .catch(msg => setProceedError(typeof msg === 'string' ? msg : 'Something went wrong.'))
  }

  return (
    <div className="max-w-lg">
      <p className="text-sm text-gray-600 mb-6">
        Upload the lab manual (PDF or Word) for this FAQ set.
      </p>

      {/* Drop zone */}
      <div
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
        onDrop={handleDrop}
        onClick={() => fileInputRef.current.click()}
        className={[
          'flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 cursor-pointer transition-colors',
          isDragging
            ? 'border-[#582C83] bg-purple-50'
            : 'border-gray-300 bg-gray-50 hover:border-gray-400 hover:bg-gray-100',
        ].join(' ')}
      >
        <p className="text-sm font-medium text-gray-700">
          {isDragging ? 'Drop files here' : 'Click to select files, or drag and drop'}
        </p>
        <p className="text-xs text-gray-400">PDF or Word (.docx)</p>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx"
          multiple
          onChange={handleInputChange}
          className="hidden"
        />
      </div>

      {/* File rows */}
      {files.length > 0 && (
        <ul className="mt-4 flex flex-col gap-2">
          {files.map(f => (
            <li
              key={f.localId}
              className="flex items-center justify-between gap-3 rounded-lg border border-gray-200 bg-white px-4 py-3"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-gray-800 truncate">{f.name}</p>
                {f.status === 'uploading' && (
                  <p className="text-xs text-gray-400 mt-0.5">Uploading…</p>
                )}
                {f.status === 'done' && (
                  <p className="text-xs text-gray-500 mt-0.5">{f.summary}</p>
                )}
                {f.status === 'done' && (
                  <select
                    value={f.role}
                    onChange={e => changeRole(f.localId, f.docId, e.target.value)}
                    className="mt-1.5 text-xs border border-gray-200 rounded px-1.5 py-0.5 text-gray-600 bg-white"
                  >
                    <option value="lab_script">Lab worksheet</option>
                    <option value="equipment_manual">Equipment manual</option>
                  </select>
                )}
                {f.status === 'error' && (
                  <p className="text-xs text-red-500 mt-0.5">Upload failed</p>
                )}
              </div>
              {f.status !== 'uploading' && (
                <button
                  onClick={() => deleteFile(f.localId, f.docId)}
                  className="shrink-0 text-gray-400 hover:text-gray-600 transition-colors"
                  aria-label={`Remove ${f.name}`}
                >
                  <X className="w-4 h-4" />
                </button>
              )}
            </li>
          ))}
        </ul>
      )}

      {proceedError && <p className="text-sm text-red-500 mt-2">{proceedError}</p>}
      <Button onClick={handleDoneUploading} variant="outline" className="mt-6" disabled={!canProceed}>
        Done Uploading
      </Button>
    </div>
  )
}

export default UploadStage
