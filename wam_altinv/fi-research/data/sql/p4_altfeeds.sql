-- ============================================================================
-- P4 · Raw alternative-data FEEDS for the Alternative Signal Engine.
--
-- These are the UPSTREAM raw sources behind the 6 Boeing alt-data categories in
-- gold_altdata_categories (p3_altdata.sql). Where p3 produced the engineered
-- signal, P4 lands the *raw feeds* a vendor would deliver — much of it
-- UNSTRUCTURED / semi-structured: social posts, news, customs bills-of-lading
-- (VARIANT), airline route plans (VARIANT), FAA airworthiness directives,
-- satellite/ship tracking. The point of the demo: Databricks ingests and governs
-- ALL of it, schema or not, and the app renders each in its native shape.
--
-- PROVENANCE: synthetic but representative, tied to the BA credit-event arc
-- (737 MAX 9 door-plug 2024-01, CreditWatch 2025-09, fresh deterioration 2026,
-- demo as_of {{demo_as_of}}). In production these arrive via Lakeflow Connect /
-- Delta Sharing from alt-data vendors. No apostrophes/semicolons in string
-- literals (run_sql.py splits on ; and respects single-quote literals).
-- ============================================================================

-- ──────────────────────────────────────────────────────────────────────────
-- AIR TRAVEL & AIRCRAFT DEMAND
-- ──────────────────────────────────────────────────────────────────────────

-- 1) altfeed_travel_card_spend (timeseries) ---------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_travel_card_spend
COMMENT 'Raw alt-data feed (card-network panel): daily consumer card-spend on air travel, indexed to 100. Proxy for airline health and forward aircraft demand. Softens persistently into 2026.'
AS
WITH days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key
),
s AS (
  SELECT date_key, (pmod(abs(hash(date_key)), 100) / 100.0 - 0.5) AS noise,
         datediff(date_key, DATE'2023-01-01') AS d FROM days
)
SELECT
  date_key,
  'Global' AS region,
  'card-network panel' AS source,
  ROUND(100 + 6*sin(d/57.0) + 4*sin(d/180.0)
        - 9 / (1 + exp(-datediff(date_key, DATE'2026-05-01') / 14.0)) + 1.2*noise, 1) AS card_spend_index,
  ROUND(2.5 + 3*sin(d/90.0)
        - 6 / (1 + exp(-datediff(date_key, DATE'2026-05-01') / 14.0)) + 0.5*noise, 2) AS yoy_growth_pct
FROM s;

ALTER TABLE {{ns}}.altfeed_travel_card_spend ALTER COLUMN card_spend_index COMMENT 'Card-spend on air travel, indexed to 100 = pre-period baseline.';

-- 2) altfeed_booking_curve (timeseries) -------------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_booking_curve
COMMENT 'Raw alt-data feed (OTA + GDS panel): daily forward-bookings index and load factor for transatlantic routes. Forward bookings weaken ahead of capacity decisions that drive aircraft orders.'
AS
WITH days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key
),
s AS (
  SELECT date_key, (pmod(abs(hash(date_key)), 100) / 100.0 - 0.5) AS noise,
         datediff(date_key, DATE'2023-01-01') AS d FROM days
)
SELECT
  date_key,
  'Transatlantic' AS route_group,
  'OTA + GDS panel' AS source,
  ROUND(102 + 5*sin(d/63.0)
        - 8 / (1 + exp(-datediff(date_key, DATE'2026-04-20') / 16.0)) + 1.1*noise, 1) AS fwd_bookings_index,
  ROUND(82 + 3*sin(d/70.0)
        - 4 / (1 + exp(-datediff(date_key, DATE'2026-04-20') / 16.0)) + 0.4*noise, 1) AS load_factor_pct
FROM s;

ALTER TABLE {{ns}}.altfeed_booking_curve ALTER COLUMN fwd_bookings_index COMMENT 'Forward net-bookings index (6 months out), 100 = baseline.';

-- 3) altfeed_web_fares (table) ----------------------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_web_fares
COMMENT 'Raw alt-data feed (web-scraped fares): weekly lowest-fare scrape by route and carrier, with the aircraft type assigned to the route. Aggressive discounting and Airbus-heavy assignments are watch signals for Boeing.'
AS SELECT * FROM VALUES
  (DATE'2026-05-25','JFK','LHR','United Airlines','787-9 Dreamliner',     742.0, -3.1, 1840,'metasearch'),
  (DATE'2026-05-25','JFK','LHR','British Airways','777-300ER',            798.0, -1.2, 1620,'metasearch'),
  (DATE'2026-05-25','LAX','NRT','American Airlines','787-8 Dreamliner',  1190.0, -2.4, 1410,'metasearch'),
  (DATE'2026-05-25','DXB','JFK','Emirates','A380-800',                   1320.0,  0.8,  990,'metasearch'),
  (DATE'2026-05-25','SFO','EWR','United Airlines','737 MAX 8',            389.0, -5.6, 2210,'metasearch'),
  (DATE'2026-05-25','DUB','STN','Ryanair','737 MAX 8-200',                 41.0, -8.9, 4300,'metasearch'),
  (DATE'2026-05-25','BCN','ORY','Vueling','A320neo',                       58.0, -4.1, 3100,'metasearch'),
  (DATE'2026-05-25','SIN','LHR','Singapore Airlines','A350-900',         1090.0, -1.0, 1180,'metasearch'),
  (DATE'2026-05-25','ATL','LAX','Delta Air Lines','A321neo',              318.0, -6.2, 2640,'metasearch'),
  (DATE'2026-05-25','ORD','DFW','American Airlines','737 MAX 8',          228.0, -7.4, 2480,'metasearch'),
  (DATE'2026-05-25','AMS','JFK','KLM','787-10 Dreamliner',                812.0, -2.0, 1330,'metasearch'),
  (DATE'2026-05-25','IST','LHR','Turkish Airlines','A321neo',             264.0, -3.8, 1720,'metasearch'),
  (DATE'2026-05-25','DOH','LHR','Qatar Airways','A350-1000',             1010.0, -0.5, 1090,'metasearch'),
  (DATE'2026-05-25','SEA','SFO','Alaska Airlines','737 MAX 9',            178.0, -9.1, 2900,'metasearch')
