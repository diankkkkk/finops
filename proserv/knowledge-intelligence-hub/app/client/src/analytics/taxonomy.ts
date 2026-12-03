/**
 * Consulting Practice Taxonomy — the single five-facet classification system
 * used by Discover: practice (with dot-notation sub-practices), industry,
 * region, line_of_service, engagement_type.
 *
 * The synthetic assets don't carry canonical codes, so `classify()` derives all
 * five facets deterministically from the asset's own fields + title keywords
 * (stable per asset id). Retrieval decomposes a natural-language query into the
 * same facets via a synonym→enum lookup and ranks by number of matching facets.
 *
 * Storage note: every facet is a flat dot-notation string enum.
 */
import type { DiscoverCard } from '@/shared/types';

export const TAXONOMY_VERSION = '1.0';

// ── Practice taxonomy — 9 groups, each with dot-notation sub-practices ────
export type SubPractice = { code: string; label: string; kw?: RegExp };
export type Practice = { key: string; label: string; subs: SubPractice[] };

export const PRACTICES: Practice[] = [
  {
    key: 'strategy',
    label: 'Strategy',
    subs: [
      { code: 'strategy.corporate_portfolio', label: 'Corporate & portfolio', kw: /portfolio|capital allocation/i },
      { code: 'strategy.growth', label: 'Growth strategy', kw: /growth/i },
      { code: 'strategy.market_entry', label: 'Market entry / expansion', kw: /market entry|expansion|entry/i },
      { code: 'strategy.business_unit', label: 'Business-unit strategy', kw: /business unit|bu strategy/i },
      { code: 'strategy.long_range_planning', label: 'Long-range planning', kw: /long.?range|3.?5.?10|strategic plan/i },
      { code: 'strategy.scenario_planning', label: 'Scenario planning', kw: /scenario|war.?gam/i },
      { code: 'strategy.purpose_vision_mission', label: 'Purpose / vision / mission', kw: /purpose|vision|mission/i },
      { code: 'strategy.board_advisory', label: 'Board advisory', kw: /board/i },
    ],
  },
  {
    key: 'ma_corporate_finance',
    label: 'M&A / Corporate Finance',
    subs: [
      { code: 'ma.due_diligence_buyside', label: 'Buy-side due diligence', kw: /buy.?side|due diligence|commercial dd|cdd/i },
      { code: 'ma.divestiture_sellside', label: 'Sell-side / divestiture', kw: /sell.?side|divest/i },
      { code: 'ma.post_merger_integration', label: 'Post-merger integration', kw: /post.?merger|integration|pmi/i },
      { code: 'ma.carve_out', label: 'Carve-out', kw: /carve.?out/i },
      { code: 'ma.synergy_capture', label: 'Synergy capture', kw: /synerg/i },
      { code: 'ma.joint_venture', label: 'Joint venture', kw: /joint venture|jv/i },
      { code: 'ma.valuation', label: 'Valuation', kw: /valuation|valu/i },
      { code: 'ma.capital_structure_restructuring', label: 'Capital structure / restructuring', kw: /restructur|capital structure/i },
      { code: 'ma.ipo_readiness', label: 'IPO readiness', kw: /ipo/i },
    ],
  },
  {
    key: 'operations',
    label: 'Operations',
    subs: [
      { code: 'ops.supply_chain', label: 'Supply chain', kw: /supply chain|logistics network/i },
      { code: 'ops.manufacturing_excellence', label: 'Manufacturing excellence', kw: /manufactur|lean|six sigma/i },
      { code: 'ops.procurement_sourcing', label: 'Procurement & sourcing', kw: /procure|sourcing/i },
      { code: 'ops.cost_reduction_zbb', label: 'Cost reduction / ZBB', kw: /cost reduction|cost cutting|zero.?based|zbb/i },
      { code: 'ops.network_optimization', label: 'Network optimization', kw: /network optim|footprint/i },
      { code: 'ops.quality_management', label: 'Quality management', kw: /quality/i },
      { code: 'ops.sustainable_operations', label: 'Sustainable operations', kw: /carbon|sustainab.*ops/i },
      { code: 'ops.service_operations', label: 'Service operations', kw: /service operations|contact center|back.?office/i },
    ],
  },
  {
    key: 'technology_digital',
    label: 'Technology / Digital',
    subs: [
      { code: 'tech.digital_transformation_strategy', label: 'Digital transformation', kw: /digital transformation|digital strategy/i },
      { code: 'tech.enterprise_architecture', label: 'Enterprise architecture', kw: /architecture/i },
      { code: 'tech.cloud_migration', label: 'Cloud migration', kw: /cloud|migration|cutover/i },
      { code: 'tech.legacy_modernization', label: 'Legacy modernization', kw: /legacy|moderniz/i },
      { code: 'tech.cybersecurity', label: 'Cybersecurity', kw: /cyber|security/i },
      { code: 'tech.data_analytics_platform', label: 'Data & analytics platform', kw: /data|analytics|lakehouse|governance/i },
      { code: 'tech.ai_ml', label: 'AI / ML', kw: /\bai\b|ml|genai|machine learning|artificial intelligence/i },
      { code: 'tech.erp_implementation', label: 'ERP implementation', kw: /erp|sap|oracle|workday/i },
      { code: 'tech.it_cost_optimization', label: 'IT cost optimization', kw: /it cost/i },
      { code: 'tech.software_engineering', label: 'Software engineering', kw: /software|custom dev|engineering/i },
    ],
  },
  {
    key: 'organization_people',
    label: 'Organization / People',
    subs: [
      { code: 'org.design', label: 'Organization design', kw: /org design|organization design|operating model|span of control/i },
      { code: 'org.talent_workforce_planning', label: 'Talent & workforce planning', kw: /talent|workforce/i },
      { code: 'org.change_management', label: 'Change management', kw: /change management|change/i },
      { code: 'org.culture_transformation', label: 'Culture transformation', kw: /culture/i },
      { code: 'org.leadership_development', label: 'Leadership development', kw: /leadership/i },
      { code: 'org.compensation_incentive', label: 'Compensation & incentives', kw: /compensation|incentive/i },
      { code: 'org.hr_technology', label: 'HR technology', kw: /hr tech|hris/i },
      { code: 'org.dei', label: 'Diversity, equity & inclusion', kw: /dei|diversity|inclusion/i },
      { code: 'org.reskilling_automation', label: 'Reskilling for automation', kw: /reskill|upskill/i },
    ],
  },
  {
    key: 'marketing_sales_commercial',
    label: 'Marketing, Sales & Commercial',
    subs: [
      { code: 'comm.go_to_market', label: 'Go-to-market', kw: /go.?to.?market|gtm/i },
      { code: 'comm.pricing', label: 'Pricing', kw: /pricing|price/i },
      { code: 'comm.customer_segmentation_journey', label: 'Segmentation & journey', kw: /segmentation|journey/i },
      { code: 'comm.sales_effectiveness', label: 'Sales effectiveness', kw: /sales force|sales effectiveness/i },
      { code: 'comm.brand', label: 'Brand strategy', kw: /brand/i },
      { code: 'comm.customer_experience', label: 'Customer experience', kw: /customer experience|\bcx\b/i },
      { code: 'comm.loyalty', label: 'Loyalty', kw: /loyalty/i },
      { code: 'comm.channel_strategy', label: 'Channel strategy', kw: /channel|distributor|e.?commerce/i },
      { code: 'comm.marketing_roi', label: 'Marketing ROI', kw: /marketing roi|spend optim/i },
    ],
  },
  {
    key: 'risk_compliance',
    label: 'Risk & Compliance',
    subs: [
      { code: 'risk.regulatory_compliance', label: 'Regulatory compliance', kw: /regulat|compliance|basel|gdpr|hipaa/i },
      { code: 'risk.enterprise_risk_management', label: 'Enterprise risk management', kw: /enterprise risk|erm/i },
      { code: 'risk.financial_crime_aml', label: 'Financial crime / AML', kw: /aml|financial crime|anti.?money/i },
      { code: 'risk.internal_audit', label: 'Internal audit', kw: /internal audit/i },
      { code: 'risk.crisis_business_continuity', label: 'Crisis & continuity', kw: /crisis|business continuity|bcp/i },
      { code: 'risk.third_party_vendor_risk', label: 'Third-party / vendor risk', kw: /third.?party|vendor risk/i },
      { code: 'risk.model_risk', label: 'Model risk', kw: /model risk/i },
      { code: 'risk.cyber_privacy', label: 'Cyber, privacy & tech risk', kw: /cyber|privacy/i },
    ],
  },
  {
    key: 'sustainability_esg',
    label: 'Sustainability / ESG',
    subs: [
      { code: 'esg.climate_net_zero', label: 'Climate & net-zero', kw: /climate|net.?zero|carbon/i },
      { code: 'esg.reporting_disclosure', label: 'Reporting & disclosure', kw: /esg report|disclosure/i },
      { code: 'esg.circular_economy_supply_chain', label: 'Circular economy', kw: /circular|sustainable supply/i },
      { code: 'esg.renewable_transition', label: 'Renewable transition', kw: /renewable|energy transition/i },
      { code: 'esg.impact_measurement', label: 'Impact measurement', kw: /impact measurement/i },
    ],
  },
  {
    key: 'public_sector',
    label: 'Public Sector',
    subs: [
      { code: 'public.policy_design_evaluation', label: 'Policy design & evaluation', kw: /policy/i },
      { code: 'public.service_delivery', label: 'Service delivery', kw: /public service|service delivery/i },
      { code: 'public.gov_digital_services', label: 'Government digital services', kw: /gov digital|govtech/i },
      { code: 'public.defense_national_security', label: 'Defense & national security', kw: /defense|national security/i },
      { code: 'public.economic_development', label: 'Economic development', kw: /economic development/i },
    ],
  },
];

