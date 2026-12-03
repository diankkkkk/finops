-- ============================================================================
-- EMBEDDED INSURANCE DEMO v2 - Simplified Schema
-- Drivewise-style telematics with embedded insurance offers
--
-- Architecture:
--   financial_services.insurance_trip_wise (Delta)  - Reference data: products
--   Lakebase (OLTP)    - Real-time transactional: devices, offers, offer_responses
--   Bronze (Delta)     - Raw data: telemetry, trips, policies, CDC tables
--   Silver (Delta)     - Cleaned: telemetry, trips, offers
--   Gold (Delta)       - Analytical: dim_drivers, dim_products, dim_risk_zones,
--                        policies, trips, offers, conversions
-- ============================================================================


-- ############################################################################
-- FINANCIAL_SERVICES.INSURANCE_TRIP_WISE (DELTA TABLES) - Reference/dimension data
-- ############################################################################

-- ============================================================================
-- PRODUCTS - Insurance product catalog
-- ============================================================================
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.products (
    product_id STRING COMMENT 'Unique product identifier',
    product_name STRING COMMENT 'Display name',
    product_type STRING COMMENT 'Type: liability, collision, comprehensive, roadside, trip_coverage',
    base_premium_monthly FLOAT COMMENT 'Base monthly premium before discounts',
    trip_premium FLOAT COMMENT 'Per-trip premium for embedded coverage',
    max_discount_pct FLOAT COMMENT 'Maximum discount percentage available',
    is_active BOOLEAN COMMENT 'Whether product is currently offered'
)
USING DELTA
COMMENT 'Insurance product catalog';


-- ############################################################################
-- LAKEBASE POSTGRES (OLTP) - Real-time transactional data
-- ############################################################################

-- Devices (driver + vehicle registration)
CREATE TABLE IF NOT EXISTS lakebase.devices (
    device_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    driver_name VARCHAR(255),
    vehicle_make VARCHAR(50),
    vehicle_model VARCHAR(50),
    vehicle_year INT,
    policy_number VARCHAR(50),
    registered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    total_miles FLOAT DEFAULT 0.0,
    driving_score FLOAT DEFAULT 100.0,
    status VARCHAR(20) DEFAULT 'registered'    -- 'registered', 'active', 'inactive'
);

-- Offers shown to users
CREATE TABLE IF NOT EXISTS lakebase.offers (
    offer_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    device_id UUID REFERENCES lakebase.devices(device_id),
    product_id VARCHAR(50),                -- references financial_services.insurance_trip_wise.products
    trip_id VARCHAR(50),
    -- Trigger context
    offer_trigger VARCHAR(50),             -- 'trip_start', 'trip_end', 'leaving_home_zone', 'good_score', 'bad_neighborhood', 'inclement_weather', 'rough_road_conditions'
    -- Trip context when offer was shown
    trip_elapsed_seconds INT,
    trip_elapsed_miles FLOAT,
    current_driving_score FLOAT,
    -- Risk context (for contextual offers)
    risk_zone_id VARCHAR(50),              -- which risk zone triggered the offer
    weather_condition VARCHAR(50),         -- 'rain', 'snow', 'ice', 'fog'
    -- Offer details
    discount_pct DECIMAL(5,2),
    premium_amount DECIMAL(10,2),
    premium_period VARCHAR(20),            -- 'trip', 'monthly'
    offered_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP
);

-- User responses to offers
CREATE TABLE IF NOT EXISTS lakebase.offer_responses (
    response_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    offer_id UUID REFERENCES lakebase.offers(offer_id),
    device_id UUID REFERENCES lakebase.devices(device_id),
    response_type VARCHAR(20),             -- 'viewed', 'dismissed', 'clicked', 'signed_up'
    responded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    time_to_response_seconds INT
);

-- Indexes
CREATE INDEX idx_offers_device ON lakebase.offers(device_id);
CREATE INDEX idx_offers_trigger ON lakebase.offers(offer_trigger);
CREATE INDEX idx_offers_trip ON lakebase.offers(trip_id);
CREATE INDEX idx_responses_offer ON lakebase.offer_responses(offer_id);

