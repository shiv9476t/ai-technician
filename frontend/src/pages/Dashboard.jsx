import { useState, useEffect } from 'react'
import { BookOpen } from 'lucide-react'
import Sidebar from '@/components/Sidebar'
import FAQSetCard from '@/components/FAQSetCard'
import NewFAQSetDialog from '@/components/NewFAQSetDialog'
import { Input } from '@/components/ui/input'

function Dashboard() {
  const [faqSets, setFAQSets] = useState([])
  const [search, setSearch] = useState('')

  function fetchFAQSets() {
    fetch('http://127.0.0.1:5000/faq_sets')
      .then(res => res.json())
      .then(data => setFAQSets(data))
  }

  useEffect(() => {
    fetchFAQSets()
  }, [])

  const filtered = faqSets.filter(f =>
    f.name.toLowerCase().includes(search.toLowerCase())
  )

  return (
    <div className="flex h-screen bg-gray-50">
      <Sidebar />
      <main className="flex-1 overflow-auto">
        <div className="p-8">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-xl font-bold text-gray-900">FAQ Sets</h1>
              <p className="text-sm text-gray-500 mt-0.5">
                {faqSets.length} FAQ set{faqSets.length !== 1 ? 's' : ''}
              </p>
            </div>
            <NewFAQSetDialog onCreated={fetchFAQSets} />
          </div>

          {faqSets.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-24 text-gray-400">
              <BookOpen className="h-9 w-9 mb-3 opacity-30" />
              <p className="text-sm">No FAQ sets yet. Create one to get started.</p>
            </div>
          ) : (
            <>
              <Input
                placeholder="Search FAQ sets…"
                value={search}
                onChange={e => setSearch(e.target.value)}
                className="mb-4 max-w-sm"
              />
              {filtered.length === 0 ? (
                <p className="text-sm text-gray-400 mt-6">No FAQ sets match your search.</p>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
                  {filtered.map(f => (
                    <FAQSetCard key={f.id} faqSet={f} onDeleted={id => setFAQSets(prev => prev.filter(f => f.id !== id))} />
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  )
}

export default Dashboard