export const PRACTICE_BY_KEY: Record<string, Practice> = Object.fromEntries(PRACTICES.map((p) => [p.key, p]));

// ── Industry verticals ────────────────────────────────────────────────────
export type Enum = { code: string; label: string };
export const INDUSTRIES: Enum[] = [
  { code: 'industry.financial_services', label: 'Financial Services' },
  { code: 'industry.healthcare_life_sciences', label: 'Healthcare & Life Sciences' },
  { code: 'industry.tech_media_telecom', label: 'Technology, Media & Telecom' },
  { code: 'industry.consumer_retail', label: 'Consumer & Retail' },
  { code: 'industry.industrials_manufacturing', label: 'Industrials & Manufacturing' },
  { code: 'industry.energy_resources_utilities', label: 'Energy, Resources & Utilities' },
  { code: 'industry.public_sector_government', label: 'Public Sector & Government' },
  { code: 'industry.automotive_mobility', label: 'Automotive & Mobility' },
  { code: 'industry.travel_transport_logistics', label: 'Travel, Transport & Logistics' },
  { code: 'industry.real_estate_infrastructure', label: 'Real Estate & Infrastructure' },
];

// Industry sub-verticals (for the hierarchical Industry dropdown).
export const SUBVERTICALS: Record<string, string[]> = {
  'industry.financial_services': ['Banking', 'Insurance', 'Capital markets', 'Payments'],
  'industry.healthcare_life_sciences': ['Providers', 'Payers', 'Pharma', 'MedTech'],
  'industry.tech_media_telecom': ['Software', 'Media', 'Telecom', 'Hardware'],
  'industry.consumer_retail': ['Retail', 'CPG', 'Luxury', 'E-commerce'],
  'industry.industrials_manufacturing': ['Aerospace', 'Chemicals', 'Machinery', 'Building products'],
  'industry.energy_resources_utilities': ['Oil & gas', 'Power & utilities', 'Mining', 'Renewables'],
  'industry.public_sector_government': ['Federal', 'State & local', 'Defense', 'Health agencies'],
  'industry.automotive_mobility': ['OEM', 'Suppliers', 'Mobility services', 'EV'],
  'industry.travel_transport_logistics': ['Airlines', 'Logistics', 'Hospitality', 'Rail'],
  'industry.real_estate_infrastructure': ['Commercial RE', 'Infrastructure', 'REITs', 'Construction'],
};