-- Seed sample products (run in Databricks)
-- Traditional monthly products (Chicago metro, average driver profile)
-- Liability limits shown as bodily injury per person / per accident / property damage (thousands)
INSERT INTO financial_services.insurance_trip_wise.products VALUES
('prod-001', 'Liability - State Minimum (25/50/25)',  'liability',     68.00,  NULL, 15, true),
('prod-002', 'Liability - Standard (100/300/100)',     'liability',     97.00,  NULL, 25, true),
('prod-003', 'Collision ($500 Deductible)',            'collision',    112.00,  NULL, 30, true),
('prod-004', 'Comprehensive ($250 Deductible)',        'comprehensive', 47.00,  NULL, 20, true),
('prod-005', 'Full Coverage Bundle',                   'comprehensive',199.00,  NULL, 35, true),
('prod-006', 'Roadside Assistance',                    'roadside',      4.99,  NULL, 10, true),
-- Embedded per-trip products (contextual, triggered by driving context)
-- Extended Zone Protection: coverage when leaving home zone / driving in unfamiliar areas
('prod-101', 'Extended Zone Protection',  'trip_coverage', NULL, 2.49, 20, true),
-- Zone Shield: adds theft/vandalism comp coverage when entering high-crime areas
('prod-102', 'High-Risk Zone Shield',     'trip_coverage', NULL, 1.79, 15, true),
-- Adverse Weather: parametric comprehensive for hail/flood damage during bad weather
('prod-103', 'Adverse Weather Cover',     'trip_coverage', NULL, 0.99, 10, true),
-- Roadside On-Demand: single-trip tow + lockout + fuel delivery for rough road conditions
('prod-104', 'Roadside On-Demand',        'trip_coverage', NULL, 1.29, 10, true);


-- ############################################################################
-- BRONZE LAYER - Raw data from sources
-- ############################################################################

-- Telemetry from Zerobus (high-volume streaming) - ONLY streaming table
CREATE TABLE IF NOT EXISTS bronze.device_telemetry (
    device_id STRING,
    timestamp BIGINT,
    latitude DOUBLE,
    longitude DOUBLE,
    speed_mph FLOAT,
    acceleration_x FLOAT,
    acceleration_y FLOAT,
    acceleration_z FLOAT,
    heading FLOAT,
    event_type STRING,        -- 'normal', 'hard_brake', 'rapid_accel', 'sharp_turn', 'speeding'
    event_severity FLOAT,     -- 0.0 to 1.0
    trip_id STRING,
    is_night_driving BOOLEAN,
    trip_distance_miles FLOAT,
    trip_duration_seconds INT,
    _ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
) USING DELTA;

-- CDC from Lakebase: Devices
CREATE TABLE IF NOT EXISTS bronze.devices_cdc (
    device_id STRING,
    driver_name STRING,
    vehicle_make STRING,
    vehicle_model STRING,
    vehicle_year INT,
    policy_number STRING,
    registered_at TIMESTAMP,
    total_miles FLOAT,
    driving_score FLOAT,
    status STRING,
    _cdc_operation STRING,
    _cdc_timestamp TIMESTAMP
) USING DELTA;

-- CDC from Lakebase: Offers
CREATE TABLE IF NOT EXISTS bronze.offers_cdc (
    offer_id STRING,
    device_id STRING,
    product_id STRING,
    trip_id STRING,
    offer_trigger STRING,
    trip_elapsed_seconds INT,
    trip_elapsed_miles FLOAT,
    current_driving_score FLOAT,
    discount_pct FLOAT,
    premium_monthly FLOAT,
    offered_at TIMESTAMP,
    _cdc_operation STRING,
    _cdc_timestamp TIMESTAMP
) USING DELTA;

-- CDC from Lakebase: Offer Responses
CREATE TABLE IF NOT EXISTS bronze.offer_responses_cdc (
    response_id STRING,
    offer_id STRING,
    device_id STRING,
    response_type STRING,
    responded_at TIMESTAMP,
    time_to_response_seconds INT,
    _cdc_operation STRING,
    _cdc_timestamp TIMESTAMP
) USING DELTA;

-- Raw trip telemetry events (detailed level - one row per telemetry point)
CREATE TABLE IF NOT EXISTS bronze.trips (
    trip_id STRING,
    device_id STRING,
    timestamp BIGINT,

    -- Location
    latitude DOUBLE,
    longitude DOUBLE,

    -- Speed (for avg/max calculation in silver/gold)
    speed_mph FLOAT,

    -- Event classification (for counting in silver/gold)
    -- 'trip_start' and 'trip_end' events used to derive start/end timestamps
    event_type STRING,                     -- 'trip_start', 'trip_end', 'normal', 'hard_brake', 'rapid_accel', 'sharp_turn', 'speeding'
    event_severity FLOAT,                  -- 0.0 to 1.0

    -- Time context (for night_driving_pct calculation)
    is_night_driving BOOLEAN,              -- true if 11PM-5AM

    -- Weather context (for inclement_weather_pct calculation)
    weather_condition STRING,              -- 'clear', 'rain', 'snow', 'ice', 'fog'

    -- Risk zone context (for high_risk_area_pct calculation)
    risk_zone_name STRING,                 -- NULL if not in a risk zone
    risk_zone_score FLOAT,                 -- 0-100, NULL if not in zone

    -- Running totals at event time
    distance_miles FLOAT,
    duration_seconds INT,

    _ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
) USING DELTA;

