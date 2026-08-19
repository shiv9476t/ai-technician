import { useState } from 'react'
import { Button } from '@/components/ui/button'
import { useRef } from 'react'

function UploadStage({ faqSet, onFAQSetUpdated }) {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [message, setMessage] = useState('')
  const fileInputRef = useRef(null)

  function handleUpload() {
    if (!file) return
    setUploading(true)
    setMessage('')

    const formData = new FormData()
    formData.append('file', file)

    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}/documents`, {
      method: 'POST',
      body: formData,
    })
      .then(res => res.json())
      .then(data => {
        const pages = data.page_count != null ? `${data.page_count} pages, ` : ''
        const words = `~${data.word_count.toLocaleString()} words`
        setMessage(`${data.filename} uploaded — ${pages}${words}`)
        setFile(null)
      })
      .catch(() => setMessage('Upload failed.'))
      .finally(() => setUploading(false))
  }

  function handleDoneUploading() {
    fetch(`http://127.0.0.1:5000/faq_sets/${faqSet.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ stage: 'documents_uploaded' }),
    })
      .then(res => res.json())
      .then(updatedFAQSet => onFAQSetUpdated(updatedFAQSet))
  }

  return (
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-4">
        Upload the lab manual (PDF or Word) for this FAQ set.
      </p>
        <input
          type="file"
          accept=".pdf,.docx"
          onChange={(e) => setFile(e.target.files[0])}
          ref={fileInputRef}
          className="hidden"
        />
        <Button variant="outline" onClick={() => fileInputRef.current.click()} className="mb-4">
          {file ? file.name : 'Choose File'}
        </Button>
      <div>
        <Button onClick={handleUpload} disabled={!file || uploading}>
          {uploading ? 'Uploading…' : 'Upload'}
        </Button>
      </div>
      {message && <p className="text-sm text-gray-500 mt-3">{message}</p>}
      <Button onClick={handleDoneUploading} variant="outline" className="mt-4">
        Done Uploading
      </Button>
    </div>
  )
}

export default UploadStage