// ── Region (kept shallow — coarse browse axis) ────────────────────────────
export const REGIONS: Enum[] = [
  { code: 'region.americas', label: 'Americas' },
  { code: 'region.emea', label: 'EMEA' },
  { code: 'region.apac', label: 'APAC' },
  { code: 'region.global', label: 'Global' },
];

// ── Line of service ───────────────────────────────────────────────────────
export const LINES_OF_SERVICE: Enum[] = [
  { code: 'los.advisory', label: 'Advisory' },
  { code: 'los.assurance', label: 'Assurance' },
  { code: 'los.tax_legal', label: 'Tax & Legal' },
];

// ── Engagement types ──────────────────────────────────────────────────────
export const ENGAGEMENT_TYPES: Enum[] = [
  { code: 'engagement.diagnostic', label: 'Diagnostic' },
  { code: 'engagement.strategy_design', label: 'Strategy design' },
  { code: 'engagement.implementation', label: 'Implementation' },
  { code: 'engagement.managed_services', label: 'Managed services' },
  { code: 'engagement.rapid_response', label: 'Rapid response' },
  { code: 'engagement.capability_building', label: 'Capability building' },
  { code: 'engagement.retainer_advisory', label: 'Advisory retainer' },
];

// ── Deterministic hash (stable per asset) ────────────────────────────────────
function hashInt(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) >>> 0;
  return h;
}
function pick<T>(seed: string, arr: T[]): T {
  return arr[hashInt(seed) % arr.length];
}

