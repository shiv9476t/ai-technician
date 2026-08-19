import { BookOpen } from 'lucide-react'

function Sidebar() {
  return (
    <aside className="w-60 shrink-0 bg-[#582C83] flex flex-col">
      <div className="px-5 py-4 border-b border-white/10">
        <span className="text-white text-base font-bold tracking-tight">AI Technician</span>
      </div>
      <nav className="p-3 flex flex-col gap-0.5">
        <div className="flex items-center gap-2.5 px-3 py-2 rounded-md bg-white/15 text-white text-sm font-medium cursor-default select-none">
          <BookOpen className="h-4 w-4 shrink-0" />
          FAQ Sets
        </div>
      </nav>
    </aside>
  )
}

export default Sidebar