AS t(scrape_date, origin, destination, carrier, aircraft_type, avg_fare_usd, fare_change_wow_pct, seats_scanned, source_site);

-- ──────────────────────────────────────────────────────────────────────────
-- PRODUCTION, FACTORY ACTIVITY & SUPPLY CHAIN
-- ──────────────────────────────────────────────────────────────────────────

-- 4) altfeed_bills_of_lading (json / VARIANT) -------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_bills_of_lading
COMMENT 'Raw alt-data feed (customs + bills-of-lading): inbound shipments of major Boeing components. Semi-structured — the carrier/manifest detail lands in a VARIANT payload. Slippage in fuselage and engine inflows leads delivery and margin pressure.'
AS
SELECT bol_id, ingest_ts, shipper, consignee, origin_node, dest_node, hs_code, parse_json(payload_json) AS payload
FROM VALUES
  ('BOL-2026-0518-7741', TIMESTAMP'2026-05-18 09:14:00','Spirit AeroSystems','Boeing Renton','Wichita KS','Renton WA','8803.30',
   '{"mode":"rail","components":[{"part":"737 MAX 8 fuselage","qty":3}],"railcars":6,"gross_weight_kg":124000,"incoterms":"FCA","eta":"2026-05-22","flags":["below_plan","delivery_slippage_watch"],"vs_plan_pct":-28}'),
  ('BOL-2026-0512-6620', TIMESTAMP'2026-05-12 22:40:00','GKN Aerospace','Boeing Everett','Bristol GB','Seattle WA','8803.30',
   '{"mode":"ocean","vessel":"MV Atlantic Cartier","components":[{"part":"787 wing spar","qty":2}],"containers":4,"teu":8,"incoterms":"CIF","eta":"2026-06-01","flags":["on_plan"],"vs_plan_pct":2}'),
  ('BOL-2026-0506-5912', TIMESTAMP'2026-05-06 06:05:00','CFM International','Boeing Renton','Villaroche FR','Renton WA','8411.12',
   '{"mode":"air","awb":"057-44821933","components":[{"part":"LEAP-1B engine","qty":4}],"gross_weight_kg":11600,"incoterms":"DAP","eta":"2026-05-09","flags":["expedite","backfill_shortage"],"vs_plan_pct":-15}'),
  ('BOL-2026-0429-5103', TIMESTAMP'2026-04-29 13:33:00','Mitsubishi Heavy Industries','Boeing Everett','Nagoya JP','Seattle WA','8803.30',
   '{"mode":"ocean","vessel":"MOL Courage","components":[{"part":"787 composite wing box","qty":1}],"containers":2,"teu":4,"incoterms":"CIF","eta":"2026-05-21","flags":["on_plan"],"vs_plan_pct":0}'),
  ('BOL-2026-0421-4488', TIMESTAMP'2026-04-21 18:51:00','Howmet Aerospace','Boeing Renton','Cleveland OH','Renton WA','8803.30',
   '{"mode":"truck","components":[{"part":"fastener and structural kits","qty":120}],"pallets":18,"incoterms":"FOB","eta":"2026-04-24","flags":["on_plan"],"vs_plan_pct":4}'),
  ('BOL-2026-0414-3970', TIMESTAMP'2026-04-14 02:12:00','Spirit AeroSystems','Boeing Renton','Wichita KS','Renton WA','8803.30',
   '{"mode":"rail","components":[{"part":"737 MAX 8 fuselage","qty":2}],"railcars":4,"gross_weight_kg":82000,"incoterms":"FCA","eta":"2026-04-19","flags":["below_plan","rework_hold"],"vs_plan_pct":-33}'),
  ('BOL-2026-0407-3318', TIMESTAMP'2026-04-07 11:27:00','Safran Landing Systems','Boeing Everett','Gloucester GB','Seattle WA','8803.30',
   '{"mode":"ocean","vessel":"MV Tampa","components":[{"part":"787 landing gear","qty":3}],"containers":3,"teu":6,"incoterms":"CIF","eta":"2026-04-28","flags":["on_plan"],"vs_plan_pct":1}'),
  ('BOL-2025-0902-9981', TIMESTAMP'2025-09-02 08:40:00','Spirit AeroSystems','Boeing Renton','Wichita KS','Renton WA','8803.30',
   '{"mode":"rail","components":[{"part":"737 MAX 8 fuselage","qty":1}],"railcars":2,"gross_weight_kg":41000,"incoterms":"FCA","eta":"2025-09-06","flags":["below_plan","quality_escape_review"],"vs_plan_pct":-41}'),
  ('BOL-2024-0125-2204', TIMESTAMP'2024-01-25 15:02:00','Spirit AeroSystems','Boeing Renton','Wichita KS','Renton WA','8803.30',
   '{"mode":"rail","components":[{"part":"737 MAX 9 fuselage","qty":2}],"railcars":4,"gross_weight_kg":83000,"incoterms":"FCA","eta":"2024-01-30","flags":["below_plan","door_plug_inspection_hold"],"vs_plan_pct":-52}'),
  ('BOL-2026-0524-8090', TIMESTAMP'2026-05-24 19:18:00','Triumph Group','Boeing Everett','Berwyn PA','Seattle WA','8803.30',
   '{"mode":"truck","components":[{"part":"787 structural assemblies","qty":8}],"pallets":10,"incoterms":"FOB","eta":"2026-05-27","flags":["on_plan"],"vs_plan_pct":3}')
