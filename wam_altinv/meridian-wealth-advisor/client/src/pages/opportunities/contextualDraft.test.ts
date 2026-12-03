import { describe, it, expect } from 'vitest';
import { buildContextualDraft } from './contextualDraft';

const BANNED = [
  'Frame the',
  'Lead with',
  'Acknowledge',
  'Follow up on',
  'Reference recent activity',
  'Highlight',
  'Reinforce the value',
  'Explore centralizing',
  'Discuss consolidating',
];

describe('buildContextualDraft advisor voice', () => {
  it('never emits coaching phrasing even when talking points contain it', () => {
    const points = [
      'Frame the conversation around this relationship expansion opportunity.',
      'Lead with the 87% conversion probability and high responsiveness to prioritize outreach.',
      'Follow up on Jennifer\'s note: "Reviewed trust".',
    ];
    const draft = buildContextualDraft('', points, {
      title: 'trust and estate expansion',
      responsiveness: 'High',
    });
    for (const b of BANNED) expect(draft).not.toContain(b);
  });

  it('reads as a first-person advisor note', () => {
    const draft = buildContextualDraft('', ['Discuss consolidating the $28M in held-away assets.'], {
      title: 'consolidation',
      responsiveness: 'High',
    });
    expect(draft.toLowerCase()).toMatch(/\bi\b|i'?d|i've/);
    expect(draft).toContain('Warm regards');
  });

  it('is idempotent / stable when re-composed', () => {
    const a = buildContextualDraft('', ['Frame the conversation around X.'], { title: 'X' });
    const b = buildContextualDraft(a, ['Frame the conversation around X.'], { title: 'X' });
    expect(b).toBe(a);
  });
});
