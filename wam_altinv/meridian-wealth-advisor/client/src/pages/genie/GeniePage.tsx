import { AdvisorChat } from '../../components/chat/AdvisorChat';
import { ChatHistory } from '../../components/chat/ChatHistory';
import { exportChatPdf } from '../../components/chat/exportChatPdf';
import { useAdvisor } from '../../contexts/AdvisorContext';

const PRIMARY_CHIPS = [
  'Which households have unreviewed or flagged trust documents?',
  'Summarize the Miller irrevocable trust — distribution and spendthrift clauses',
  'Which households have the most assets held away from Meridian Partners?',
  'Draft outreach to the Whitfield family about the QTIP trust review',
];

const SECONDARY_CHIPS = [
  'What is the status of the Whitfield marital/QTIP trust review and next-gen governance opportunity?',
  'Which households have the largest wallet-share growth opportunity?',
  'What formation gaps remain on the Nakamura grantor trust?',
  'Show households with an upcoming relationship review this quarter',
  'Which trusts were flagged Review Needed by the Clause Intelligence agent?',
];

export function GeniePage() {
  const { advisor } = useAdvisor();
  return (
    <div className="space-y-4 max-w-[1400px]">
      <div>
        <h2 className="text-2xl font-semibold tracking-tight text-foreground">Advisor Chat</h2>
        <p className="text-sm text-muted-foreground mt-0.5">
          Powered by the multi-agent supervisor — Genie SQL plus the Knowledge Assistant for filings, transcripts, and
          signals.
        </p>
      </div>
      <div
        className="border rounded-lg overflow-hidden bg-card shadow-sm flex flex-col"
        style={{ height: 'calc(100vh - 180px)', minHeight: '600px' }}
      >
        <div className="h-[2px] bg-brand-gold flex-shrink-0" aria-hidden />
        <div className="flex flex-1 min-h-0">
          <div className="w-[260px] flex-shrink-0 min-h-0">
            <ChatHistory onExport={(c) => exportChatPdf(c, { name: advisor.name, title: advisor.title })} />
          </div>
          <div className="flex-1 min-w-0 min-h-0">
            <AdvisorChat
              mode="panel"
              primaryChips={PRIMARY_CHIPS}
              secondaryChips={SECONDARY_CHIPS}
              onExport={(c) => exportChatPdf(c, { name: advisor.name, title: advisor.title })}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