AS t(bol_id, ingest_ts, shipper, consignee, origin_node, dest_node, hs_code, payload_json);

ALTER TABLE {{ns}}.altfeed_bills_of_lading ALTER COLUMN payload COMMENT 'Semi-structured shipment manifest (VARIANT): mode, components, weights, ETA, and supply-chain flags.';

-- 5) altfeed_job_postings (json / VARIANT) ----------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_job_postings
COMMENT 'Raw alt-data feed (job-board scrape): engineering and mechanic postings, recruiter activity, and layoff / strike chatter at Boeing and key suppliers. Ramp-up or stress in specific programs shows up here first. Detail in a VARIANT payload.'
AS
SELECT posting_id, captured_date, company, location, role_family, parse_json(payload_json) AS posting
FROM VALUES
  ('JP-7741', DATE'2026-05-20','Boeing','Renton WA','Manufacturing',
   '{"title":"A and P Mechanic - 737 Final Assembly","program":"737 MAX","level":"Mid","openings":45,"skills":["sheet metal","FAA A and P","blueprint reading"],"posted_days_ago":4,"status":"new","signal":"ramp"}'),
  ('JP-7702', DATE'2026-05-19','Boeing','North Charleston SC','Engineering',
   '{"title":"Structures Liaison Engineer - 787","program":"787","level":"Senior","openings":12,"skills":["composites","stress analysis","CATIA"],"posted_days_ago":6,"status":"new","signal":"rework"}'),
  ('JP-7655', DATE'2026-05-17','Spirit AeroSystems','Wichita KS','Manufacturing',
   '{"title":"WARN notice - production workforce adjustment","program":"737","level":"NA","openings":0,"affected":380,"posted_days_ago":8,"status":"layoff_notice","signal":"stress"}'),
  ('JP-7610', DATE'2026-05-15','Boeing','St. Louis MO','Engineering',
   '{"title":"Systems Engineer - T-7A and F-15EX","program":"Defense","level":"Senior","openings":22,"skills":["systems integration","MBSE","secret clearance"],"posted_days_ago":10,"status":"new","signal":"ramp"}'),
  ('JP-7588', DATE'2026-05-13','Boeing','Renton WA','Quality',
   '{"title":"Quality Inspector - Production System overhaul","program":"737 MAX","level":"Mid","openings":60,"skills":["AS9100","FOD","root cause"],"posted_days_ago":12,"status":"new","signal":"quality_buildout"}'),
  ('JP-7501', DATE'2026-05-09','GE Aerospace','Cincinnati OH','Manufacturing',
   '{"title":"LEAP Assembly Technician","program":"propulsion","level":"Entry","openings":30,"skills":["turbine assembly","torque spec"],"posted_days_ago":16,"status":"new","signal":"ramp"}'),
  ('JP-7444', DATE'2026-05-05','Boeing','Everett WA','Manufacturing',
   '{"title":"Recruiter outreach surge - 787 flightline","program":"787","level":"NA","openings":0,"recruiter_messages_30d":210,"posted_days_ago":20,"status":"recruiter_activity","signal":"ramp"}'),
  ('JP-7388', DATE'2026-04-28','Spirit AeroSystems','Wichita KS','Labor',
   '{"title":"Union bargaining update - strike authorization vote scheduled","program":"737","level":"NA","openings":0,"posted_days_ago":27,"status":"strike_chatter","signal":"stress"}'),
  ('JP-6991', DATE'2025-09-04','Boeing','Renton WA','Quality',
   '{"title":"Quality Escape Investigator - fuselage join","program":"737 MAX","level":"Senior","openings":18,"skills":["NCR","8D","fuselage"],"posted_days_ago":3,"status":"new","signal":"quality_buildout"}'),
  ('JP-5512', DATE'2024-01-18','Boeing','Renton WA','Quality',
   '{"title":"Surge - door plug inspection and rework teams","program":"737 MAX 9","level":"Mixed","openings":120,"skills":["A and P","inspection","rework"],"posted_days_ago":2,"status":"new","signal":"rework"}')
AS t(posting_id, captured_date, company, location, role_family, payload_json);

ALTER TABLE {{ns}}.altfeed_job_postings ALTER COLUMN posting COMMENT 'Semi-structured posting record (VARIANT): title, program, openings, skills, and a derived ramp/stress signal.';