-- Raw policy events (from offer conversions and registrations)
CREATE TABLE IF NOT EXISTS bronze.policies (
    policy_id STRING,
    device_id STRING,
    product_id STRING,
    -- Policy Classification
    policy_type STRING,                    -- 'existing', 'embedded_trip', 'full_term'
    -- For existing policies (competitor coverage)
    carrier_name STRING,
    -- For embedded/trip policies
    trip_id STRING,
    offer_id STRING,
    -- Coverage Details
    premium_amount FLOAT,
    premium_period STRING,                 -- 'trip', 'monthly', 'annual'
    discount_pct FLOAT,
    coverage_level STRING,                 -- 'minimum', 'standard', 'premium'
    -- Dates & Status
    effective_timestamp BIGINT,
    expiration_timestamp BIGINT,
    status STRING,                         -- 'active', 'expired', 'cancelled'
    -- Conversion Context
    driving_score_at_signup FLOAT,
    trips_completed_at_signup INT,
    _ingested_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP()
) USING DELTA;

-- ############################################################################
-- SILVER LAYER - Cleaned and enriched
-- ############################################################################

-- Cleaned Telemetry
CREATE TABLE IF NOT EXISTS silver.device_telemetry (
    device_id STRING,
    event_timestamp TIMESTAMP,
    event_date DATE,
    latitude DOUBLE,
    longitude DOUBLE,
    speed_mph FLOAT,
    acceleration_magnitude FLOAT,      -- sqrt(x^2 + y^2 + z^2)
    event_type STRING,
    event_severity FLOAT,
    trip_id STRING,
    is_night_driving BOOLEAN,
    trip_distance_miles FLOAT,
    trip_duration_seconds INT
) USING DELTA
PARTITIONED BY (event_date);

-- Cleaned trips (joined start/end events, calculated metrics)
CREATE TABLE IF NOT EXISTS silver.trips (
    trip_id STRING,
    device_id STRING,
    zone_key BIGINT,                       -- FK to gold.dim_risk_zones
    -- Timing
    start_timestamp BIGINT,
    end_timestamp BIGINT,
    duration_seconds INT,
    trip_date DATE,
    -- Distance & Location
    distance_miles FLOAT,
    start_latitude DOUBLE,
    start_longitude DOUBLE,
    end_latitude DOUBLE,
    end_longitude DOUBLE,
    -- Calculated speed metrics
    avg_speed_mph FLOAT,
    max_speed_mph FLOAT,
    -- Event counts (aggregated from telemetry)
    hard_brake_count INT,
    rapid_accel_count INT,
    sharp_turn_count INT,
    speeding_count INT,
    total_events INT,
    -- Risk context (calculated from telemetry points)
    night_driving_pct FLOAT,               -- % of trip during 11PM-5AM
    high_risk_area_pct FLOAT,              -- % of trip in risk zones
    inclement_weather_pct FLOAT,           -- % of trip in bad weather
    -- Calculated trip score
    trip_score FLOAT,                      -- 0-100 based on events
    -- Status
    status STRING                          -- 'in_progress', 'completed'
) USING DELTA
PARTITIONED BY (trip_date);

-- Enriched Offers (joined with products and responses)
CREATE TABLE IF NOT EXISTS silver.offers (
    offer_id STRING,
    device_id STRING,
    product_id STRING,
    product_name STRING,
    product_type STRING,
    trip_id STRING,
    -- Trigger & timing
    offer_trigger STRING,
    trip_elapsed_seconds INT,
    trip_elapsed_pct FLOAT,            -- % of typical 20-min trip
    trip_phase STRING,                 -- 'start' (0-20%), 'middle' (20-80%), 'end' (80-100%)
    -- Driver context
    current_driving_score FLOAT,
    score_band STRING,                 -- 'excellent' (90+), 'good' (70-89), 'fair' (50-69), 'poor' (<50)
    -- Offer details
    discount_pct FLOAT,
    premium_monthly DECIMAL(10,2),
    offered_at TIMESTAMP,
    offered_date DATE,
    -- Response (from offer_responses)
    response_type STRING,              -- 'viewed', 'dismissed', 'clicked', 'signed_up', NULL
    was_clicked BOOLEAN,
    did_convert BOOLEAN,
    time_to_response_seconds INT
) USING DELTA
PARTITIONED BY (offered_date);


