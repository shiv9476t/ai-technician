import { useState } from 'react'
import { Button } from '@/components/ui/button'

function UploadStage({ module }) {
  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [message, setMessage] = useState('')

  function handleUpload() {
    if (!file) return
    setUploading(true)
    setMessage('')

    const formData = new FormData()
    formData.append('file', file)

    fetch(`http://127.0.0.1:5000/modules/${module.id}/documents`, {
      method: 'POST',
      body: formData,
    })
      .then(res => res.json())
      .then(() => {
        setMessage('Uploaded successfully.')
        setFile(null)
      })
      .catch(() => setMessage('Upload failed.'))
      .finally(() => setUploading(false))
  }

  return (
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-4">
        Upload the lab manual (PDF or Word) for this module.
      </p>
      <input
        type="file"
        accept=".pdf,.docx"
        onChange={(e) => setFile(e.target.files[0])}
        className="mb-4 text-sm"
      />
      <div>
        <Button onClick={handleUpload} disabled={!file || uploading}>
          {uploading ? 'Uploading…' : 'Upload'}
        </Button>
      </div>
      {message && <p className="text-sm text-gray-500 mt-3">{message}</p>}
    </div>
  )
}

export default UploadStage