-- 6) altfeed_facility_activity (timeseries) ---------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_facility_activity
COMMENT 'Raw alt-data feed (industrial activity panel): daily railcar arrivals, power draw, and night-light intensity at the Renton 737 final-assembly site. Drops during the 2024 door-plug pause and again into 2026.'
AS
WITH days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key
),
s AS (
  SELECT date_key, (pmod(abs(hash(date_key)), 100) / 100.0 - 0.5) AS noise,
         datediff(date_key, DATE'2023-01-01') AS d FROM days
)
SELECT
  date_key,
  'Renton 737 Final Assembly' AS facility,
  CAST(ROUND(GREATEST(0,
      38 + 10*sin(d/45.0)
      - 14 * exp(-pow(datediff(date_key, DATE'2024-02-10') / 30.0, 2))
      - 16 / (1 + exp(-datediff(date_key, DATE'2026-04-15') / 12.0)) + 3*noise)) AS INT) AS railcar_count,
  ROUND(14 + 2*sin(d/40.0)
      - 3 / (1 + exp(-datediff(date_key, DATE'2026-04-15') / 12.0)) + 0.4*noise, 1) AS power_usage_gwh,
  ROUND(GREATEST(0, LEAST(100,
      72 + 12*sin(d/50.0)
      - 18 / (1 + exp(-datediff(date_key, DATE'2026-04-15') / 12.0)) + 3*noise)), 1) AS night_light_index
FROM s;

ALTER TABLE {{ns}}.altfeed_facility_activity ALTER COLUMN railcar_count COMMENT 'Daily inbound railcar arrivals at the Renton site (component supply proxy).';

-- ──────────────────────────────────────────────────────────────────────────
-- SAFETY, INCIDENTS & REGULATORY
-- ──────────────────────────────────────────────────────────────────────────

-- 7) altfeed_social_safety (social) -----------------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_social_safety
COMMENT 'Raw alt-data feed (social / professional networks): posts from pilots, mechanics, cabin crew, and passengers describing repeated issues. An early qualitative signal ahead of formal reports. sentiment in [-1,1], negative = worse.'
AS SELECT * FROM VALUES
  ('SP-90412', TIMESTAMP'2026-05-22 16:08:00','PPRuNe','Capt. R. Halvorsen','@widebodyR','Pilot',
   'Third cabin-altitude advisory this month on the same frame. Maintenance keeps deferring it. Not loving the trend.', 412, 188, -0.62,'cabin pressurization'),
  ('SP-90388', TIMESTAMP'2026-05-21 11:42:00','Reddit r/aviationmaintenance','wrenchturner_ATP','u/wrenchturner','Mechanic',
   'We are short on torque-qualified inspectors on the MAX line again. Pace pressure is back. Be careful out there.', 988, 305, -0.58,'quality'),
  ('SP-90301', TIMESTAMP'2026-05-19 21:15:00','X','SeatGuru Dan','@seatdan','Passenger',
   'Pushed back 90 min because they swapped our MAX 9 for another aircraft. Crew was vague about why.', 233, 77, -0.41,'reliability'),
  ('SP-90255', TIMESTAMP'2026-05-17 08:33:00','LinkedIn','Aerospace QA Lead','in/qa-lead','Mechanic',
   'Seeing more nonconformance reports route back to the fuselage join. Hope the production overhaul sticks this time.', 521, 142, -0.49,'quality'),
  ('SP-90130', TIMESTAMP'2026-05-12 19:50:00','X','FlightRadarFan','@frfan','Passenger',
   'Why does my airline keep delaying the new 737 deliveries they bragged about last year?', 144, 39, -0.33,'orders'),
  ('SP-89980', TIMESTAMP'2026-05-08 14:21:00','PPRuNe','FO M. Trent','@fo_trent','Pilot',
   'New build quality on our latest delivery actually looked solid. Credit where due. Cautiously optimistic.', 309, 64, 0.28,'quality'),
  ('SP-72244', TIMESTAMP'2025-09-03 10:02:00','Reddit r/flying','line_check_airman','u/lca','Pilot',
   'Hearing about another quality escape on the join. This is the kind of thing that gets the FAA back in the building.', 1420, 588, -0.66,'regulatory'),
  ('SP-51002', TIMESTAMP'2024-01-06 23:47:00','X','AvHerald Watch','@avwatch','Passenger',
   'Door plug blew out at altitude on a MAX 9. Absolutely terrifying. How does this happen on a new jet.', 28400, 12100, -0.91,'safety incident'),
  ('SP-51080', TIMESTAMP'2024-01-08 09:18:00','LinkedIn','Veteran A and P','in/vet-ap','Mechanic',
   'The bolts question is the whole ballgame. If torque records are missing this becomes a process failure not a one-off.', 6650, 2210, -0.74,'quality'),
  ('SP-51210', TIMESTAMP'2024-01-12 17:05:00','PPRuNe','Capt. L. Osei','@captosei','Pilot',
   'Grounding is the right call. Better a hard pause than another event. Passengers come first.', 2110, 540, -0.22,'regulatory'),
  ('SP-90440', TIMESTAMP'2026-05-23 13:11:00','X','PlaneSpotterSEA','@spotsea','Passenger',
   'Counted a dozen built but undelivered MAX parked at Renton again today. Storage is filling up.', 770, 260, -0.45,'production'),
  ('SP-90470', TIMESTAMP'2026-05-24 20:39:00','Reddit r/aviationmaintenance','nightshift_yyc','u/nightshift','Mechanic',
   'Overtime mandatory again to hit the monthly. When we rush is exactly when escapes happen.', 1190, 410, -0.55,'quality')
