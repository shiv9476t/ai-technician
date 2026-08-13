import { useState, useEffect } from 'react'

function App() {
  const [modules, setModules] = useState([])
  const [newName, setNewName] = useState('')

  useEffect(() => {
    fetch('http://127.0.0.1:5000/modules')
        .then(res => res.json())
        .then(data => setModules(data))
  }, [])

    function handleCreate() {
      fetch('http://127.0.0.1:5000/modules', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: newName })
      })
        .then(() => {
          fetch('http://127.0.0.1:5000/modules')
            .then(res => res.json())
            .then(data => setModules(data))
        })
    }

  return (
    <div>
      <h1>Modules</h1>
      <input
        type="text"
        value={newName}
        onChange={(e) => setNewName(e.target.value)}
      />
      <button onClick={handleCreate}>Create Module</button>
      <ul>
        {modules.map(m => (
          <li key={m.id}>{m.name} — {m.stage}</li>
        ))}
      </ul>
    </div>
  )
}

export default App