-- ############################################################################
-- GOLD LAYER - Analytics ready
-- ############################################################################

-- DIMENSION: Drivers
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.dim_drivers (
    driver_key BIGINT GENERATED ALWAYS AS IDENTITY,
    device_id STRING,
    driver_name STRING,
    vehicle_info STRING,               -- "2022 Toyota Camry"
    policy_number STRING,
    registration_date DATE,
    current_driving_score FLOAT,
    total_trips INT,
    total_miles FLOAT,
    risk_tier STRING,                  -- 'low', 'medium', 'high'
    status STRING,                     -- 'registered', 'active', 'inactive'
    -- Address attributes
    address_line1 STRING,
    address_line2 STRING,
    city STRING,
    state STRING,
    zip_code STRING,
    country STRING DEFAULT 'US',
    -- Embedded policy
    has_embedded_policy BOOLEAN,
    embedded_policy_product STRING
) USING DELTA;

-- DIMENSION: Products
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.dim_products (
    product_key BIGINT GENERATED ALWAYS AS IDENTITY,
    product_id STRING,
    product_name STRING,
    product_type STRING,
    base_premium_monthly DECIMAL(10,2),
    max_discount_pct DECIMAL(5,2)
) USING DELTA;

-- DIMENSION: Risk Zones
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.dim_risk_zones (
    zone_key BIGINT GENERATED ALWAYS AS IDENTITY,
    zone_id STRING,
    zone_name STRING,
    city STRING,
    -- Bounding Box
    min_latitude DOUBLE,
    max_latitude DOUBLE,
    min_longitude DOUBLE,
    max_longitude DOUBLE,
    -- Risk Classification
    risk_level STRING,                     -- 'low', 'medium', 'high', 'very_high'
    risk_score FLOAT,                      -- 0-100
    risk_type STRING,                      -- 'theft', 'accidents', 'vandalism', 'weather'
    is_active BOOLEAN
) USING DELTA;

-- FACT: Policies (enriched with product info)
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.policies (
    policy_id STRING,
    device_id STRING,
    product_id STRING,
    product_name STRING,
    product_type STRING,
    -- Policy Classification
    policy_type STRING,                    -- 'existing', 'embedded_trip', 'full_term'
    carrier_name STRING,                   -- for existing policies
    -- For embedded/trip policies
    trip_id STRING,
    offer_id STRING,
    -- Coverage Details
    premium_amount FLOAT,
    premium_period STRING,
    discount_pct FLOAT,
    coverage_level STRING,
    -- Dates
    effective_timestamp BIGINT,
    expiration_timestamp BIGINT,
    effective_date DATE,
    -- Status
    status STRING,
    -- Conversion Context
    driving_score_at_signup FLOAT,
    trips_completed_at_signup INT,
    -- Calculated fields
    policy_duration_days INT,
    is_active BOOLEAN
) USING DELTA
PARTITIONED BY (effective_date);