// ── Classification ───────────────────────────────────────────────────────────
export type Facets = {
  practiceKey: string;
  practiceLabel: string;
  subCode: string;
  subLabel: string;
  industryCode: string;
  industryLabel: string;
  subIndustryLabel: string;
  regionCode: string;
  regionLabel: string;
  losCode: string;
  losLabel: string;
  engagementCode: string;
  engagementLabel: string;
};

function practiceKeyFor(text: string, dataPractice: string | null): string {
  // Keyword-first so the corpus spreads across all 9 groups, then fall back to
  // the asset's own practice value.
  if (/\bai\b|genai|machine learning|cloud|digital|erp|data platform|software|cyber/i.test(text)) {
    if (/cyber|privacy/i.test(text)) return 'risk_compliance';
    return 'technology_digital';
  }
  if (/m&a|merger|due diligence|carve.?out|divest|synerg|valuation|ipo|restructur/i.test(text)) return 'ma_corporate_finance';
  if (/org design|operating model|talent|change management|culture|leadership|reskill|workforce/i.test(text)) return 'organization_people';
  if (/pricing|go.?to.?market|gtm|brand|customer experience|\bcx\b|segmentation|sales|loyalty|channel/i.test(text)) return 'marketing_sales_commercial';
  if (/risk|regulat|compliance|aml|audit|basel|gdpr/i.test(text)) return 'risk_compliance';
  if (/esg|net.?zero|climate|carbon|renewable|sustainab/i.test(text)) return 'sustainability_esg';
  if (/public|government|policy|defense/i.test(text)) return 'public_sector';
  if (/supply chain|procure|manufactur|cost reduction|zbb|network optim|service operations|lean/i.test(text)) return 'operations';
  if (/growth|market entry|portfolio|scenario|long.?range|board/i.test(text)) return 'strategy';
  const d = (dataPractice ?? '').toLowerCase();
  if (/deal|m&a|finance|transaction/.test(d)) return 'ma_corporate_finance';
  if (/operation/.test(d)) return 'operations';
  if (/tech|digital/.test(d)) return 'technology_digital';
  if (/risk|regulat/.test(d)) return 'risk_compliance';
  return 'strategy';
}