AS t(post_id, posted_at, platform, author, author_handle, role, text, likes, reposts, sentiment, topic);

ALTER TABLE {{ns}}.altfeed_social_safety ALTER COLUMN sentiment COMMENT 'NLP sentiment in [-1,1] (negative = worse) scored on the post text.';

-- 8) altfeed_airworthiness_directives (documents) ---------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_airworthiness_directives
COMMENT 'Raw alt-data feed (regulatory scrape): FAA / EASA airworthiness directives and certification notices for Boeing models. New or expanding ADs and certification delays drive rework cost and delivery-schedule risk.'
AS SELECT * FROM VALUES
  ('2024-02-51','FAA',DATE'2024-01-06','737-9 MAX','Emergency','Emergency AD: inspect mid-exit door plugs and associated hardware for proper installation and torque before further flight. Grounds the affected fleet.','faa.gov/ad/2024-02-51'),
  ('2024-09-13','FAA',DATE'2024-04-30','737-9 MAX','High','Require repetitive inspections of door-plug retention fittings and reporting of findings to the Administrator.','faa.gov/ad/2024-09-13'),
  ('2024-15-08','EASA',DATE'2024-07-22','787','High','Inspect specific fuselage frame fasteners for under-torque condition identified during quality review.','easa.europa.eu/ad/2024-15-08'),
  ('2025-18-04','FAA',DATE'2025-09-10','737 MAX','High','Expanded inspection scope for fuselage join after a quality escape was reported on recent build aircraft.','faa.gov/ad/2025-18-04'),
  ('CERT-787-10','FAA',DATE'2025-11-15','787-10','Routine','Certification delay notice: additional analysis required for a composite repair scheme before service bulletin closure.','faa.gov/cert/787-10'),
  ('2026-05-02','FAA',DATE'2026-05-05','737 MAX','High','Interim AD: inspect cabin-altitude pressurization controllers following multiple in-service advisories.','faa.gov/ad/2026-05-02'),
  ('2026-05-19','EASA',DATE'2026-05-19','787','Routine','Service bulletin escalation to AD for landing-gear actuator inspection interval reduction.','easa.europa.eu/ad/2026-05-19'),
  ('CERT-737-10','FAA',DATE'2026-04-10','737 MAX 10','High','Certification milestone slip: engine anti-ice and stall-management documentation under further review, entry into service deferred.','faa.gov/cert/737-10')
AS t(ad_number, agency, issued_date, model, severity, summary, url);

-- ──────────────────────────────────────────────────────────────────────────
-- ORDER BOOK, PRICING & CUSTOMER BEHAVIOR
-- ──────────────────────────────────────────────────────────────────────────

-- 9) altfeed_route_plans (json / VARIANT) -----------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_route_plans
COMMENT 'Raw alt-data feed (web-scraped airline PR, schedules and fleet plans): fleet-strategy signals mined at scale. Carriers standardizing on Airbus narrowbodies or deferring Boeing orders are negative read-throughs. Detail in a VARIANT plan payload.'
AS
SELECT plan_id, captured_date, carrier, region, parse_json(payload_json) AS plan
FROM VALUES
  ('RP-3301', DATE'2026-05-20','Mega LCC Europe','EMEA',
   '{"narrowbody":"A320neo family","order_intent":"firm 60 A321neo","deferrals":["737 MAX 10 x18"],"note":"standardizing single-aisle on Airbus for commonality","read_through":"negative"}'),
  ('RP-3288', DATE'2026-05-18','Gulf Major','MEA',
   '{"widebody":"787-9 and 777X","order_intent":"firm 20 787-9","deferrals":[],"note":"reaffirms widebody commitment to Boeing","read_through":"positive"}'),
  ('RP-3270', DATE'2026-05-15','US Network Carrier','AMER',
   '{"narrowbody":"mixed 737 MAX and A321neo","order_intent":"convert 12 MAX 8 to MAX 10 pending cert","deferrals":["MAX 10 x12 to 2028"],"note":"cert delay forcing fleet-plan reshuffle","read_through":"negative"}'),
  ('RP-3255', DATE'2026-05-12','Asia Pacific Full-Service','APAC',
   '{"widebody":"A350-1000","order_intent":"evaluating 35 widebody RFP","deferrals":[],"note":"Boeing 777X timeline a concern in RFP scoring","read_through":"negative"}'),
  ('RP-3240', DATE'2026-05-08','Latin LCC','AMER',
   '{"narrowbody":"737 MAX 8","order_intent":"firm 25 MAX 8","deferrals":[],"note":"doubling down on MAX for low CASM","read_through":"positive"}'),
  ('RP-3201', DATE'2026-04-30','European Flag Carrier','EMEA',
   '{"narrowbody":"A320neo","widebody":"A350","order_intent":"no Boeing single-aisle in current plan","deferrals":[],"note":"all-Airbus fleet roadmap through 2030","read_through":"negative"}'),
  ('RP-3155', DATE'2026-04-22','African Regional','MEA',
   '{"narrowbody":"737 MAX 8","order_intent":"lease 6 MAX 8","deferrals":[],"note":"prefers Boeing support footprint in region","read_through":"positive"}'),
  ('RP-2980', DATE'2025-09-05','US Low-Cost','AMER',
   '{"narrowbody":"all-737","order_intent":"reaffirm but seeking delivery guarantees","deferrals":["push 8 frames to 2026"],"note":"frustrated with delivery slippage","read_through":"mixed"}'),
  ('RP-3315', DATE'2026-05-23','Indian Ultra-LCC','APAC',
   '{"narrowbody":"A320neo family","order_intent":"firm 90 A320neo","deferrals":["737 MAX evaluation shelved"],"note":"scale order to Airbus on delivery certainty","read_through":"negative"}'),
  ('RP-3322', DATE'2026-05-24','Turkish Network Carrier','EMEA',
   '{"narrowbody":"split 737 MAX and A321neo","widebody":"split 787 and A350","order_intent":"large dual-source order under negotiation","deferrals":[],"note":"keeping both OEMs competitive","read_through":"mixed"}')
