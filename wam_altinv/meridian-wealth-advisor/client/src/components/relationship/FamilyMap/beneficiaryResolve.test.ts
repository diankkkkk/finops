import { describe, it, expect } from 'vitest';
import {
  resolveBeneficiaries, parseAlerts, matchTrigger, resolveDownstreamImpact,
  type Beneficiary,
} from './beneficiaryResolve';

const p = (person_key: string, over: Partial<Beneficiary> = {}): Beneficiary => ({
  household_id: 'HH_MILLER', person_key, person: person_key, role: 'Beneficiary',
  parent_key: null, relationship_type: 'beneficiary', relationship: 'Child',
  date_of_birth: '1990-01-01', age: 35, status: 'Confirmed', entitlement: 'HEMS',
  entitlement_pct: null, linked_trust_id: 'TR_M2', source_document_id: 'DOC_M_IRREV',
  source_article: 'ART III', notes: '', ...over,
});

describe('resolveBeneficiaries', () => {
  it('applies an add edit as a new person', () => {
    const out = resolveBeneficiaries([p('emily')], [
      { person_key: 'nathan', edit_type: 'add', patch: p('nathan', { parent_key: 'emily' }), edited_at: '2026-07-21T10:00:00Z' },
    ]);
    expect(out.map((b) => b.person_key).sort()).toEqual(['emily', 'nathan']);
  });

  it('applies an edit patch and confirm status; latest edited_at wins', () => {
    const out = resolveBeneficiaries([p('emily', { entitlement: 'HEMS' })], [
      { person_key: 'emily', edit_type: 'edit', patch: { entitlement: 'none', status: 'Pass-through' }, edited_at: '2026-07-21T10:00:00Z' },
      { person_key: 'emily', edit_type: 'confirm', patch: { status: 'Confirmed' }, edited_at: '2026-07-21T11:00:00Z' },
    ]);
    const emily = out.find((b) => b.person_key === 'emily')!;
    expect(emily.entitlement).toBe('none');
    expect(emily.status).toBe('Confirmed');
  });

  it('tombstones a removed person', () => {
    const out = resolveBeneficiaries([p('emily')], [
      { person_key: 'emily', edit_type: 'remove', patch: {}, edited_at: '2026-07-21T10:00:00Z' },
    ]);
    expect(out.find((b) => b.person_key === 'emily')).toBeUndefined();
  });
});

describe('parseAlerts + matchTrigger', () => {
  const rows = [{
    alert_id: 'BA_M_PASS', household_id: 'HH_MILLER', trigger: 'edit:emily_entitlement_removed',
    severity: 'High', title: 't', body: 'b', affected_persons: '["emily_carter","olivia_carter"]',
    source_document_id: 'DOC_M_IRREV', source_article: 'ART III', proposed_person_json: null,
  }];
  it('parses JSON columns', () => {
    const [a] = parseAlerts(rows);
    expect(a.affected_persons).toEqual(['emily_carter', 'olivia_carter']);
    expect(a.proposed_person).toBeNull();
  });
  it('matches by trigger key', () => {
    const alerts = parseAlerts(rows);
    expect(matchTrigger(alerts, 'edit:emily_entitlement_removed')?.alert_id).toBe('BA_M_PASS');
    expect(matchTrigger(alerts, 'nope')).toBeUndefined();
  });
  it('coerces an unrecognized severity to Moderate', () => {
    const [a] = parseAlerts([{ ...rows[0], severity: 'Critical' }]);
    expect(a.severity).toBe('Moderate');
  });
});

describe('resolveDownstreamImpact', () => {
  it('returns the descendants of the given person', () => {
    const people = [
      p('emily', { parent_key: null }),
      p('olivia', { parent_key: 'emily' }),
      p('william', { parent_key: 'emily' }),
      p('nick', { parent_key: 'olivia' }),
    ];
    expect(resolveDownstreamImpact(people, 'emily').sort()).toEqual(['nick', 'olivia', 'william']);
  });
});
