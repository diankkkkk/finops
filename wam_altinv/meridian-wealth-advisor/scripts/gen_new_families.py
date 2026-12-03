#!/usr/bin/env python3
"""Generate INSERT INTO blocks for 11 new demo families and append them to
setup/setup.sql. Idempotent: rewrites everything between the BEGIN/END markers.

Run once: python scripts/gen_new_families.py
"""
from pathlib import Path

BEGIN = "-- === BEGIN generated: 11 new families (round 4) ==="
END = "-- === END generated: 11 new families (round 4) ==="

def q(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"

def arr(items):
    return "ARRAY(" + ", ".join(q(i) for i in items) + ")"

def farr(nums):
    return "ARRAY(" + ", ".join(f"{n:.1f}" for n in nums) + ")"

# (advisor, hid, name, location, tier, since, review, managed, heldaway,
#  wallet, attrition, score, trust_entities, officer)
FAMILIES = [
    ("ADV001","HH_HARRINGTON","The Sorensen Family","Denver, Colorado, USA","HNW",2016,"Aug 12, 2025",82_000_000,41_000_000,67,"Low",21,3,"Jennifer Taylor"),
    ("ADV001","HH_OKONKWO","The Okonkwo Family","Houston, Texas, USA","UHNW",2013,"Jul 28, 2025",340_000_000,210_000_000,62,"Moderate",47,4,"Jennifer Taylor"),
    ("ADV001","HH_VANCE","The Vance Family","Seattle, Washington, USA","HNW",2018,"Sep 09, 2025",58_000_000,29_000_000,67,"Low",24,2,"Jennifer Taylor"),
    ("ADV001","HH_ROSSI","The Rossi Family","Miami, Florida, USA","UHNW",2011,"Jun 18, 2025",720_000_000,480_000_000,60,"Moderate",52,6,"Jennifer Taylor"),
    ("ADV001","HH_BERGSTROM","The Bergstrom Family","Minneapolis, Minnesota, USA","HNW",2019,"Aug 25, 2025",44_000_000,22_000_000,67,"Low",19,2,"Jennifer Taylor"),
    ("ADV001","HH_PATEL","The Patel Family","San Jose, California, USA","UHNW",2020,"Jul 02, 2025",265_000_000,155_000_000,63,"Elevated",64,3,"Jennifer Taylor"),
    ("ADV002","HH_LINDQVIST","The Lindqvist Family","Portland, Oregon, USA","HNW",2017,"Aug 30, 2025",76_000_000,38_000_000,67,"Low",22,3,"Marcus Reed"),
    ("ADV002","HH_MERCADO","The Mercado Family","San Diego, California, USA","UHNW",2014,"Jul 21, 2025",410_000_000,250_000_000,62,"Moderate",49,4,"Marcus Reed"),
    ("ADV002","HH_ASHFORD","The Ashford Family","Atlanta, Georgia, USA","UHNW",2012,"Jun 27, 2025",590_000_000,360_000_000,62,"Low",26,5,"Marcus Reed"),
    ("ADV002","HH_TREMAINE","The Tremaine Family","Nashville, Tennessee, USA","HNW",2018,"Sep 03, 2025",63_000_000,31_000_000,67,"Moderate",51,2,"Marcus Reed"),
    ("ADV002","HH_KOWALSKI","The Kowalski Family","Chicago, Illinois, USA","UHNW",2015,"Jul 11, 2025",320_000_000,190_000_000,63,"Low",23,3,"Marcus Reed"),
]

# Real person names per expansion family: (grantor, spouse, child1, child2).
# Keyed by household id so names stay aligned to the family surname even where
# the surname differs from the household id (e.g. HH_HARRINGTON -> Sorensen).
EXPANSION_NAMES = {
    "HH_HARRINGTON": ("Erik Sorensen", "Ingrid Sorensen", "Lars Sorensen", "Astrid Sorensen"),
    "HH_OKONKWO":    ("Chinedu Okonkwo", "Amara Okonkwo", "Emeka Okonkwo", "Ada Okonkwo"),
    "HH_VANCE":      ("Gregory Vance", "Diane Vance", "Preston Vance", "Chloe Vance"),
    "HH_ROSSI":      ("Matteo Rossi", "Giulia Rossi", "Luca Rossi", "Sofia Rossi"),
    "HH_BERGSTROM":  ("Nils Bergstrom", "Karin Bergstrom", "Anders Bergstrom", "Elsa Bergstrom"),
    "HH_PATEL":      ("Raj Patel", "Priya Patel", "Arjun Patel", "Anaya Patel"),
    "HH_LINDQVIST":  ("Johan Lindqvist", "Sara Lindqvist", "Erik Lindqvist", "Maja Lindqvist"),
    "HH_MERCADO":    ("Carlos Mercado", "Elena Mercado", "Diego Mercado", "Lucia Mercado"),
    "HH_ASHFORD":    ("Charles Ashford", "Margaret Ashford", "Edward Ashford", "Victoria Ashford"),
    "HH_TREMAINE":   ("Beauregard Tremaine", "Colette Tremaine", "Julian Tremaine", "Genevieve Tremaine"),
    "HH_KOWALSKI":   ("Piotr Kowalski", "Agnieszka Kowalski", "Marek Kowalski", "Zofia Kowalski"),
}


def short(hid):  # HH_HARRINGTON -> HARRINGTON
    return hid.split("_", 1)[1]

def surname(name):  # "The Sorensen Family" -> "Sorensen"
    return name.replace("The ", "").replace(" Family", "")

def rows_block(table, cols, rows):
    if not rows:
        return ""
    body = ",\n".join("  (" + ", ".join(r) + ")" for r in rows)
    return "INSERT INTO {{SCHEMA_FQN}}." + f"{table} ({cols}) VALUES\n{body};\n\n"

def gen():
    out = [BEGIN, ""]
    households=[]; signals=[]; assets=[]; wallet=[]; attrition=[]; activity=[]
    nba=[]; scores=[]; liab=[]; trusts=[]; workflow=[]; bene=[]; complex_=[]
    recs=[]; docs=[]; liq=[]; assetctx=[]; linked=[]; casc=[]; steps=[]
    output=[]; opps=[]; pagents=[]

    for f in FAMILIES:
        (adv,hid,name,loc,tier,since,review,managed,heldaway,wshare,alevel,ascore,tents,officer)=f
        sn=short(hid); sur=surname(name)
        est=managed+heldaway
        tid=f"TR_{sn[:4]}1"; cid=f"CAS_{sn}"; did=f"DOC_{sn[:4]}_TRUST"; oid=f"OPP_{sn}"; recid=f"REC_{sn}"
        # Full document set: trust agreement (=did, referenced by beneficiaries),
        # will, prenup, and planning memo. Each PDF is named by its document_id.
        did_trust=did; did_will=f"DOC_{sn[:4]}_WILL"; did_pren=f"DOC_{sn[:4]}_PRENUP"; did_memo=f"DOC_{sn[:4]}_MEMO"
        gkey=f"{sn.lower()}_grantor"; skey=f"{sn.lower()}_spouse"; c1=f"{sn.lower()}_child1"; c2=f"{sn.lower()}_child2"
        gname, sname, c1n, c2n = EXPANSION_NAMES[hid]

        households.append([q(hid),q(adv),q(name),q(tier),q(loc),str(tents+2),q(officer),str(since),q(review),
                           str(est),str(managed),str(heldaway),str(wshare),q(alevel),str(tents),q("standard")])
        signals.append([q(hid),
            q(f"The {sur} family has a steady engagement history across multiple Meridian Partners services, with recent signals pointing to openness around trust, liquidity and next-generation planning."),
            q("Strong"),q("High" if tier!="HNW" else "Moderate"),q("High"),
            q("Liquidity Event Possible"),q("Next-gen Engagement"),q("Philanthropic Interest Rising")])
        # assets: 3 categories
        m1,m2,m3=int(managed*.5),int(managed*.3),managed-int(managed*.5)-int(managed*.3)
        h1,h2,h3=int(heldaway*.5),int(heldaway*.3),heldaway-int(heldaway*.5)-int(heldaway*.3)
        for cat,mv,hv in [("Public Equities",m1,h1),("Private Investments",m2,h2),("Fixed Income & Cash",m3,h3)]:
            assets.append([q(hid),q(cat),str(mv),str(hv)])
        # wallet_share: 2 areas
        wallet.append([q(hid),q("Held-away consolidation"),str(managed),str(int(heldaway*.6)),"0.62"])
        wallet.append([q(hid),q("Trust & estate services"),str(int(managed*.4)),str(int(heldaway*.3)),"0.55"])
        # attrition
        if alevel in ("Moderate","Elevated"):
            fac=["Engagement cadence softening","Held-away balances at competitor firms"]
        else:
            fac=["Consistent multi-year engagement","Stable review cadence"]
        tags=["CRM Activity","Portfolio"] if alevel!="Elevated" else ["CRM Activity","Market Data","External Signals"]
        attrition.append([q(hid),q(alevel),str(ascore),arr(fac),arr(tags)])
        # activity: 3
        activity.append([q(hid),q("May 02, 2026"),q(f"Quarterly portfolio review completed with the {sur} family."),q("Advisor"),q("meeting")])
        activity.append([q(hid),q("Apr 18, 2026"),q("Trust & estate planning follow-up scheduled."),q("Advisor"),q("note")])
        activity.append([q(hid),q("Apr 03, 2026"),q("Held-away asset statement received and reviewed."),q("System"),q("document")])
        # nba: 2
        nba.append([q(hid),q("Schedule wallet-share consolidation review"),q(f"Roughly {heldaway//1_000_000}M sits at competitor firms — propose a consolidation conversation."),q("High"),"true"])
        nba.append([q(hid),q("Refresh trust distribution strategy"),q("A trust in this household is due for a periodic review of its distribution provisions."),q("Medium"),"true"])
        # scores
        base=68 if alevel=="Low" else 55
        spark=[base-10,base-8,base-6,base-4,base-2,base-1,base]
        scores.append([q(hid),str(base+6),str(base),farr([float(x) for x in spark]),farr([float(x-4) for x in spark])])
        # liabilities: 1
        liab.append([q(hid),q("Securities-Based Line of Credit"),str(int(managed*.08)),"5.60",q("Meridian Partners")])
        # trusts: 1
        trusts.append([q(tid),q(hid),q(f"{sur} Family Trust"),q("Revocable Living Trust"),q("Meridian Partners"),
                       str(int(managed*.5)),q("Active"),q(review),str(int(managed*.5))])
        # estate_workflow: 3
        for i,(ms,st) in enumerate([("Trust review",'Complete'),("Beneficiary confirmation",'In Progress'),("Distribution planning",'Not Started')]):
            workflow.append([q(hid),q(ms),q(st),q(review),str(i)])
        # beneficiaries: grantor + spouse + 2 children
        bene.append([q(hid),q(gkey),q(gname),q("Grantor"),"NULL","NULL",q("grantor"),q("Grantor / Primary"),q("1958-05-12"),"67",q("Confirmed"),q("Trust grantor"),"NULL",q(tid),q(did),q("ARTICLE I"),q("Primary grantor.")])
        bene.append([q(hid),q(skey),q(sname),q("Surviving Spouse"),"NULL","NULL",q("spouse"),q("Spouse / Co-beneficiary"),q("1960-09-03"),"65",q("Confirmed"),q("Marital provision"),"NULL",q(tid),q(did),q("ARTICLE II"),q("Surviving-spouse interest.")])
        bene.append([q(hid),q(c1),q(c1n),q("Beneficiary (Child)"),q(gname),q(gkey),q("beneficiary"),q("Child / Remainder"),q("1988-02-18"),"37",q("Confirmed"),q("Equal remainder per stirpes"),"50",q(tid),q(did),q("ARTICLE III"),q("Adult child beneficiary.")])
        bene.append([q(hid),q(c2),q(c2n),q("Beneficiary (Child)"),q(gname),q(gkey),q("beneficiary"),q("Child / Remainder"),q("1991-06-25"),"34",q("Confirmed"),q("Equal remainder per stirpes"),"50",q(tid),q(did),q("ARTICLE III"),q("Adult child beneficiary.")])
        # complex_assets: 3
        complex_.append([q(hid),q("Private Equity"),str(int(managed*.3)),"30"])
        complex_.append([q(hid),q("Real Estate"),str(int(managed*.25)),"25"])
        complex_.append([q(hid),q("Concentrated Equity"),str(int(managed*.45)),"45"])
        # recommendations: 2
        recs.append([q(recid+"_1"),q(hid),q("Consolidate held-away assets"),q("Propose a plan to bring competitor-held balances onto the Meridian Partners platform."),q("Wallet Share"),q("High")])
        recs.append([q(recid+"_2"),q(hid),q("Schedule trust review"),q("Review distribution and trustee provisions ahead of the next review date."),q("Trust & Estate"),q("Medium")])
        # trust_documents: full aligned set (trust agreement, will, prenup, memo).
        # Each row carries a Volume-relative file_path to a PDF named by document_id.
        vp = lambda d: f"source_docs/trust_estate/{d}.pdf"
        docs.append([q(did_trust),q(hid),q(tid),q(f"{sur} Family Trust Agreement"),q("Trust Agreement"),q("Data Extracted"),q("Jan 15, 2020"),"42",q(vp(did_trust))])
        docs.append([q(did_will),q(hid),q(tid),q(f"Last Will & Testament — {gname}"),q("Will"),q("Data Extracted"),q("Jan 15, 2020"),"14",q(vp(did_will))])
        docs.append([q(did_pren),q(hid),q(tid),q(f"{sur} Prenuptial Agreement"),q("Prenuptial Agreement"),q("Data Extracted"),q("Jan 15, 2020"),"12",q(vp(did_pren))])
        docs.append([q(did_memo),q(hid),q(tid),q(f"{sur} Planning Memo"),q("Memo"),q("Data Extracted"),q("Jan 15, 2020"),"3",q(vp(did_memo))])
        # liquidity: 2
        liq.append([q(hid),str(int(managed*.12)),q("Sufficient for near-term needs"),q("Cash & equivalents"),str(int(managed*.08)),"0"])
        liq.append([q(hid),str(int(managed*.12)),q("Sufficient for near-term needs"),q("Money-market funds"),str(int(managed*.04)),"1"])
        # asset_context: 3
        for i,(al,pct) in enumerate([("Equities",45.0),("Fixed Income",30.0),("Alternatives",25.0)]):
            assetctx.append([q(hid),str(int(managed*.5)),q("May 01, 2026"),q(al),f"{pct}","%d"%i])
        # linked_insights: 2
        linked.append([q(hid),q("Held-away consolidation opportunity identified"),q("Relationship Opportunity Agent"),q("1d ago"),"true","0"])
        linked.append([q(hid),q("Trust review recommended this cycle"),q("Trust Compliance Monitor"),q("2d ago"),"true","1"])
        # cascade
        casc.append([q(cid),q(hid),q(f"Wallet-share and trust-review signals detected for the {sur} family."),q("2h ago"),q("recommendation")])
        agent_names=[("Relationship Opportunity Agent","Identified held-away consolidation whitespace.","Aggregated external-account signals and asset categories.","Market Data, Account Analysis"),
                     ("Attrition Risk Agent",f"Attrition outlook: {alevel}.","Reviewed engagement cadence, external transfers and portfolio performance.","CRM Activity, External Signals"),
                     ("Trust Clause Intelligence Agent","Extracted distribution and trustee-powers clauses.","Parsed the family trust agreement for distribution and spendthrift provisions.",f"{sur} Family Trust Agreement"),
                     ("Recommendation Agent","Assembled a governed next-best-action package.","Combined wallet-share, attrition and clause findings into a client draft.","Cross-source"),
                     ("Leadership Insights Agent","Rolled outcome into advisor productivity metrics.","Contributed to opportunity-created and trust-conversion KPIs.","Leadership Roll-up")]
        for i,(an,summ,det,ev) in enumerate(agent_names, start=1):
            steps.append([q(cid),str(i),q(an),q(summ),q(det),q("Completed"),q(ev)])
            pagents.append([q(hid),q(an),q("Completed"),q(ev),q("2h ago"),q("recommendation")])
        output.append([q(cid),
            q(f"The {sur} family has meaningful held-away balances and a trust due for review. Recommend a joint advisor/trust-officer conversation to consolidate assets and refresh the plan."),
            arr(["Highlight integrated trust and estate solutions for multi-generational planning.","Address held-away balances and tax-efficient consolidation.","Explore next-generation engagement and philanthropic structures."]),
            q(f"Priority 72/100 · Est. opportunity ${int(heldaway*.6)//1_000_000}M · Conversion 60% · Attrition {alevel}"),
            q("Confirm trustee interpretation of distribution provisions with counsel before proposing documentation."),
            q(f"Dear {sur} family,\\n\\nI hope you are well. I would welcome the chance to connect and share a few observations about how we might simplify and strengthen your family's long-term plan.\\n\\nWarm regards,\\n{'Alex Smith' if adv=='ADV001' else 'Sarah Johnson'}")])
        opps.append([q(oid),q(hid),q(f"Expand trust & estate and consolidate held-away assets for the {sur} family"),
                     str(int(heldaway*.6)),str(int(heldaway*.6*0.011)),"60","72",str(managed),str(heldaway),str(est),q("High"),"70"])

    out.append(rows_block("gold_app_households","household_id, advisor_id, name, tier, location, family_members, trust_officer, relationship_since, next_review, est_total_wealth, managed_assets, held_away_assets, wallet_share, attrition_level, trust_entities, access_tier",households))
    out.append(rows_block("gold_app_household_signals","household_id, responsiveness_narrative, engagement_score, financial_complexity, propensity_to_expand, liquidity_signal, nextgen_signal, philanthropic_signal",signals))
    out.append(rows_block("gold_app_household_assets","household_id, category, managed_value, held_away_value",assets))
    out.append(rows_block("gold_app_wallet_share","household_id, opportunity_area, current_value, opportunity_value, conversion_prob",wallet))
    out.append(rows_block("gold_app_attrition_risk","household_id, risk_level, score, risk_factors, evidence_tags",attrition))
    out.append(rows_block("gold_app_relationship_activity","household_id, activity_date, event, actor, icon_type",activity))
    out.append(rows_block("gold_app_next_best_actions","household_id, title, body, priority, agent_generated",nba))
    out.append(rows_block("gold_app_relationship_scores","household_id, trust_referral_likelihood, expansion_propensity, referral_spark, expansion_spark",scores))
    out.append(rows_block("gold_app_liabilities","household_id, liability_type, balance, rate, lender",liab))
    out.append(rows_block("gold_app_trusts","trust_id, household_id, trust_name, trust_type, trustee, funded_value, status, next_review, market_value",trusts))
    out.append(rows_block("gold_app_estate_workflow","household_id, milestone, status, due_date, sort_order",workflow))
    out.append(rows_block("gold_app_beneficiaries","household_id, person_key, person, role, parent_id, parent_key, relationship_type, relationship, date_of_birth, age, status, entitlement, entitlement_pct, linked_trust_id, source_document_id, source_article, notes",bene))
    out.append(rows_block("gold_app_complex_assets","household_id, asset_class, value, pct",complex_))
    out.append(rows_block("gold_app_recommendations","rec_id, household_id, title, body, rec_type, impact",recs))
    out.append(rows_block("gold_app_trust_documents","document_id, household_id, trust_id, doc_name, doc_type, status, uploaded_at, page_count, file_path",docs))
    out.append(rows_block("gold_app_household_liquidity","household_id, available, sufficiency_note, line_label, line_value, sort_order",liq))
    out.append(rows_block("gold_app_asset_context","household_id, net_value, as_of, alloc_label, alloc_pct, sort_order",assetctx))
    out.append(rows_block("gold_app_linked_insights","household_id, insight, source, updated, has_evidence, sort_order",linked))
    out.append(rows_block("gold_app_agent_cascades","cascade_id, household_id, trigger_text, triggered_at, output_type",casc))
    out.append(rows_block("gold_app_cascade_steps","cascade_id, step_order, agent_name, summary, detail, status, evidence_ref",steps))
    out.append(rows_block("gold_app_cascade_output","cascade_id, plain_summary, talking_points, risk_metrics, trust_officer_note, draft_text",output))
    out.append(rows_block("gold_app_opportunities","opportunity_id, household_id, title, est_value, annual_revenue, conversion_prob, priority_score, managed_value, held_away_value, total_potential, responsiveness, engagement_score",opps))
    # proactive_agents is a materialized CREATE...AS SELECT (built before these
    # INSERTs run), so append its rows directly for the new families.
    out.append(rows_block("gold_app_proactive_agents","household_id, name, status, scope, last_run, output_type",pagents))
    out.append(END + "\n")
    return "\n".join(out)

def main():
    p=Path("setup/setup.sql")
    txt=p.read_text()
    block=gen()
    if BEGIN in txt:
        pre=txt.split(BEGIN)[0].rstrip()+"\n"
        post=txt.split(END,1)[1] if END in txt else ""
        txt=pre+"\n"+block+post.lstrip()
    else:
        txt=txt.rstrip()+"\n\n"+block
    p.write_text(txt)
    print(f"appended {len(FAMILIES)} families; setup.sql now {len(txt.splitlines())} lines")

if __name__=="__main__":
    main()