AS t(plan_id, captured_date, carrier, region, payload_json);

ALTER TABLE {{ns}}.altfeed_route_plans ALTER COLUMN plan COMMENT 'Semi-structured fleet-plan record (VARIANT): narrowbody/widebody choices, order intent, deferrals, and a derived read-through.';

-- 10) altfeed_lessor_commentary (documents) ---------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_lessor_commentary
COMMENT 'Raw alt-data feed (lessor / ECA commentary mined at scale): aircraft-leasing firms and export-credit agencies discussing Boeing residual values, lease rates, and delivery confidence on earnings calls and in filings.'
AS SELECT * FROM VALUES
  ('LC-7720',DATE'2026-05-14','AerCap','Earnings call','MAX lease rates firm, residuals stable, but delivery timing remains the swing factor','Lease rates on in-service 737 MAX are holding and demand outstrips supply, though Boeing delivery cadence is the key variable for our placement plans.', 0.18),
  ('LC-7705',DATE'2026-05-09','Avolon','Conference','Cautious on incremental Boeing skyline exposure until cadence proves out','We like the MAX economics but are managing concentration given repeated delivery slippage on the Boeing skyline.', -0.22),
  ('LC-7690',DATE'2026-05-02','SMBC Aviation Capital','SEC filing','787 residual values resilient on strong widebody demand','Widebody lease demand is robust and 787 residuals are tracking above our depreciation curve.', 0.34),
  ('LC-7644',DATE'2026-04-18','Air Lease Corporation','Earnings call','Placing every available delivery slot, Boeing or Airbus, demand is not the problem','Demand for narrowbody lift is exceptional. Our constraint is OEM output, and Boeing remains behind plan.', -0.10),
  ('LC-7588',DATE'2026-04-04','US Ex-Im Bank','Press release','Supports financing for export deliveries of US-built widebody aircraft','Authorized a guarantee facility backing export deliveries of US-manufactured widebody aircraft to a flag carrier.', 0.40),
  ('LC-7001',DATE'2025-09-08','AerCap','Conference','Flagging delivery risk into year-end on the narrowbody book','We have tempered our second-half delivery assumptions on the Boeing narrowbody book given the latest quality review.', -0.38),
  ('LC-6510',DATE'2024-02-01','Avolon','Earnings call','Grounding adds near-term uncertainty but long-term MAX value intact','The MAX 9 pause creates near-term noise. We remain constructive on long-term MAX values once production stabilizes.', -0.15),
  ('LC-7740',DATE'2026-05-21','BOC Aviation','Conference','Selectively adding Airbus to balance delivery certainty','We are weighting recent commitments toward Airbus to improve delivery certainty across the order book.', -0.28)
AS t(doc_id, published_date, source, doc_type, title, excerpt, sentiment);

-- ──────────────────────────────────────────────────────────────────────────
-- SENTIMENT, MEDIA & POLITICAL
-- ──────────────────────────────────────────────────────────────────────────