-- FACT: Trips (primary analytical trips table)
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.trips (
    trip_id STRING COMMENT 'Unique trip session identifier',
    device_id STRING COMMENT 'Device identifier',
    zone_key BIGINT COMMENT 'FK to gold.dim_risk_zones',
    -- Timing
    start_timestamp BIGINT COMMENT 'Trip start Unix timestamp',
    end_timestamp BIGINT COMMENT 'Trip end Unix timestamp',
    duration_seconds INT COMMENT 'Total trip duration',
    trip_date DATE COMMENT 'Trip date for partitioning',
    -- Distance & Location
    distance_miles FLOAT COMMENT 'Total trip distance',
    start_latitude DOUBLE COMMENT 'Trip start GPS latitude',
    start_longitude DOUBLE COMMENT 'Trip start GPS longitude',
    end_latitude DOUBLE COMMENT 'Trip end GPS latitude',
    end_longitude DOUBLE COMMENT 'Trip end GPS longitude',
    -- Driving Metrics
    avg_speed_mph FLOAT COMMENT 'Average speed during trip',
    max_speed_mph FLOAT COMMENT 'Maximum speed during trip',
    trip_score FLOAT COMMENT 'Calculated trip score 0-100',
    -- Event Counts
    hard_brake_count INT COMMENT 'Number of hard braking events',
    rapid_accel_count INT COMMENT 'Number of rapid acceleration events',
    sharp_turn_count INT COMMENT 'Number of sharp turn events',
    speeding_count INT COMMENT 'Number of speeding events',
    -- Risk Context (% of trip affected)
    night_driving_pct FLOAT COMMENT 'Percent of trip during night hours (11PM-5AM)',
    high_risk_area_pct FLOAT COMMENT 'Percent of trip in high-risk zones',
    inclement_weather_pct FLOAT COMMENT 'Percent of trip in bad weather conditions',
    -- Offer Metrics (enriched from offers data)
    offers_shown INT COMMENT 'Number of offers shown during trip',
    offers_clicked INT COMMENT 'Number of offers clicked',
    did_convert BOOLEAN COMMENT 'Whether driver purchased embedded insurance',
    converting_trigger STRING COMMENT 'Which trigger led to conversion',
    -- Status
    status STRING COMMENT 'Trip status: in_progress, completed'
) USING DELTA
PARTITIONED BY (trip_date)
COMMENT 'Aggregated trip summaries - primary analytical trips table';

-- FACT: Offers
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.fact_offers (
    offer_id STRING,
    device_id STRING,
    trip_id STRING,
    product_name STRING,
    offered_at TIMESTAMP,
    offer_date DATE,
    offer_trigger STRING,              -- 'leaving_home_zone', 'bad_neighborhood', 'inclement_weather', 'rough_road_conditions'
    trip_phase STRING,                 -- 'start', 'middle', 'end'
    trip_elapsed_pct FLOAT,
    driver_score_at_offer FLOAT,
    driver_score_band STRING,
    discount_pct FLOAT,
    premium_monthly DECIMAL(10,2),
    was_clicked BOOLEAN,
    did_sign_up BOOLEAN,
    time_to_response_seconds INT
) USING DELTA
PARTITIONED BY (offer_date);

-- FACT: Conversions
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.fact_conversions (
    policy_id STRING,
    device_id STRING,
    product_name STRING,
    signed_up_at TIMESTAMP,
    signup_date DATE,
    converting_offer_id STRING,
    converting_trigger STRING,
    trip_phase_at_conversion STRING,
    driving_score FLOAT,
    trips_before_signup INT,
    days_since_registration INT,
    premium_monthly DECIMAL(10,2),
    discount_pct FLOAT
) USING DELTA
PARTITIONED BY (signup_date);

-- ============================================================================
-- TELEMATICS: Brickwise Device Data (live)
-- ============================================================================
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.brickwise_device_data (
    device_id STRING COMMENT 'Unique device identifier',
    timestamp BIGINT COMMENT 'Unix timestamp in seconds',
    latitude DOUBLE COMMENT 'GPS latitude coordinate',
    longitude DOUBLE COMMENT 'GPS longitude coordinate',
    altitude FLOAT COMMENT 'Altitude in meters',
    speed_mph FLOAT COMMENT 'Current speed in miles per hour',
    acceleration_x FLOAT COMMENT 'Forward/backward acceleration in G-force',
    acceleration_y FLOAT COMMENT 'Left/right acceleration in G-force',
    acceleration_z FLOAT COMMENT 'Up/down acceleration in G-force',
    heading FLOAT COMMENT 'Direction in degrees (0-360)',
    event_type STRING COMMENT 'Type: normal, hard_brake, rapid_accel, sharp_turn, speeding',
    event_severity FLOAT COMMENT 'Severity rating from 0.0 to 1.0',
    trip_id STRING COMMENT 'Unique trip session identifier',
    is_night_driving BOOLEAN COMMENT 'True if driving between 11 PM and 5 AM',
    phone_usage BOOLEAN COMMENT 'True if phone was used while driving',
    trip_distance_miles FLOAT COMMENT 'Total trip distance in miles',
    trip_duration_seconds INT COMMENT 'Total trip duration in seconds'
) USING DELTA
COMMENT 'Drivewise telematics data from mobile app tracking driving behavior';

