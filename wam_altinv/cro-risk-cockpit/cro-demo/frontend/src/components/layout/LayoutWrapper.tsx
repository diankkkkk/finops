import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import Sidebar from './Sidebar'
import Header from './Header'
import ChatDrawer from './ChatDrawer'
import LivePriceTicker from './LivePriceTicker'

export default function LayoutWrapper({ children }: { children: ReactNode }) {
  const [chatOpen, setChatOpen] = useState(false)

  // Demo tour driver: the tour fires window events to open/close the chat
  // drawer so steps that reference Genie don't make the rep click first.
  useEffect(() => {
    const open  = () => setChatOpen(true)
    const close = () => setChatOpen(false)
    window.addEventListener('demo:open-chat',  open  as EventListener)
    window.addEventListener('demo:close-chat', close as EventListener)
    return () => {
      window.removeEventListener('demo:open-chat',  open  as EventListener)
      window.removeEventListener('demo:close-chat', close as EventListener)
    }
  }, [])

  return (
    // h-screen + overflow-hidden pins the layout to the viewport —
    // inner sections scroll independently, nothing spills past the fold.
    <div className="h-screen flex overflow-hidden">
      <Sidebar />

      {/* Everything to the right of the sidebar */}
      <div className="ml-[220px] flex-1 flex flex-col min-w-0 h-screen">
        <Header onOpenChat={() => setChatOpen(!chatOpen)} chatOpen={chatOpen} />
        <LivePriceTicker />

        {/* Content row fills remaining height exactly */}
        <div className="flex flex-1 min-h-0">
          <main className="flex-1 min-w-0 p-5 bg-[#020817] overflow-y-auto">
            {children}
          </main>

          {/* Genie panel — width is user-resizable via the drag handle on its left edge */}
          <ChatDrawer open={chatOpen} onClose={() => setChatOpen(false)} />
        </div>
      </div>
    </div>
  )
}