-- 11) altfeed_news_sentiment (news) -----------------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_news_sentiment
COMMENT 'Raw alt-data feed (global news + social NLP): article-level Boeing coverage with sentiment, topic, and reach. A sustained negative regime after a safety event can weigh on multiples even if near-term fundamentals hold.'
AS SELECT * FROM VALUES
  ('NW-88210', TIMESTAMP'2026-05-22 07:30:00','Reuters','Boeing faces fresh FAA scrutiny over cabin-pressurization advisories','Regulators opened an interim review after multiple in-service advisories on recent 737 MAX aircraft.', -0.58,'Safety', 4200000,'reuters.com/boeing-pressurization'),
  ('NW-88150', TIMESTAMP'2026-05-20 12:10:00','Bloomberg','Boeing deliveries trail plan as supplier shipments slip','Component inflows to Renton ran well below schedule last month, pressuring the 737 delivery ramp.', -0.49,'Production', 3100000,'bloomberg.com/boeing-deliveries'),
  ('NW-88090', TIMESTAMP'2026-05-18 09:05:00','Wall Street Journal','Airbus extends single-aisle order lead over Boeing','A major low-cost carrier placed a large A321neo order, widening the narrowbody backlog gap.', -0.44,'Orders', 2600000,'wsj.com/airbus-lead'),
  ('NW-88020', TIMESTAMP'2026-05-15 18:40:00','Financial Times','Boeing defense unit wins additional T-7 and F-15 work','New US defense awards add backlog to the St. Louis programs, a bright spot against commercial pressure.', 0.46,'Defense', 1800000,'ft.com/boeing-defense'),
  ('NW-87980', TIMESTAMP'2026-05-13 15:22:00','Seattle Times','Built-but-undelivered jets pile up at Renton again','Spotters and analysts count rising inventories of completed 737 aircraft awaiting delivery.', -0.41,'Production', 900000,'seattletimes.com/renton-jets'),
  ('NW-87900', TIMESTAMP'2026-05-10 10:00:00','Reuters','A carrier reaffirms Boeing widebody commitment with 787 order','A Gulf carrier placed a firm 787-9 order, signaling continued widebody confidence.', 0.52,'Orders', 2000000,'reuters.com/787-order'),
  ('NW-87820', TIMESTAMP'2026-05-07 20:15:00','CNBC','Analysts trim Boeing free-cash-flow estimates on delivery slip','Several analysts lowered near-term cash forecasts citing the slower-than-planned narrowbody ramp.', -0.36,'Financial', 1500000,'cnbc.com/boeing-fcf'),
  ('NW-72010', TIMESTAMP'2025-09-04 08:50:00','Bloomberg','Quality escape on 737 fuselage join prompts expanded inspections','Boeing reported a new quality issue on recent build aircraft, prompting wider inspection requirements.', -0.61,'Safety', 3400000,'bloomberg.com/quality-escape'),
  ('NW-51000', TIMESTAMP'2024-01-06 14:20:00','Reuters','FAA grounds 737 MAX 9 after mid-air door-plug blowout','The FAA ordered the temporary grounding of MAX 9 jets after a door plug detached in flight.', -0.88,'Safety', 9800000,'reuters.com/max9-grounding'),
  ('NW-51120', TIMESTAMP'2024-01-09 11:35:00','Wall Street Journal','Door-plug crisis revives questions on Boeing quality culture','The incident reignited scrutiny of Boeing manufacturing quality and oversight.', -0.72,'Safety', 5600000,'wsj.com/boeing-quality'),
  ('NW-51400', TIMESTAMP'2024-01-25 16:48:00','Financial Times','Boeing caps 737 production rate as FAA tightens oversight','Regulators froze MAX production-rate increases pending quality improvements.', -0.55,'Production', 4100000,'ft.com/boeing-rate-cap'),
  ('NW-88260', TIMESTAMP'2026-05-23 19:02:00','Politico','Senate panel calls Boeing executives to testify on quality progress','A Senate committee scheduled a hearing on Boeing manufacturing-quality commitments.', -0.47,'Political', 1300000,'politico.com/boeing-hearing')
AS t(article_id, published_at, source, headline, snippet, sentiment, topic, reach, url);

ALTER TABLE {{ns}}.altfeed_news_sentiment ALTER COLUMN sentiment COMMENT 'Article-level NLP sentiment in [-1,1] (negative = worse).';

-- 12) altfeed_congressional_mentions (documents) ----------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_congressional_mentions
COMMENT 'Raw alt-data feed (legislative + regulatory scrape): volume and tone of Boeing mentions in US congressional hearings, EU Parliament debates, and government RFP commentary. Rising hostile attention precedes oversight and program risk.'
AS SELECT * FROM VALUES
  ('CM-4410','US Senate',DATE'2026-05-23','Commerce, Science and Transportation','Hearing scheduled: Boeing manufacturing-quality progress','Hostile','Members pressed for binding milestones on the production-system overhaul and independent verification of quality metrics.'),
  ('CM-4388','US House',DATE'2026-05-12','Transportation and Infrastructure','Members question FAA oversight cadence on recent MAX advisories','Critical','Representatives asked whether interim advisories warranted a formal directive sooner.'),
  ('CM-4350','EU Parliament',DATE'2026-04-29','Transport and Tourism','Debate on third-country aircraft certification reliance','Critical','MEPs debated EASA independence on Boeing certification matters.'),
  ('CM-4120','US Senate',DATE'2025-09-11','Commerce, Science and Transportation','Follow-up on quality escape disclosures','Hostile','Senators demanded a timeline for closing the latest fuselage-join findings.'),
  ('CM-3010','US House',DATE'2024-01-17','Transportation and Infrastructure','Emergency hearing on 737 MAX 9 door-plug incident','Hostile','The committee opened an investigation into Boeing production quality and FAA delegation.'),
  ('CM-3055','US Senate',DATE'2024-02-06','Appropriations','Defense procurement commentary references Boeing program execution','Neutral','Discussion of T-7 and tanker program execution within the broader appropriations markup.'),
  ('CM-4441','US Government',DATE'2026-05-20','GAO','Report flags schedule risk in a Boeing defense program','Critical','A government report cited cost and schedule risk on a major Boeing development program.'),
  ('CM-4460','EU Parliament',DATE'2026-05-24','Industry, Research and Energy','RFP commentary favors delivery-certainty criteria','Neutral','Procurement commentary emphasized delivery certainty in aircraft-related tenders.')
AS t(mention_id, body, hearing_date, committee, title, tone, excerpt);