function industryCodeFor(text: string, dataIndustry: string | null): string {
  const s = `${dataIndustry ?? ''} ${text}`.toLowerCase();
  if (/financ|bank|insur|capital market|payment/.test(s)) return 'industry.financial_services';
  if (/health|life scien|pharma|medtech|provider|payer/.test(s)) return 'industry.healthcare_life_sciences';
  if (/tech|media|telecom|software/.test(s)) return 'industry.tech_media_telecom';
  if (/consumer|retail|cpg|luxury/.test(s)) return 'industry.consumer_retail';
  if (/industrial|manufactur|aerospace|chemical/.test(s)) return 'industry.industrials_manufacturing';
  if (/energy|resource|utilit|oil|gas|mining|power|renewable/.test(s)) return 'industry.energy_resources_utilities';
  if (/public|government|federal|defense/.test(s)) return 'industry.public_sector_government';
  if (/auto|mobility|vehicle|\bev\b/.test(s)) return 'industry.automotive_mobility';
  if (/travel|transport|logistic|airline|hospitality/.test(s)) return 'industry.travel_transport_logistics';
  if (/real estate|infrastructure|property|construction|reit/.test(s)) return 'industry.real_estate_infrastructure';
  return 'industry.financial_services';
}

function regionCodeFor(geo: string | null): string {
  const s = (geo ?? '').toLowerCase();
  if (/emea|europe|middle east|africa|uk|dach|nordic/.test(s)) return 'region.emea';
  if (/apac|asia|anz|australia|japan|china|india/.test(s)) return 'region.apac';
  if (/america|na\b|north america|latam|us\b|canada/.test(s)) return 'region.americas';
  if (/global|worldwide/.test(s)) return 'region.global';
  return 'region.global';
}

function losCodeFor(text: string): string {
  if (/audit|assurance|attest/i.test(text)) return 'los.assurance';
  if (/\btax\b|legal/i.test(text)) return 'los.tax_legal';
  return 'los.advisory';
}

function engagementCodeFor(text: string, id: string): string {
  if (/assessment|diagnostic|current.?state|gap analysis|benchmark/i.test(text)) return 'engagement.diagnostic';
  if (/roadmap|strategy|options|business case|target (state|architecture)|thesis|readout/i.test(text)) return 'engagement.strategy_design';
  if (/runbook|cutover|implementation|rollout|pmo|migration|deploy/i.test(text)) return 'engagement.implementation';
  if (/managed service|bpo|run the/i.test(text)) return 'engagement.managed_services';
  if (/crisis|turnaround|urgent|rapid|response/i.test(text)) return 'engagement.rapid_response';
  if (/playbook|training|enablement|capability|template|framework/i.test(text)) return 'engagement.capability_building';
  if (/retainer|advisory|counsel/i.test(text)) return 'engagement.retainer_advisory';
  // Deterministic fallback spread across the realistic shapes.
  return pick(id + 'eng', [
    'engagement.diagnostic',
    'engagement.strategy_design',
    'engagement.implementation',
    'engagement.capability_building',
  ]);
}

/** Map the user profile's practice value → a canonical practice group label. */
export function practiceLabelForData(dataPractice: string | null): string {
  return PRACTICE_BY_KEY[practiceKeyFor(dataPractice ?? '', dataPractice)].label;
}
/** Map the user profile's geography value → a coarse region label. */
export function regionLabelForData(geo: string | null): string {
  const code = regionCodeFor(geo);
  return REGIONS.find((r) => r.code === code)?.label ?? 'Global';
}
/** Map an engagement/profile industry value → a canonical industry label. */
export function industryLabelForData(dataIndustry: string | null): string {
  const code = industryCodeFor(dataIndustry ?? '', dataIndustry);
  return INDUSTRIES.find((i) => i.code === code)?.label ?? INDUSTRIES[0].label;
}

const CACHE = new Map<string, Facets>();