-- ============================================================================
-- TELEMATICS: Brickwise Device Data History (archive)
-- ============================================================================
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.brickwise_device_data_history (
    device_id STRING COMMENT 'Unique device identifier',
    timestamp BIGINT COMMENT 'Unix timestamp in seconds',
    latitude DOUBLE COMMENT 'GPS latitude coordinate',
    longitude DOUBLE COMMENT 'GPS longitude coordinate',
    altitude FLOAT COMMENT 'Altitude in meters',
    speed_mph FLOAT COMMENT 'Current speed in miles per hour',
    acceleration_x FLOAT COMMENT 'Forward/backward acceleration in G-force',
    acceleration_y FLOAT COMMENT 'Left/right acceleration in G-force',
    acceleration_z FLOAT COMMENT 'Up/down acceleration in G-force',
    heading FLOAT COMMENT 'Direction in degrees (0-360)',
    event_type STRING COMMENT 'Type: normal, hard_brake, rapid_accel, sharp_turn, speeding',
    event_severity FLOAT COMMENT 'Severity rating from 0.0 to 1.0',
    trip_id STRING COMMENT 'Unique trip session identifier',
    is_night_driving BOOLEAN COMMENT 'True if driving between 11 PM and 5 AM',
    phone_usage BOOLEAN COMMENT 'True if phone was used while driving',
    trip_distance_miles FLOAT COMMENT 'Total trip distance in miles',
    trip_duration_seconds INT COMMENT 'Total trip duration in seconds'
) USING DELTA
COMMENT 'Historical archive of drivewise telematics data';

-- AGGREGATE: Offer Performance (KEY TABLE)
-- Answers: "When during the trip should we show offers?"
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.agg_offer_performance (
    report_date DATE,
    offer_trigger STRING,
    trip_phase STRING,
    product_name STRING,
    offers_shown INT,
    offers_clicked INT,
    offers_converted INT,
    click_rate FLOAT,
    conversion_rate FLOAT,
    avg_driver_score FLOAT,
    total_premium_converted DECIMAL(10,2)
) USING DELTA
PARTITIONED BY (report_date);

-- AGGREGATE: Driver Conversions
-- Answers: "Which drivers signed up and what converted them?"
CREATE TABLE IF NOT EXISTS financial_services.insurance_trip_wise.agg_driver_conversions (
    device_id STRING,
    driver_name STRING,
    registration_date DATE,
    conversion_date DATE,
    days_to_convert INT,
    trips_to_convert INT,
    offers_seen_before_conversion INT,
    converting_trigger STRING,
    converting_product STRING,
    trip_phase_at_conversion STRING,
    driving_score_at_conversion FLOAT,
    premium_monthly DECIMAL(10,2),
    discount_earned_pct FLOAT
) USING DELTA;


-- ############################################################################
-- KEY ANALYTICS QUERIES
-- ############################################################################

-- Q1: When during a trip should we show offers?
SELECT
    offer_trigger,
    trip_phase,
    SUM(offers_shown) as total_offers,
    SUM(offers_converted) as conversions,
    ROUND(SUM(offers_converted) * 100.0 / NULLIF(SUM(offers_shown), 0), 2) as conversion_rate_pct
FROM financial_services.insurance_trip_wise.agg_offer_performance
WHERE report_date >= DATEADD(day, -30, CURRENT_DATE())
GROUP BY offer_trigger, trip_phase
ORDER BY conversion_rate_pct DESC;

-- Q2: Which products convert best?
SELECT
    product_name,
    SUM(offers_shown) as offers,
    SUM(offers_converted) as signups,
    ROUND(SUM(offers_converted) * 100.0 / NULLIF(SUM(offers_shown), 0), 2) as conversion_rate_pct
FROM financial_services.insurance_trip_wise.agg_offer_performance
GROUP BY product_name
ORDER BY conversion_rate_pct DESC;

-- Q3: What converts drivers?
SELECT
    converting_trigger,
    trip_phase_at_conversion,
    COUNT(*) as conversions,
    ROUND(AVG(days_to_convert), 1) as avg_days,
    ROUND(AVG(trips_to_convert), 1) as avg_trips
FROM financial_services.insurance_trip_wise.agg_driver_conversions
GROUP BY converting_trigger, trip_phase_at_conversion
ORDER BY conversions DESC;

-- Q4: Conversion funnel
SELECT
    COUNT(*) as total_drivers,
    SUM(CASE WHEN total_trips > 0 THEN 1 ELSE 0 END) as with_trips,
    SUM(CASE WHEN has_embedded_policy THEN 1 ELSE 0 END) as converted
FROM financial_services.insurance_trip_wise.dim_drivers;