-- ──────────────────────────────────────────────────────────────────────────
-- MACRO, FX & COMMODITY PROXIES
-- ──────────────────────────────────────────────────────────────────────────

-- 13) altfeed_jet_fuel_futures (timeseries) ---------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_jet_fuel_futures
COMMENT 'Raw alt-data feed (commodity + FX panel): daily jet-fuel and Brent prices, USD index, and net speculative positioning. Airline profitability and the ability to take deliveries move with these inputs.'
AS
WITH days AS (
  SELECT explode(sequence(DATE'{{start_date}}', DATE'{{demo_as_of}}', INTERVAL 1 DAY)) AS date_key
),
s AS (
  SELECT date_key, (pmod(abs(hash(date_key)), 100) / 100.0 - 0.5) AS noise,
         datediff(date_key, DATE'2023-01-01') AS d FROM days
)
SELECT
  date_key,
  ROUND(2.6 + 0.45*sin(d/80.0) + 0.3*sin(d/200.0)
        + 0.4 / (1 + exp(-datediff(date_key, DATE'2026-03-01') / 20.0)) + 0.05*noise, 3) AS jet_fuel_usd_gal,
  ROUND(82 + 9*sin(d/85.0) + 6*sin(d/210.0) + 5*noise, 1) AS brent_usd_bbl,
  ROUND(103 + 4*sin(d/120.0) + 0.6*noise, 2) AS usd_index,
  ROUND(0.2*sin(d/40.0) + 0.6*noise, 2) AS net_spec_positioning_z
FROM s;

ALTER TABLE {{ns}}.altfeed_jet_fuel_futures ALTER COLUMN jet_fuel_usd_gal COMMENT 'Front-month jet-fuel price (USD per gallon).';

-- 14) altfeed_defense_tracking (geo) ----------------------------------------
CREATE OR REPLACE TABLE {{ns}}.altfeed_defense_tracking
COMMENT 'Raw alt-data feed (satellite imagery + AIS ship-tracking + contract-award scrape): geolocated observations of Boeing facilities and defense activity. Imagery pixels live in the filings volume; the governed metadata and an image pointer land here.'
AS SELECT * FROM VALUES
  ('OBS-6601',TIMESTAMP'2026-05-28 18:22:00','Satellite','Everett Widebody Flightline','Boeing Everett WA',47.9230,-122.2810,17,'Built-but-undelivered 787 count on the flightline rising week over week.','{{vol}}/altfeeds/imagery/everett_flightline_2026-05-28.tif'),
  ('OBS-6588',TIMESTAMP'2026-05-27 18:05:00','Satellite','Renton 737 Storage','Boeing Renton WA',47.4900,-122.2160,42,'Completed 737 MAX awaiting delivery parked across employee lots and ramp.','{{vol}}/altfeeds/imagery/renton_storage_2026-05-27.tif'),
  ('OBS-6570',TIMESTAMP'2026-05-26 19:40:00','Satellite','St. Louis Defense','Boeing St. Louis MO',38.7480,-90.3600,9,'New T-7A and F-15EX airframes detected on the defense ramp, program ramp consistent.','{{vol}}/altfeeds/imagery/stlouis_defense_2026-05-26.tif'),
  ('OBS-6541',TIMESTAMP'2026-05-24 06:15:00','AIS-Ship','Inbound component vessel','Port of Seattle WA',47.6010,-122.3360,1,'Vessel MV Atlantic Cartier carrying 787 wing spars berthed, two days behind ETA.','{{vol}}/altfeeds/imagery/ais_seattle_2026-05-24.png'),
  ('OBS-6500',TIMESTAMP'2026-05-20 17:30:00','Contract','US DoD award scrape','Arlington VA',38.8700,-77.0560,3,'Three new Boeing defense task orders detected in award feeds totaling mid-hundreds of millions.','{{vol}}/altfeeds/imagery/contract_award_2026-05-20.png'),
  ('OBS-6320',TIMESTAMP'2025-09-06 18:10:00','Satellite','Renton 737 Storage','Boeing Renton WA',47.4900,-122.2160,33,'Undelivered inventory ticked up after the quality-escape inspection hold.','{{vol}}/altfeeds/imagery/renton_storage_2025-09-06.tif'),
  ('OBS-5100',TIMESTAMP'2024-01-22 18:02:00','Satellite','Renton 737 Storage','Boeing Renton WA',47.4900,-122.2160,51,'Storage peaked during the door-plug grounding and production pause.','{{vol}}/altfeeds/imagery/renton_storage_2024-01-22.tif'),
  ('OBS-6610',TIMESTAMP'2026-05-29 18:30:00','Satellite','Everett Widebody Flightline','Boeing Everett WA',47.9230,-122.2810,18,'Flightline count holds elevated as widebody deliveries lag plan.','{{vol}}/altfeeds/imagery/everett_flightline_2026-05-29.tif')
AS t(obs_id, captured_at, asset_type, facility, site, lat, lon, object_count, detail, image_uri);

ALTER TABLE {{ns}}.altfeed_defense_tracking ALTER COLUMN object_count COMMENT 'Detected object count (aircraft / vessels / awards) for the observation.';
ALTER TABLE {{ns}}.altfeed_defense_tracking ALTER COLUMN image_uri COMMENT 'UC volume pointer to the source imagery/blob (pixels stored in the volume, metadata governed here).';