/** Classify an asset against the five-facet taxonomy (cached, deterministic). */
export function classify(card: DiscoverCard): Facets {
  const hit = CACHE.get(card.id);
  if (hit) return hit;
  const text = `${card.title ?? ''} ${card.topicArea ?? ''} ${card.topicSub ?? ''} ${card.contentType ?? ''} ${card.format ?? ''} ${card.assetCategory ?? ''}`;
  const practiceKey = practiceKeyFor(text, card.practice);
  const practice = PRACTICE_BY_KEY[practiceKey];
  // sub-practice: keyword match within the group, else stable hash pick.
  const kwSub = practice.subs.find((s) => s.kw && s.kw.test(text));
  const sub = kwSub ?? pick(card.id + 'sub', practice.subs);
  const industryCode = industryCodeFor(text, card.industry);
  const subVerticals = SUBVERTICALS[industryCode] ?? ['General'];
  const subIndustry = pick(card.id + 'subind', subVerticals);
  const regionCode = regionCodeFor(card.geography);
  const losCode = losCodeFor(text);
  const engagementCode = engagementCodeFor(text, card.id);
  const f: Facets = {
    practiceKey,
    practiceLabel: practice.label,
    subCode: sub.code,
    subLabel: sub.label,
    industryCode,
    industryLabel: INDUSTRIES.find((i) => i.code === industryCode)?.label ?? industryCode,
    subIndustryLabel: subIndustry,
    regionCode,
    regionLabel: REGIONS.find((r) => r.code === regionCode)?.label ?? regionCode,
    losCode,
    losLabel: LINES_OF_SERVICE.find((l) => l.code === losCode)?.label ?? losCode,
    engagementCode,
    engagementLabel: ENGAGEMENT_TYPES.find((e) => e.code === engagementCode)?.label ?? engagementCode,
  };
  CACHE.set(card.id, f);
  return f;
}

// ── Synonym → facet lookup for query decomposition ──────────────────────
type SynRule = { re: RegExp; facet: 'practice' | 'industry' | 'region' | 'engagement'; value: string; label: string };
const SYNONYMS: SynRule[] = [
  { re: /\b(cloud|cloud migration|lift and shift)\b/i, facet: 'practice', value: 'technology_digital', label: 'Technology / Digital' },
  { re: /\b(genai|gen ai|\bai\b|machine learning|\bml\b|llm)\b/i, facet: 'practice', value: 'technology_digital', label: 'Technology / Digital' },
  { re: /\b(digital overhaul|digital transformation|digitization)\b/i, facet: 'practice', value: 'technology_digital', label: 'Technology / Digital' },
  { re: /\b(cost cutting|cost reduction|zbb|zero.?based)\b/i, facet: 'practice', value: 'operations', label: 'Operations' },
  { re: /\b(supply chain|procurement|sourcing)\b/i, facet: 'practice', value: 'operations', label: 'Operations' },
  { re: /\b(pricing|go.?to.?market|gtm|brand|sales)\b/i, facet: 'practice', value: 'marketing_sales_commercial', label: 'Marketing, Sales & Commercial' },
  { re: /\b(m&a|merger|acquisition|due diligence|carve.?out|divest)\b/i, facet: 'practice', value: 'ma_corporate_finance', label: 'M&A / Corporate Finance' },
  { re: /\b(cyber|cybersecurity|privacy)\b/i, facet: 'practice', value: 'risk_compliance', label: 'Risk & Compliance' },
  { re: /\b(risk|compliance|regulatory|aml)\b/i, facet: 'practice', value: 'risk_compliance', label: 'Risk & Compliance' },
  { re: /\b(esg|net.?zero|climate|sustainability|carbon)\b/i, facet: 'practice', value: 'sustainability_esg', label: 'Sustainability / ESG' },
  { re: /\b(org design|operating model|talent|change management|culture)\b/i, facet: 'practice', value: 'organization_people', label: 'Organization / People' },
  { re: /\b(growth|market entry|portfolio strategy)\b/i, facet: 'practice', value: 'strategy', label: 'Strategy' },
  { re: /\b(public sector|government|policy)\b/i, facet: 'practice', value: 'public_sector', label: 'Public Sector' },
  // industry
  { re: /\b(bank|banks|banking|insurance|financial services|fintech|payments)\b/i, facet: 'industry', value: 'industry.financial_services', label: 'Financial Services' },
  { re: /\b(health|healthcare|pharma|life sciences|hospital|medtech)\b/i, facet: 'industry', value: 'industry.healthcare_life_sciences', label: 'Healthcare & Life Sciences' },
  { re: /\b(tech|media|telecom|software)\b/i, facet: 'industry', value: 'industry.tech_media_telecom', label: 'Technology, Media & Telecom' },
  { re: /\b(retail|consumer|cpg|grocery)\b/i, facet: 'industry', value: 'industry.consumer_retail', label: 'Consumer & Retail' },
  { re: /\b(manufactur|industrial|aerospace|chemical)\b/i, facet: 'industry', value: 'industry.industrials_manufacturing', label: 'Industrials & Manufacturing' },
  { re: /\b(energy|utilit|oil|gas|mining)\b/i, facet: 'industry', value: 'industry.energy_resources_utilities', label: 'Energy, Resources & Utilities' },
  { re: /\b(auto|automotive|mobility|\bev\b)\b/i, facet: 'industry', value: 'industry.automotive_mobility', label: 'Automotive & Mobility' },
  { re: /\b(travel|airline|logistics|transport|hospitality)\b/i, facet: 'industry', value: 'industry.travel_transport_logistics', label: 'Travel, Transport & Logistics' },
  { re: /\b(real estate|infrastructure|property|construction)\b/i, facet: 'industry', value: 'industry.real_estate_infrastructure', label: 'Real Estate & Infrastructure' },
  // region
  { re: /\b(europe|emea|uk|dach|nordic|middle east|africa)\b/i, facet: 'region', value: 'region.emea', label: 'EMEA' },
  { re: /\b(apac|asia|australia|anz|japan|china|india)\b/i, facet: 'region', value: 'region.apac', label: 'APAC' },
  { re: /\b(americas|north america|\bus\b|usa|canada|latam)\b/i, facet: 'region', value: 'region.americas', label: 'Americas' },
  // engagement
  { re: /\b(assessment|diagnostic|current.?state)\b/i, facet: 'engagement', value: 'engagement.diagnostic', label: 'Diagnostic' },
  { re: /\b(roadmap|strategy design|business case)\b/i, facet: 'engagement', value: 'engagement.strategy_design', label: 'Strategy design' },
  { re: /\b(implementation|rollout|migration|cutover|pmo)\b/i, facet: 'engagement', value: 'engagement.implementation', label: 'Implementation' },
  { re: /\b(playbook|training|enablement|template)\b/i, facet: 'engagement', value: 'engagement.capability_building', label: 'Capability building' },
];

