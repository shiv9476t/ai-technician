import { useState, useEffect } from 'react'
import { Plus, BookOpen } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Card, CardHeader, CardTitle } from '@/components/ui/card'
import { Badge } from '@/components/ui/badge'
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'

function getStageBadgeVariant(stage) {
  if (stage === 'new') return 'new'
  return 'secondary'
}

function ModuleCard({ module }) {
  return (
    <Card className="hover:shadow-md transition-shadow duration-150">
      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <CardTitle className="text-sm font-semibold text-gray-900 leading-snug">
            {module.name}
          </CardTitle>
          <Badge variant={getStageBadgeVariant(module.stage)} className="shrink-0 capitalize">
            {module.stage}
          </Badge>
        </div>
      </CardHeader>
    </Card>
  )
}

function NewModuleDialog({ onCreated }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState('')
  const [loading, setLoading] = useState(false)

  function handleSubmit(e) {
    e.preventDefault()
    if (!name.trim()) return
    setLoading(true)
    fetch('http://127.0.0.1:5000/modules', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ name: name.trim() }),
    })
      .then(() => {
        setOpen(false)
        setName('')
        onCreated()
      })
      .finally(() => setLoading(false))
  }

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button>
          <Plus className="h-4 w-4" />
          New Module
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Create a module</DialogTitle>
        </DialogHeader>
        <form onSubmit={handleSubmit} className="flex flex-col gap-4 mt-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="module-name">Module name</Label>
            <Input
              id="module-name"
              placeholder="e.g. Chemistry Lab 1A"
              value={name}
              onChange={(e) => setName(e.target.value)}
              autoFocus
            />
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => setOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" disabled={!name.trim() || loading}>
              {loading ? 'Creating…' : 'Create'}
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function App() {
  const [modules, setModules] = useState([])

  function fetchModules() {
    fetch('http://127.0.0.1:5000/modules')
      .then(res => res.json())
      .then(data => setModules(data))
  }

  useEffect(() => {
    fetchModules()
  }, [])

  return (
    <div className="flex h-screen bg-gray-50">
      {/* Sidebar */}
      <aside className="w-60 shrink-0 bg-[#582C83] flex flex-col">
        <div className="px-5 py-4 border-b border-white/10">
          <span className="text-white text-base font-bold tracking-tight">AI Technician</span>
        </div>
        <nav className="p-3 flex flex-col gap-0.5">
          <div className="flex items-center gap-2.5 px-3 py-2 rounded-md bg-white/15 text-white text-sm font-medium cursor-default select-none">
            <BookOpen className="h-4 w-4 shrink-0" />
            Modules
          </div>
        </nav>
      </aside>

      {/* Main content */}
      <main className="flex-1 overflow-auto">
        <div className="p-8">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-xl font-bold text-gray-900">Modules</h1>
              <p className="text-sm text-gray-500 mt-0.5">
                {modules.length} module{modules.length !== 1 ? 's' : ''}
              </p>
            </div>
            <NewModuleDialog onCreated={fetchModules} />
          </div>

          {modules.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-gray-400">
              <BookOpen className="h-9 w-9 mb-3 opacity-30" />
              <p className="text-sm">No modules yet. Create one to get started.</p>
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
              {modules.map(m => (
                <ModuleCard key={m.id} module={m} />
              ))}
            </div>
          )}
        </div>
      </main>
    </div>
  )
}

export default App
