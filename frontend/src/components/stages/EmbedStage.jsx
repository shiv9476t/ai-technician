// components/stages/EmbedStage.jsx
import { useState } from 'react'
import { Button } from '@/components/ui/button'

function EmbedStage({ module, onModuleUpdated }) {
  const [embedding, setEmbedding] = useState(false)
  const [error, setError] = useState('')

  function handleEmbed() {
    setEmbedding(true)
    setError('')

    fetch(`http://127.0.0.1:5000/modules/${module.id}/embed`, {
      method: 'POST',
    })
      .then(res => res.json())
      .then(() => {
        return fetch(`http://127.0.0.1:5000/modules/${module.id}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ stage: 'embedded' }),
        })
      })
      .then(res => res.json())
      .then(updatedModule => onModuleUpdated(updatedModule))
      .catch(() => setError('Embedding failed. Please try again.'))
      .finally(() => setEmbedding(false))
  }

  return (
    <div className="max-w-md">
      <p className="text-sm text-gray-600 mb-4">
        Generate embeddings for all approved FAQ pairs, preparing them for retrieval testing.
      </p>
      <Button onClick={handleEmbed} disabled={embedding}>
        {embedding ? 'Embedding…' : 'Generate Embeddings'}
      </Button>
      {error && <p className="text-sm text-red-500 mt-3">{error}</p>}
    </div>
  )
}

export default EmbedStage