export type QueryDecomposition = {
  practice: string[];
  industry: string[];
  region: string[];
  engagement: string[];
  /** Human-readable "interpreted as" chips. */
  interpreted: { facet: string; label: string }[];
};

/** Decompose a natural-language query into facet values via synonyms. */
export function decomposeQuery(q: string, only?: SynRule['facet'][]): QueryDecomposition {
  const out: QueryDecomposition = { practice: [], industry: [], region: [], engagement: [], interpreted: [] };
  if (!q.trim()) return out;
  for (const rule of SYNONYMS) {
    if (only && !only.includes(rule.facet)) continue;
    if (rule.re.test(q)) {
      const bucket = out[rule.facet];
      if (!bucket.includes(rule.value)) {
        bucket.push(rule.value);
        out.interpreted.push({ facet: rule.facet, label: rule.label });
      }
    }
  }
  return out;
}

/** The query text left over once every synonym that became a facet filter is
 *  removed — the words keyword search must still match ("northstar pricing" →
 *  "northstar"). */
export function residualQuery(q: string, only?: SynRule['facet'][]): string {
  let rest = q;
  for (const rule of SYNONYMS) {
    if (only && !only.includes(rule.facet)) continue;
    rest = rest.replace(new RegExp(rule.re.source, 'gi'), ' ');
  }
  return rest;
}

/** Facets a Discover keyword search turns into filters. Only WHERE/WHO words
 *  ("banks", "Europe") become filters; topic words ("pricing", "cloud") stay
 *  keywords the documents must contain. */
export const SEARCH_FACETS: SynRule['facet'][] = ['industry', 'region'];
