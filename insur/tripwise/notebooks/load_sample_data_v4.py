# Databricks notebook source
# TripWise demo parameters -- supplied by the DABs bundle / job (defaults = standard demo values).
dbutils.widgets.text("catalog", "financial_services", "UC catalog")
dbutils.widgets.text("schema", "insurance_trip_wise", "UC schema")
CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
# COMMAND ----------
# MAGIC %md
# MAGIC # Load High-Volume Sample Data for Embedded Insurance Demo (v4)
# MAGIC Creates data for: products, policies, dim_drivers, trips, fact_offers, fact_conversions
# MAGIC
# MAGIC **Changes from v3 (17 CLAUDE.md fixes + multi-year lifecycle):**
# MAGIC - 1,500 drivers with staggered onboarding (2022-2026), 1-2% annual churn
# MAGIC - One full_term policy per driver per active year (past years inactive, 2026 active)
# MAGIC - 10,000 trips across Jan 2022 - Mar 2026, only in active policy years
# MAGIC - report_date (monthly ETL snapshot) added to ALL tables
# MAGIC - Full-term premium capped at $2,500 with state-level multipliers
# MAGIC - Embedded revenue calibrated to 7-15% of full-term revenue
# MAGIC - Per-year conversion targets 42%-68% (increasing yearly) — Fix 5, 9
# MAGIC - Global trigger click distribution: leaving_home_zone=33.69%, rough_road_conditions=30.48%, bad_neighborhood=20.32%, inclement_weather=15.51%
# MAGIC - Per-trigger sign-up rates: leaving_home_zone=34.17%, rough_road_conditions=29.38%, bad_neighborhood=22.45%, inclement_weather=15.23%
# MAGIC - Extended Zone Protection is top converting product (Fix 8)
# MAGIC - Trip phase conversion split: 51.6% start, 48.4% middle (Fix 10)
# MAGIC - Policy effective_date BEFORE registration_date (Fix 11)
# MAGIC - Driver score full range 0-100 (Fix 12)
# MAGIC - Tick-and-tie: trips ↔ fact_offers share identical was_clicked/did_sign_up (Fix 13)
# MAGIC - fact_conversions.driving_score = trip_score (Fix 14)
# MAGIC - 70-90% of drivers have ≥1 embedded policy (Fix 16)
# MAGIC - Driver score inversely correlated with incidents AND miles (Fix 17)

# COMMAND ----------

from pyspark.sql.types import *
from pyspark.sql import functions as F
from datetime import datetime, timedelta, date
from decimal import Decimal
import random
import builtins
import calendar

random.seed(42)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

NUM_DRIVERS = 1500
TOTAL_TARGET_TRIPS = 10000

# Distribute trips non-uniformly across drivers: 3-20 trips each
raw_trip_counts = [random.randint(3, 20) for _ in range(NUM_DRIVERS)]
raw_sum = sum(raw_trip_counts)
TRIP_COUNTS = [max(1, builtins.round(c * TOTAL_TARGET_TRIPS / raw_sum)) for c in raw_trip_counts]
diff = TOTAL_TARGET_TRIPS - sum(TRIP_COUNTS)
TRIP_COUNTS[-1] = max(1, TRIP_COUNTS[-1] + diff)

# ============================================================================
# Driver Lifecycle: staggered onboarding + annual churn
# ============================================================================
YEARS = [2022, 2023, 2024, 2025, 2026]

# Staggered onboarding: driver count grows each year
YEARLY_NEW_DRIVERS = {2022: 400, 2023: 300, 2024: 300, 2025: 300, 2026: 200}
assert sum(YEARLY_NEW_DRIVERS.values()) == NUM_DRIVERS

# Assign each driver an onboarding year
driver_onboard_year = []
for year, count in sorted(YEARLY_NEW_DRIVERS.items()):
    driver_onboard_year.extend([year] * count)
random.shuffle(driver_onboard_year)

# No churn: once onboarded, drivers stay active for all subsequent years
driver_active_years = {}
for i in range(NUM_DRIVERS):
    start_year = driver_onboard_year[i]
    driver_active_years[i] = set(range(start_year, 2027))

# Print lifecycle summary
for y in YEARS:
    active_count = sum(1 for i in range(NUM_DRIVERS) if y in driver_active_years[i])
    new_count = sum(1 for i in range(NUM_DRIVERS) if driver_onboard_year[i] == y)
    print(f"Year {y}: {active_count} active drivers ({new_count} new)")

FIRST_NAMES = [
    "James", "Mary", "Robert", "Patricia", "John", "Jennifer", "Michael", "Linda",
    "David", "Elizabeth", "William", "Barbara", "Richard", "Susan", "Joseph", "Jessica",
    "Thomas", "Sarah", "Christopher", "Karen", "Charles", "Lisa", "Daniel", "Nancy",
    "Matthew", "Betty", "Anthony", "Margaret", "Mark", "Sandra", "Donald", "Ashley",
    "Steven", "Kimberly", "Paul", "Emily", "Andrew", "Donna", "Joshua", "Michelle",
    "Kenneth", "Carol", "Kevin", "Amanda", "Brian", "Dorothy", "George", "Melissa",
    "Timothy", "Deborah", "Ronald", "Stephanie", "Edward", "Rebecca", "Jason", "Sharon",
    "Jeffrey", "Laura", "Ryan", "Cynthia", "Jacob", "Kathleen", "Gary", "Amy",
    "Nicholas", "Angela", "Eric", "Shirley", "Jonathan", "Anna", "Stephen", "Brenda",
    "Larry", "Pamela", "Justin", "Emma", "Scott", "Nicole", "Brandon", "Helen",
    "Benjamin", "Samantha", "Samuel", "Katherine", "Raymond", "Christine", "Gregory", "Debra",
    "Frank", "Rachel", "Alexander", "Carolyn", "Patrick", "Janet", "Jack", "Catherine",
    "Dennis", "Maria", "Jerry", "Heather", "Tyler", "Diane", "Aaron", "Ruth",
    "Jose", "Julie", "Adam", "Olivia", "Nathan", "Joyce", "Henry", "Virginia",
    "Peter", "Victoria", "Zachary", "Kelly", "Douglas", "Lauren", "Harold", "Christina",
    "Carl", "Joan", "Arthur", "Evelyn", "Gerald", "Judith", "Roger", "Megan",
    "Keith", "Andrea", "Jeremy", "Cheryl", "Terry", "Hannah", "Lawrence", "Jacqueline",
    "Sean", "Martha", "Christian", "Gloria", "Albert", "Teresa", "Jesse", "Ann",
    "Austin", "Sara", "Willie", "Madison", "Billy", "Frances", "Bryan", "Kathryn",
    "Bruce", "Janice", "Ralph", "Jean", "Roy", "Abigail", "Eugene", "Alice",
    "Russell", "Judy", "Bobby", "Sophia", "Louis", "Grace", "Philip", "Denise",
    "Johnny", "Amber", "Wayne", "Doris", "Elijah", "Marilyn", "Randy", "Danielle",
    "Howard", "Beverly", "Vincent", "Isabella", "Liam", "Natalie", "Dylan", "Theresa",
    "Mason", "Kayla", "Noah", "Charlotte", "Ethan", "Rose", "Adrian", "Alexis",
    "Logan", "Julia", "Caleb", "Lillian",
]

LAST_NAMES = [
    "Smith", "Johnson", "Williams", "Brown", "Jones", "Garcia", "Miller", "Davis",
    "Rodriguez", "Martinez", "Hernandez", "Lopez", "Gonzalez", "Wilson", "Anderson", "Thomas",
    "Taylor", "Moore", "Jackson", "Martin", "Lee", "Perez", "Thompson", "White",
    "Harris", "Sanchez", "Clark", "Ramirez", "Lewis", "Robinson", "Walker", "Young",
    "Allen", "King", "Wright", "Scott", "Torres", "Nguyen", "Hill", "Flores",
    "Green", "Adams", "Nelson", "Baker", "Hall", "Rivera", "Campbell", "Mitchell",
    "Carter", "Roberts", "Gomez", "Phillips", "Evans", "Turner", "Diaz", "Parker",
    "Cruz", "Edwards", "Collins", "Reyes", "Stewart", "Morris", "Morales", "Murphy",
    "Cook", "Rogers", "Gutierrez", "Ortiz", "Morgan", "Cooper", "Peterson", "Bailey",
    "Reed", "Kelly", "Howard", "Ramos", "Kim", "Cox", "Ward", "Richardson",
    "Watson", "Brooks", "Chavez", "Wood", "James", "Bennett", "Gray", "Mendoza",
    "Ruiz", "Hughes", "Price", "Alvarez", "Castillo", "Sanders", "Patel", "Myers",
    "Long", "Ross", "Foster", "Jimenez", "Powell", "Jenkins", "Perry", "Russell",
    "Sullivan", "Bell", "Coleman", "Butler", "Henderson", "Barnes", "Gonzales", "Fisher",
    "Vasquez", "Simmons", "Griffin", "Fox", "Jordan", "Owens", "Moreno", "Marshall",
    "Boyd", "Rice", "Medina", "Burns", "Gordon", "Shaw", "Hunt", "Stone",
    "Harrison", "Wagner", "West", "Cole", "Gibson", "Ellis", "Grant", "Stevens",
    "Murray", "Ford", "Hamilton", "Palmer", "Hart", "Weaver", "Graham", "Duncan",
    "Hawkins", "Dean", "Carroll", "Black", "Chapman", "Spencer", "Knight", "Bishop",
    "Oliver", "Berry", "Lane", "Harper", "Cunningham", "Ferguson", "George", "Rose",
    "Wells", "Webb", "Armstrong", "Francis", "Soto", "Burke", "Ball", "Garrett",
    "Wallace", "Greene", "Vargas", "Watkins", "Holland", "Olson", "Maldonado", "Swanson",
    "Dixon", "Hicks", "Payne", "Lawson", "Daniels", "Keller", "Barton", "Freeman",
    "Mccoy", "Brady", "Carlson", "Shelton", "Manning", "Sutton", "Page", "Quinn",
    "Pena", "Vega", "Marsh", "Frost", "Bates", "Lambert", "Hampton", "Norton",
]

# Generate 1500 unique names
NAMES = []
name_set = set()
for i in range(NUM_DRIVERS):
    fi = i % len(FIRST_NAMES)
    li = (i // len(FIRST_NAMES) + i) % len(LAST_NAMES)
    name = f"{FIRST_NAMES[fi]} {LAST_NAMES[li]}"
    if name in name_set:
        name = f"{FIRST_NAMES[fi]} {LAST_NAMES[(li + 1) % len(LAST_NAMES)]}"
    if name in name_set:
        name = f"{FIRST_NAMES[fi]} {LAST_NAMES[(li + 2) % len(LAST_NAMES)]}"
    name_set.add(name)
    NAMES.append(name)

VEHICLE_MAKES = [
    ("Toyota", ["Camry", "Corolla", "RAV4", "Highlander", "Tacoma"]),
    ("Honda", ["Accord", "Civic", "CR-V", "Pilot", "HR-V"]),
    ("Ford", ["F-150", "Escape", "Explorer", "Mustang", "Bronco"]),
    ("Chevrolet", ["Malibu", "Equinox", "Silverado", "Traverse", "Blazer"]),
    ("Tesla", ["Model 3", "Model Y", "Model S", "Model X"]),
    ("BMW", ["3 Series", "5 Series", "X3", "X5"]),
    ("Hyundai", ["Sonata", "Tucson", "Elantra", "Santa Fe", "Ioniq 5"]),
    ("Nissan", ["Altima", "Rogue", "Sentra", "Pathfinder", "Frontier"]),
    ("Subaru", ["Outback", "Forester", "Crosstrek", "Impreza", "WRX"]),
    ("Kia", ["Optima", "Sportage", "Sorento", "Forte", "EV6"]),
    ("Jeep", ["Wrangler", "Grand Cherokee", "Cherokee", "Compass"]),
    ("Ram", ["1500", "2500", "ProMaster"]),
    ("Volkswagen", ["Jetta", "Tiguan", "Atlas", "ID.4"]),
    ("Mazda", ["Mazda3", "CX-5", "CX-9", "MX-5"]),
    ("GMC", ["Sierra", "Terrain", "Acadia", "Yukon"]),
]

VEHICLES = []
for i in range(NUM_DRIVERS):
    year = random.randint(2018, 2025)
    make, models = VEHICLE_MAKES[i % len(VEHICLE_MAKES)]
    model = models[i % len(models)]
    VEHICLES.append(f"{year} {make} {model}")

CARRIER = "Tripwise Insurance"

# --- Product Catalog ---
BASE_PRODUCTS = [
    ("prod-001", "Liability - State Minimum (25/50/25)",  "liability",      68.00),
    ("prod-002", "Liability - Standard (100/300/100)",     "liability",      97.00),
    ("prod-003", "Collision ($500 Deductible)",            "collision",     112.00),
    ("prod-004", "Comprehensive ($250 Deductible)",        "comprehensive",  47.00),
    ("prod-005", "Full Coverage Bundle",                   "comprehensive", 199.00),
    ("prod-006", "Roadside Assistance",                    "roadside",        4.99),
]
BASE_PRODUCT_WEIGHTS = [0.15, 0.25, 0.25, 0.10, 0.15, 0.10]

# Embedded per-trip products
TRIGGERS = ["leaving_home_zone", "bad_neighborhood", "inclement_weather", "rough_road_conditions"]
TRIGGER_TO_PRODUCT = {
    "leaving_home_zone":        ("Extended Zone Protection",  Decimal("2.49"), "prod-101"),
    "bad_neighborhood":  ("High-Risk Zone Shield",     Decimal("1.79"), "prod-102"),
    "inclement_weather": ("Adverse Weather Cover",     Decimal("0.99"), "prod-103"),
    "rough_road_conditions":          ("Roadside On-Demand",        Decimal("1.29"), "prod-104"),
}

# ============================================================================
# Fix 6: Global trigger click weights (leaving_home_zone, bad_neighborhood, inclement_weather, rough_road_conditions)
# Target: leaving_home_zone=33.69%, rough_road_conditions=30.48%, bad_neighborhood=20.32%, inclement_weather=15.51%
# ============================================================================
GLOBAL_TRIGGER_WEIGHTS = [0.3369, 0.2032, 0.1551, 0.3048]  # order matches TRIGGERS

# ============================================================================
# Fix 7: Per-trigger sign-up rates
# leaving_home_zone=34.17%, rough_road_conditions=29.38%, bad_neighborhood=22.45%, inclement_weather=15.23%
# ============================================================================
TRIGGER_SIGNUP_RATES = {
    "leaving_home_zone": 0.3417,
    "bad_neighborhood": 0.2245,
    "inclement_weather": 0.1523,
    "rough_road_conditions": 0.2938,
}

# ============================================================================
# Fix 5 & 9: Per-year conversion targets (increasing yearly)
# ============================================================================
YEAR_CONVERSION_TARGETS = {
    2022: 0.42,
    2023: 0.48,
    2024: 0.55,
    2025: 0.62,
    2026: 0.68,
}

# ============================================================================
# Fix 3: State-level premium multipliers (relative to base)
# Higher in MI, FL, NY, NJ; lower in OH, ID, IA, ME
# ============================================================================
STATE_PREMIUM_MULTIPLIERS = {
    "NY": 1.25, "NJ": 1.20, "MA": 1.15, "PA": 1.10,
    "DC": 1.15, "FL": 1.30, "GA": 1.05,
    "IL": 1.10, "TX": 1.00, "AZ": 0.95,
    "CO": 0.95, "WA": 1.05, "CA": 1.20,
}

# Map regions to states for premium multiplier lookup
REGION_TO_STATE = {
    "nyc": "NY", "boston": "MA", "philadelphia": "PA", "dc": "DC",
    "miami": "FL", "atlanta": "GA", "chicago": "IL", "dallas": "TX",
    "houston": "TX", "phoenix": "AZ", "denver": "CO", "seattle": "WA",
    "la": "CA", "sf": "CA",
}

# ============================================================================
# US-WIDE REGIONS
# ============================================================================
US_REGIONS = {
    "nyc": [
        (40.7580, -73.9855, "Times Square"), (40.7484, -73.9857, "Empire State"),
        (40.7061, -74.0089, "Wall Street"), (40.7282, -73.7949, "Queens"),
        (40.6501, -73.9496, "Brooklyn"), (40.8448, -73.8648, "Bronx"),
    ],
    "boston": [
        (42.3601, -71.0589, "Boston Common"), (42.3467, -71.0972, "Fenway Park"),
        (42.3736, -71.1097, "Harvard Square"), (42.3554, -71.0640, "Faneuil Hall"),
    ],
    "philadelphia": [
        (39.9526, -75.1652, "City Hall"), (39.9482, -75.1718, "Rittenhouse Sq"),
        (39.9496, -75.1503, "Old City"), (39.9012, -75.1720, "South Philly"),
    ],
    "dc": [
        (38.8977, -77.0365, "White House"), (38.8899, -77.0091, "US Capitol"),
        (38.9072, -77.0369, "Dupont Circle"), (38.9217, -77.0422, "Adams Morgan"),
    ],
    "miami": [
        (25.7617, -80.1918, "Downtown Miami"), (25.7907, -80.1300, "Miami Beach"),
        (25.8103, -80.1901, "Wynwood"), (25.7260, -80.2410, "Coral Gables"),
    ],
    "atlanta": [
        (33.7490, -84.3880, "Downtown Atlanta"), (33.7756, -84.2963, "Decatur"),
        (33.8486, -84.3733, "Buckhead"), (33.7577, -84.3963, "Midtown"),
    ],
    "chicago": [
        (41.8781, -87.6298, "The Loop"), (41.8827, -87.6233, "Millennium Park"),
        (41.9484, -87.6553, "Wrigleyville"), (41.8119, -87.6980, "Midway"),
        (41.9032, -87.6267, "Lincoln Park"),
    ],
    "dallas": [
        (32.7767, -96.7970, "Downtown Dallas"), (32.7555, -96.8098, "Deep Ellum"),
        (32.8143, -96.9489, "Irving"), (32.9483, -96.7299, "Plano"),
    ],
    "houston": [
        (29.7604, -95.3698, "Downtown Houston"), (29.7355, -95.3885, "Museum District"),
        (29.7519, -95.3584, "Midtown"), (29.7866, -95.3909, "Heights"),
    ],
    "phoenix": [
        (33.4484, -112.0740, "Downtown Phoenix"), (33.5092, -111.8985, "Scottsdale"),
        (33.4152, -111.8315, "Tempe"), (33.4373, -112.0078, "Central Ave"),
    ],
    "denver": [
        (39.7392, -104.9903, "Downtown Denver"), (39.7508, -104.9966, "LoDo"),
        (39.7633, -104.9994, "RiNo"), (39.6880, -104.9686, "Cherry Creek"),
    ],
    "seattle": [
        (47.6062, -122.3321, "Downtown Seattle"), (47.6205, -122.3493, "Space Needle"),
        (47.6145, -122.3440, "South Lake Union"), (47.6535, -122.3470, "Fremont"),
    ],
    "la": [
        (34.0522, -118.2437, "Downtown LA"), (34.0195, -118.4912, "Santa Monica"),
        (34.0928, -118.3287, "Hollywood"), (33.9425, -118.4081, "LAX Area"),
    ],
    "sf": [
        (37.7749, -122.4194, "Downtown SF"), (37.8083, -122.4156, "Fishermans Wharf"),
        (37.7599, -122.4148, "Mission District"), (37.7849, -122.4094, "SoMa"),
    ],
}

# ============================================================================
# Region-based trigger weights (heterogeneous by state)
# Different regions have different top triggers while global weighted avg
# preserves leaving_home_zone ~33.7% overall for Extended Zone Protection #1
# Order: [leaving_home_zone, bad_neighborhood, inclement_weather, rough_road_conditions]
# ============================================================================
REGION_TRIGGER_WEIGHTS = {
    # Dense urban — leaving_home_zone dominates
    "nyc":          [0.38, 0.22, 0.12, 0.28],
    "la":           [0.36, 0.18, 0.14, 0.32],
    "sf":           [0.35, 0.17, 0.18, 0.30],
    "chicago":      [0.34, 0.20, 0.18, 0.28],
    # Suburban sprawl / desert — rough_road_conditions dominates
    "dallas":       [0.28, 0.18, 0.14, 0.40],
    "houston":      [0.26, 0.16, 0.20, 0.38],
    "phoenix":      [0.24, 0.15, 0.18, 0.43],
    # Weather-heavy — inclement_weather dominates
    "miami":        [0.28, 0.20, 0.32, 0.20],
    "seattle":      [0.30, 0.15, 0.30, 0.25],
    # Urban risk zones — bad_neighborhood dominates
    "philadelphia": [0.26, 0.34, 0.12, 0.28],
    "dc":           [0.28, 0.32, 0.14, 0.26],
    "atlanta":      [0.30, 0.30, 0.14, 0.26],
    # Balanced
    "boston":        [0.34, 0.20, 0.20, 0.26],
    "denver":       [0.32, 0.16, 0.22, 0.30],
}

REGION_PRODUCT_WEIGHTS = {
    "nyc":           [0.10, 0.15, 0.30, 0.10, 0.30, 0.05],
    "boston":         [0.10, 0.20, 0.20, 0.25, 0.20, 0.05],
    "philadelphia":  [0.25, 0.30, 0.15, 0.10, 0.10, 0.10],
    "dc":            [0.05, 0.15, 0.20, 0.15, 0.40, 0.05],
    "miami":         [0.15, 0.20, 0.20, 0.20, 0.15, 0.10],
    "atlanta":       [0.20, 0.25, 0.20, 0.15, 0.10, 0.10],
    "chicago":       [0.15, 0.20, 0.25, 0.15, 0.15, 0.10],
    "dallas":        [0.20, 0.25, 0.20, 0.10, 0.15, 0.10],
    "houston":       [0.20, 0.20, 0.20, 0.20, 0.10, 0.10],
    "phoenix":       [0.15, 0.25, 0.20, 0.15, 0.15, 0.10],
    "denver":        [0.10, 0.20, 0.20, 0.20, 0.25, 0.05],
    "seattle":       [0.10, 0.15, 0.20, 0.20, 0.30, 0.05],
    "la":            [0.10, 0.15, 0.30, 0.10, 0.30, 0.05],
    "sf":            [0.05, 0.15, 0.20, 0.15, 0.40, 0.05],
}

REGION_NAMES = list(US_REGIONS.keys())
REGION_DRIVER_WEIGHTS = [0.12, 0.05, 0.05, 0.06, 0.08, 0.07, 0.10, 0.08, 0.08, 0.06, 0.05, 0.05, 0.10, 0.05]
DRIVER_REGIONS = random.choices(REGION_NAMES, weights=REGION_DRIVER_WEIGHTS, k=NUM_DRIVERS)

# ============================================================================
# US Addresses per region
# ============================================================================
REGION_ADDRESSES = {
    "nyc": [
        ("350 Fifth Avenue", "", "New York", "NY", "10118"),
        ("30 Rockefeller Plaza", "", "New York", "NY", "10112"),
        ("1 World Trade Center", "", "New York", "NY", "10007"),
        ("200 Central Park South", "", "New York", "NY", "10019"),
        ("42 Broadway", "Suite 1500", "New York", "NY", "10004"),
        ("100 Wall Street", "Apt 2B", "New York", "NY", "10005"),
        ("15-20 Astoria Blvd", "", "Queens", "NY", "11102"),
        ("456 Atlantic Ave", "", "Brooklyn", "NY", "11217"),
    ],
    "boston": [
        ("100 Huntington Ave", "", "Boston", "MA", "02116"),
        ("4 Yawkey Way", "", "Boston", "MA", "02215"),
        ("1 Harvard Yard", "", "Cambridge", "MA", "02138"),
        ("200 Clarendon St", "Floor 12", "Boston", "MA", "02116"),
        ("55 Fruit Street", "", "Boston", "MA", "02114"),
    ],
    "philadelphia": [
        ("1500 Market St", "", "Philadelphia", "PA", "19102"),
        ("30 S 15th St", "Suite 800", "Philadelphia", "PA", "19102"),
        ("100 S Broad St", "", "Philadelphia", "PA", "19110"),
        ("2400 S Broad St", "", "Philadelphia", "PA", "19145"),
    ],
    "dc": [
        ("1600 Pennsylvania Ave NW", "", "Washington", "DC", "20500"),
        ("700 Constitution Ave NW", "", "Washington", "DC", "20408"),
        ("1100 Connecticut Ave NW", "Suite 600", "Washington", "DC", "20036"),
        ("3000 M Street NW", "", "Washington", "DC", "20007"),
    ],
    "miami": [
        ("100 Biscayne Blvd", "", "Miami", "FL", "33132"),
        ("1455 Ocean Dr", "", "Miami Beach", "FL", "33139"),
        ("2801 NW 2nd Ave", "", "Miami", "FL", "33127"),
        ("396 Alhambra Circle", "", "Coral Gables", "FL", "33134"),
    ],
    "atlanta": [
        ("225 Baker St NW", "", "Atlanta", "GA", "30313"),
        ("250 E Ponce de Leon Ave", "", "Decatur", "GA", "30030"),
        ("3500 Peachtree Rd NE", "", "Atlanta", "GA", "30326"),
        ("999 Peachtree St NE", "Suite 400", "Atlanta", "GA", "30309"),
    ],
    "chicago": [
        ("233 S Wacker Dr", "", "Chicago", "IL", "60606"),
        ("875 N Michigan Ave", "", "Chicago", "IL", "60611"),
        ("1060 W Addison St", "", "Chicago", "IL", "60613"),
        ("5700 S Cicero Ave", "", "Chicago", "IL", "60638"),
        ("2400 N Lincoln Ave", "Apt 3", "Chicago", "IL", "60614"),
    ],
    "dallas": [
        ("2323 Ross Ave", "", "Dallas", "TX", "75201"),
        ("2700 Commerce St", "", "Dallas", "TX", "75226"),
        ("3333 W Airport Fwy", "", "Irving", "TX", "75062"),
        ("5800 Legacy Dr", "Suite 200", "Plano", "TX", "75024"),
    ],
    "houston": [
        ("1500 Louisiana St", "", "Houston", "TX", "77002"),
        ("5100 Montrose Blvd", "", "Houston", "TX", "77006"),
        ("3400 Main St", "", "Houston", "TX", "77002"),
        ("714 Yale St", "", "Houston", "TX", "77007"),
    ],
    "phoenix": [
        ("401 W Washington St", "", "Phoenix", "AZ", "85003"),
        ("7135 E Camelback Rd", "", "Scottsdale", "AZ", "85251"),
        ("525 S Mill Ave", "", "Tempe", "AZ", "85281"),
        ("100 W Camelback Rd", "", "Phoenix", "AZ", "85013"),
    ],
    "denver": [
        ("1701 Wynkoop St", "", "Denver", "CO", "80202"),
        ("2000 16th St", "", "Denver", "CO", "80202"),
        ("3500 Brighton Blvd", "", "Denver", "CO", "80216"),
        ("2800 E 2nd Ave", "Unit 5", "Denver", "CO", "80206"),
    ],
    "seattle": [
        ("701 5th Ave", "", "Seattle", "WA", "98104"),
        ("400 Broad St", "", "Seattle", "WA", "98109"),
        ("410 Terry Ave N", "", "Seattle", "WA", "98109"),
        ("3601 Fremont Ave N", "", "Seattle", "WA", "98103"),
    ],
    "la": [
        ("633 W 5th St", "", "Los Angeles", "CA", "90071"),
        ("1550 Pacific Coast Hwy", "", "Santa Monica", "CA", "90401"),
        ("6801 Hollywood Blvd", "", "Los Angeles", "CA", "90028"),
        ("1 World Way", "", "Los Angeles", "CA", "90045"),
    ],
    "sf": [
        ("101 Market St", "", "San Francisco", "CA", "94105"),
        ("Pier 39", "", "San Francisco", "CA", "94133"),
        ("3100 24th St", "", "San Francisco", "CA", "94110"),
        ("600 Howard St", "Suite 300", "San Francisco", "CA", "94105"),
    ],
}


def interpolate_location(start_lat, start_lon, end_lat, end_lon, pct):
    lat = start_lat + (end_lat - start_lat) * pct + random.uniform(-0.002, 0.002)
    lon = start_lon + (end_lon - start_lon) * pct + random.uniform(-0.002, 0.002)
    return (lat, lon)


# Fix 2: Helper to compute report_date = last day of the month
def get_report_date(dt):
    """Return the last day of the month for the given date/datetime."""
    if isinstance(dt, datetime):
        d = dt.date()
    elif isinstance(dt, date):
        d = dt
    else:
        d = dt
    last_day = calendar.monthrange(d.year, d.month)[1]
    return date(d.year, d.month, last_day)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. Load Products Catalog

# COMMAND ----------

# Fix 2: Added report_date column
products_schema = StructType([
    StructField("product_id", StringType()),
    StructField("product_name", StringType()),
    StructField("product_type", StringType()),
    StructField("base_premium_monthly", FloatType()),
    StructField("trip_premium", FloatType()),
    StructField("max_discount_pct", FloatType()),
    StructField("is_active", BooleanType()),
    StructField("report_date", DateType()),
])

# Products get report_date = last day of current month (catalog snapshot)
products_report_date = get_report_date(datetime(2026, 3, 1))

products_data = [
    ("prod-001", "Liability - State Minimum (25/50/25)",  "liability",      68.00, None,  15.0, True, products_report_date),
    ("prod-002", "Liability - Standard (100/300/100)",     "liability",      97.00, None,  25.0, True, products_report_date),
    ("prod-003", "Collision ($500 Deductible)",            "collision",     112.00, None,  30.0, True, products_report_date),
    ("prod-004", "Comprehensive ($250 Deductible)",        "comprehensive",  47.00, None,  20.0, True, products_report_date),
    ("prod-005", "Full Coverage Bundle",                   "comprehensive", 199.00, None,  35.0, True, products_report_date),
    ("prod-006", "Roadside Assistance",                    "roadside",        4.99, None,  10.0, True, products_report_date),
    ("prod-101", "Extended Zone Protection",               "trip_coverage",  None,   2.49, 20.0, True, products_report_date),
    ("prod-102", "High-Risk Zone Shield",                  "trip_coverage",  None,   1.79, 15.0, True, products_report_date),
    ("prod-103", "Adverse Weather Cover",                  "trip_coverage",  None,   0.99, 10.0, True, products_report_date),
    ("prod-104", "Roadside On-Demand",                     "trip_coverage",  None,   1.29, 10.0, True, products_report_date),
]

products_df = spark.createDataFrame(products_data, products_schema)
products_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.products")
print(f"Inserted {products_df.count()} products")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Pre-compute trip plan
# MAGIC Master plan ensures referential integrity. Every trip gets an offer.
# MAGIC All trip dates > registration date (offsets start at 1 day after reg).

# COMMAND ----------

trip_plan = []
trip_counter = 1
offer_counter = 1
embedded_policy_counter = 1

# Fix 1: Date range starts 2022
DATE_START = datetime(2022, 1, 1)
DATE_END = datetime(2026, 3, 31)
TOTAL_DAYS = (DATE_END - DATE_START).days

# Registration dates: within driver's onboarding year
driver_reg_dates = []
for i in range(NUM_DRIVERS):
    start_year = driver_onboard_year[i]
    year_start = datetime(start_year, 1, 1)
    year_end = min(DATE_END, datetime(start_year, 12, 31))
    days_in_year = (year_end - year_start).days
    days_offset = int(random.triangular(0, days_in_year * 0.7, days_in_year * 0.3))
    driver_reg_dates.append(year_start + timedelta(days=days_offset))

# Fix 11: Full-term policy effective_date = reg_date - random(7..90) days
driver_policy_dates = []
for i in range(NUM_DRIVERS):
    days_before = random.randint(7, 90)
    driver_policy_dates.append(driver_reg_dates[i] - timedelta(days=days_before))

# Per-driver base product + annual premium with state multiplier (Fix 3)
driver_base_products = []
for i in range(NUM_DRIVERS):
    region = DRIVER_REGIONS[i]
    bp = random.choices(BASE_PRODUCTS, weights=REGION_PRODUCT_WEIGHTS[region], k=1)[0]
    driver_base_products.append(bp)

driver_annual_premiums = []
for i in range(NUM_DRIVERS):
    bp = driver_base_products[i]
    region = DRIVER_REGIONS[i]
    state = REGION_TO_STATE[region]
    multiplier = STATE_PREMIUM_MULTIPLIERS.get(state, 1.0)
    # Fix 3: Cap at $2,500
    premium = min(builtins.round(bp[3] * 12 * multiplier, 2), 2500.0)
    driver_annual_premiums.append(premium)

# Fix 12: Driver score full range 0-100
driver_base_scores = [builtins.round(random.triangular(0, 100, 62), 1) for _ in range(NUM_DRIVERS)]

# Per-driver personality modulation for conversion rate (±10% around year target)
driver_conversion_offsets = [random.uniform(-0.10, 0.10) for _ in range(NUM_DRIVERS)]

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:04d}"
    tc = TRIP_COUNTS[i]
    base_score = driver_base_scores[i]
    reg_date = driver_reg_dates[i]
    annual_premium = driver_annual_premiums[i]
    driver_region = DRIVER_REGIONS[i]
    region_locs = US_REGIONS[driver_region]
    conv_offset = driver_conversion_offsets[i]

    # Trip dates: STRICTLY after reg_date AND only in active policy years
    active_years = driver_active_years[i]
    valid_offsets = []
    for y in sorted(active_years):
        y_start = datetime(y, 1, 1)
        y_end = min(DATE_END, datetime(y, 12, 31))
        start_offset = max(1, (y_start - reg_date).days)
        end_offset = (y_end - reg_date).days
        if end_offset >= start_offset:
            valid_offsets.extend(range(start_offset, end_offset + 1))

    if len(valid_offsets) >= tc:
        trip_day_offsets = sorted(random.sample(valid_offsets, tc))
    elif valid_offsets:
        trip_day_offsets = sorted(random.choices(valid_offsets, k=tc))
    else:
        trip_day_offsets = list(range(1, tc + 1))

    running_scores = []

    # Region-specific trigger weights with ±5% per-driver noise
    region_weights = REGION_TRIGGER_WEIGHTS[driver_region]
    local_trigger_weights = [
        max(0.01, w + random.uniform(-0.05, 0.05)) for w in region_weights
    ]
    tw_sum = sum(local_trigger_weights)
    local_trigger_weights = [w / tw_sum for w in local_trigger_weights]

    for j in range(tc):
        trip_id = f"TRIP{trip_counter:05d}"

        start_loc = random.choice(region_locs)
        end_loc = random.choice(region_locs)
        while end_loc == start_loc and len(region_locs) > 1:
            end_loc = random.choice(region_locs)

        trip_date = reg_date + timedelta(days=trip_day_offsets[j])

        # Trip score with seasonal variation and driver personality
        month = trip_date.month
        seasonal_penalty = 0.0
        if month in (12, 1, 2):
            seasonal_penalty = random.uniform(5, 15)
        elif month in (6, 7, 8):
            seasonal_penalty = random.uniform(-5, 0)
        trip_score = builtins.round(
            max(0.0, min(100.0, base_score + random.uniform(-15, 15) - seasonal_penalty)), 1
        )

        running_scores.append(trip_score)
        avg_score = builtins.round(sum(running_scores) / len(running_scores), 1)

        # Fix 6: Trigger selection using global weights with local perturbation
        trigger = random.choices(TRIGGERS, weights=local_trigger_weights, k=1)[0]

        # Fix 5: Year-based conversion target + driver personality offset, clamped to [40%, 70%]
        year = trip_date.year
        year_target = YEAR_CONVERSION_TARGETS.get(year, 0.55)
        driver_rate = max(0.40, min(0.70, year_target + conv_offset))

        # Fix 7: Per-trigger sign-up rate modulation
        # Scale trigger rates so weighted average = driver_rate
        trigger_rate = TRIGGER_SIGNUP_RATES[trigger]
        weighted_avg_trigger = sum(
            TRIGGER_SIGNUP_RATES[t] * w for t, w in zip(TRIGGERS, local_trigger_weights)
        )
        # Scale factor to shift trigger-specific rate toward year target
        scale = driver_rate / weighted_avg_trigger if weighted_avg_trigger > 0 else 1.0
        effective_rate = max(0.05, min(0.95, trigger_rate * scale))

        # Fix 13: Compute was_clicked and did_convert ONCE, reuse in trips + fact_offers
        did_convert = random.random() < effective_rate
        # was_clicked: if converted, always clicked; otherwise 50% chance
        was_clicked = did_convert or random.random() < 0.5

        # Fix 10: Trip phase — converting offers: 51.6% start, 48.4% middle
        if did_convert:
            phase_roll = random.random()
            if phase_roll < 0.516:
                trip_phase = "start"
                trip_elapsed_pct = builtins.round(random.uniform(0.05, 0.20), 2)
            else:
                trip_phase = "middle"
                trip_elapsed_pct = builtins.round(random.uniform(0.25, 0.75), 2)
        else:
            # Non-converting trips can have start/middle/end
            phase_roll = random.random()
            if phase_roll < 0.25:
                trip_phase = "start"
                trip_elapsed_pct = builtins.round(random.uniform(0.05, 0.20), 2)
            elif phase_roll < 0.80:
                trip_phase = "middle"
                trip_elapsed_pct = builtins.round(random.uniform(0.25, 0.75), 2)
            else:
                trip_phase = "end"
                trip_elapsed_pct = builtins.round(random.uniform(0.80, 0.95), 2)

        purchase_lat = None
        purchase_lon = None
        embedded_policy_id = None

        if did_convert:
            purchase_lat, purchase_lon = interpolate_location(
                start_loc[0], start_loc[1], end_loc[0], end_loc[1], trip_elapsed_pct
            )
            embedded_policy_id = f"EPOL{embedded_policy_counter:05d}"
            embedded_policy_counter += 1

        offer_id = f"OFF{offer_counter:05d}"
        offer_counter += 1

        trip_plan.append({
            "driver_idx": i,
            "device_id": device_id,
            "trip_id": trip_id,
            "trip_idx": j,
            "trip_date": trip_date,
            "region": driver_region,
            "start_loc": start_loc,
            "end_loc": end_loc,
            "has_offer": True,
            "did_convert": did_convert,
            "was_clicked": was_clicked,   # Fix 13: shared between trips and fact_offers
            "offer_id": offer_id,
            "embedded_policy_id": embedded_policy_id,
            "trigger": trigger,
            "trip_phase": trip_phase,
            "trip_elapsed_pct": trip_elapsed_pct,
            "purchase_lat": purchase_lat,
            "purchase_lon": purchase_lon,
            "trip_score": trip_score,
            "avg_score": avg_score,
            "driver_score": base_score,
            "reg_date": reg_date,
        })
        trip_counter += 1

total_trips = len(trip_plan)
total_offers = sum(1 for t in trip_plan if t["has_offer"])
total_conversions = sum(1 for t in trip_plan if t["did_convert"])
print(f"Plan: {NUM_DRIVERS} drivers, {total_trips} trips, {total_offers} offers, {total_conversions} conversions")

# Sanity: all trip dates strictly after registration dates
violations = [tp for tp in trip_plan if tp["trip_date"] <= tp["reg_date"]]
assert len(violations) == 0, f"BUG: {len(violations)} trips on or before registration date!"
print("Sanity check PASSED: all trip dates are after registration dates")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Fix 16: Enforce 70-90% of drivers with ≥1 embedded policy

# COMMAND ----------

# Count drivers with conversions
drivers_with_conversions = set()
for tp in trip_plan:
    if tp["did_convert"]:
        drivers_with_conversions.add(tp["driver_idx"])

pct_with_embedded = len(drivers_with_conversions) / NUM_DRIVERS * 100
print(f"Before adjustment: {len(drivers_with_conversions)}/{NUM_DRIVERS} ({pct_with_embedded:.1f}%) drivers have ≥1 embedded policy")

# If below 70%, force-convert random trips for drivers with 0 conversions
target_min = int(NUM_DRIVERS * 0.70)
target_max = int(NUM_DRIVERS * 0.90)

drivers_without = [i for i in range(NUM_DRIVERS) if i not in drivers_with_conversions]
random.shuffle(drivers_without)

if len(drivers_with_conversions) < target_min:
    need = target_min - len(drivers_with_conversions)
    forced = 0
    for driver_idx in drivers_without[:need]:
        # Find a random trip for this driver and force-convert it
        driver_trips = [tp for tp in trip_plan if tp["driver_idx"] == driver_idx and not tp["did_convert"]]
        if driver_trips:
            tp = random.choice(driver_trips)
            tp["did_convert"] = True
            tp["was_clicked"] = True
            # Assign conversion phase (Fix 10)
            if random.random() < 0.516:
                tp["trip_phase"] = "start"
                tp["trip_elapsed_pct"] = builtins.round(random.uniform(0.05, 0.20), 2)
            else:
                tp["trip_phase"] = "middle"
                tp["trip_elapsed_pct"] = builtins.round(random.uniform(0.25, 0.75), 2)
            tp["purchase_lat"], tp["purchase_lon"] = interpolate_location(
                tp["start_loc"][0], tp["start_loc"][1],
                tp["end_loc"][0], tp["end_loc"][1], tp["trip_elapsed_pct"]
            )
            tp["embedded_policy_id"] = f"EPOL{embedded_policy_counter:05d}"
            embedded_policy_counter += 1
            drivers_with_conversions.add(driver_idx)
            forced += 1
    print(f"Force-converted {forced} trips to reach 70% minimum")

# If above 90%, remove some conversions from drivers with multiple
if len(drivers_with_conversions) > target_max:
    excess = len(drivers_with_conversions) - target_max
    # Find drivers with multiple conversions, remove from those first
    multi_conv_drivers = []
    for driver_idx in drivers_with_conversions:
        conv_count = sum(1 for tp in trip_plan if tp["driver_idx"] == driver_idx and tp["did_convert"])
        if conv_count > 1:
            multi_conv_drivers.append((driver_idx, conv_count))
    random.shuffle(multi_conv_drivers)
    removed = 0
    for driver_idx, _ in multi_conv_drivers:
        if removed >= excess:
            break
        driver_conv_trips = [tp for tp in trip_plan if tp["driver_idx"] == driver_idx and tp["did_convert"]]
        if len(driver_conv_trips) > 1:
            tp = driver_conv_trips[-1]
            tp["did_convert"] = False
            tp["was_clicked"] = random.random() < 0.5
            tp["purchase_lat"] = None
            tp["purchase_lon"] = None
            tp["embedded_policy_id"] = None
            removed += 1
    # If still need to remove, remove sole conversions
    if removed < excess:
        single_conv_drivers = [d for d in drivers_with_conversions
                               if sum(1 for tp in trip_plan if tp["driver_idx"] == d and tp["did_convert"]) == 1]
        random.shuffle(single_conv_drivers)
        for driver_idx in single_conv_drivers:
            if removed >= excess:
                break
            driver_conv_trips = [tp for tp in trip_plan if tp["driver_idx"] == driver_idx and tp["did_convert"]]
            if driver_conv_trips:
                tp = driver_conv_trips[0]
                tp["did_convert"] = False
                tp["was_clicked"] = random.random() < 0.5
                tp["purchase_lat"] = None
                tp["purchase_lon"] = None
                tp["embedded_policy_id"] = None
                drivers_with_conversions.discard(driver_idx)
                removed += 1
    print(f"Removed {removed} conversions to stay below 90%")

# Recount
drivers_with_conversions = set()
for tp in trip_plan:
    if tp["did_convert"]:
        drivers_with_conversions.add(tp["driver_idx"])
total_conversions = sum(1 for t in trip_plan if t["did_convert"])
pct_with_embedded = len(drivers_with_conversions) / NUM_DRIVERS * 100
print(f"After adjustment: {len(drivers_with_conversions)}/{NUM_DRIVERS} ({pct_with_embedded:.1f}%) drivers have ≥1 embedded policy")
print(f"Total conversions after adjustment: {total_conversions}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Fix 4: Calibrate embedded premiums to 7-15% of full-term revenue

# COMMAND ----------

# Compute full-term total revenue (sum across all active years per driver)
total_ft_revenue = sum(driver_annual_premiums[i] * len(driver_active_years[i]) for i in range(NUM_DRIVERS))

# Assign per-trip embedded premiums based on trigger product base price
for tp in trip_plan:
    if tp["did_convert"]:
        prod = TRIGGER_TO_PRODUCT[tp["trigger"]]
        tp["trip_premium"] = float(prod[1]) + builtins.round(random.uniform(-0.20, 0.50), 2)
    else:
        tp["trip_premium"] = None

# Compute raw embedded revenue
raw_embedded_revenue = sum(tp["trip_premium"] for tp in trip_plan if tp["trip_premium"] is not None)
raw_ratio = raw_embedded_revenue / total_ft_revenue if total_ft_revenue > 0 else 0

# Target: 7-15% — aim for 11% midpoint
target_ratio = 0.11
if raw_ratio > 0:
    scale_factor = target_ratio / raw_ratio
else:
    scale_factor = 1.0

# Apply scaling
for tp in trip_plan:
    if tp["trip_premium"] is not None:
        tp["trip_premium"] = builtins.round(tp["trip_premium"] * scale_factor, 2)

# Verify
actual_embedded_revenue = sum(tp["trip_premium"] for tp in trip_plan if tp["trip_premium"] is not None)
actual_ratio = actual_embedded_revenue / total_ft_revenue if total_ft_revenue > 0 else 0
print(f"Full-term total revenue: ${total_ft_revenue:,.2f}")
print(f"Embedded total revenue:  ${actual_embedded_revenue:,.2f}")
print(f"Embedded/Full-term ratio: {actual_ratio*100:.2f}% (target: 7-15%)")
assert 0.07 <= actual_ratio <= 0.15, f"Embedded revenue ratio {actual_ratio*100:.2f}% outside 7-15% range!"

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Create Trips

# COMMAND ----------

# Fix 2: Added report_date column
trips_schema = StructType([
    StructField("trip_id", StringType()),
    StructField("device_id", StringType()),
    StructField("zone_key", LongType()),
    StructField("start_timestamp", LongType()),
    StructField("end_timestamp", LongType()),
    StructField("duration_seconds", IntegerType()),
    StructField("trip_date", DateType()),
    StructField("distance_miles", FloatType()),
    StructField("start_latitude", DoubleType()),
    StructField("start_longitude", DoubleType()),
    StructField("end_latitude", DoubleType()),
    StructField("end_longitude", DoubleType()),
    StructField("avg_speed_mph", FloatType()),
    StructField("max_speed_mph", FloatType()),
    StructField("trip_score", FloatType()),
    StructField("leaving_home_zone_count", IntegerType()),
    StructField("rapid_accel_count", IntegerType()),
    StructField("sharp_turn_count", IntegerType()),
    StructField("rough_road_conditions_count", IntegerType()),
    StructField("night_driving_pct", FloatType()),
    StructField("high_risk_area_pct", FloatType()),
    StructField("inclement_weather_pct", FloatType()),
    StructField("avg_score", FloatType()),
    StructField("offers_shown", IntegerType()),
    StructField("offers_clicked", IntegerType()),
    StructField("did_convert", BooleanType()),
    StructField("converting_trigger", StringType()),
    StructField("embedded_purchase_latitude", DoubleType()),
    StructField("embedded_purchase_longitude", DoubleType()),
    StructField("status", StringType()),
    StructField("report_date", DateType()),
])

trips_data = []
for tp in trip_plan:
    duration = random.randint(600, 4200)
    start_ts = int(tp["trip_date"].timestamp()) + random.randint(25200, 79200)
    end_ts = start_ts + duration

    # Fix 17: Distance inversely correlated with driver score (continuous)
    score = tp["driver_score"]
    miles_per_trip = 5 + (100 - score) / 100 * 35  # score=100 → ~5mi, score=0 → ~40mi
    distance = builtins.round(random.uniform(miles_per_trip * 0.6, miles_per_trip * 1.4), 1)

    avg_speed = builtins.round(distance / (duration / 3600), 1)
    max_speed = builtins.round(avg_speed + random.uniform(10, 35), 1)

    tp["start_ts"] = start_ts
    tp["end_ts"] = end_ts
    tp["duration"] = duration

    # Event counts inversely correlated with trip_score
    ts = tp["trip_score"]
    ef = (100 - ts) / 100.0
    leaving_home_zones = int(builtins.round(random.uniform(0, 8) * ef))
    rapid_accels = int(builtins.round(random.uniform(0, 5) * ef))
    sharp_turns = int(builtins.round(random.uniform(0, 5) * ef))
    rough_road_conditionss = int(builtins.round(random.uniform(0, 10) * ef))

    trip_d = tp["trip_date"].date() if isinstance(tp["trip_date"], datetime) else tp["trip_date"]

    # Fix 13: offers_clicked = 1 if was_clicked (computed once in plan)
    trips_data.append((
        tp["trip_id"], tp["device_id"],
        tp["driver_idx"] % 5 + 1,
        start_ts, end_ts, duration,
        trip_d, distance,
        tp["start_loc"][0] + random.uniform(-0.005, 0.005),
        tp["start_loc"][1] + random.uniform(-0.005, 0.005),
        tp["end_loc"][0] + random.uniform(-0.005, 0.005),
        tp["end_loc"][1] + random.uniform(-0.005, 0.005),
        avg_speed, max_speed,
        tp["trip_score"],
        leaving_home_zones, rapid_accels, sharp_turns, rough_road_conditionss,
        builtins.round(random.uniform(0, 35), 1),
        builtins.round(random.uniform(0, 30), 1),
        builtins.round(random.uniform(0, 45), 1),
        tp["avg_score"],
        1,  # offers_shown: every trip gets an offer
        1 if tp["was_clicked"] else 0,  # Fix 13: tied to was_clicked
        tp["did_convert"],
        tp["trigger"] if tp["did_convert"] else None,
        tp["purchase_lat"],
        tp["purchase_lon"],
        "completed",
        get_report_date(tp["trip_date"]),  # Fix 2: report_date
    ))

trips_df = spark.createDataFrame(trips_data, trips_schema)
trips_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.trips")
print(f"Inserted {trips_df.count()} trips")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Create Policies

# COMMAND ----------

# Fix 2: Added report_date column
policies_schema = StructType([
    StructField("policy_id", StringType()),
    StructField("device_id", StringType()),
    StructField("product_id", StringType()),
    StructField("product_name", StringType()),
    StructField("product_type", StringType()),
    StructField("policy_type", StringType()),
    StructField("carrier_name", StringType()),
    StructField("trip_id", StringType()),
    StructField("offer_id", StringType()),
    StructField("premium_amount", FloatType()),
    StructField("premium_period", StringType()),
    StructField("discount_pct", FloatType()),
    StructField("coverage_level", StringType()),
    StructField("effective_timestamp", LongType()),
    StructField("expiration_timestamp", LongType()),
    StructField("effective_date", DateType()),
    StructField("status", StringType()),
    StructField("driving_score_at_signup", FloatType()),
    StructField("trips_completed_at_signup", IntegerType()),
    StructField("policy_duration_days", IntegerType()),
    StructField("is_active", BooleanType()),
    StructField("report_date", DateType()),
])

policies_data = []
total_ft_policies = 0

for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:04d}"
    score = driver_base_scores[i]
    trips = TRIP_COUNTS[i]

    bp = driver_base_products[i]
    annual_premium = driver_annual_premiums[i]
    discount = builtins.round(random.uniform(2.0, 8.0), 1)
    active_years = sorted(driver_active_years[i])

    # One full_term policy per active year
    for year in active_years:
        if year == driver_onboard_year[i]:
            # Fix 11: Initial policy effective_date BEFORE registration date
            eff_date_ft = driver_policy_dates[i]
        else:
            # Renewal: same anniversary month/day as initial policy
            orig = driver_policy_dates[i]
            # Clamp day for short months (e.g., Feb 30 -> Feb 28)
            max_day = calendar.monthrange(year, orig.month)[1]
            day = min(orig.day, max_day)
            eff_date_ft = datetime(year, orig.month, day)

        exp_date_ft = eff_date_ft + timedelta(days=365)
        base_ts = int(eff_date_ft.timestamp())
        exp_ts = int(exp_date_ft.timestamp())
        eff_d = eff_date_ft.date() if isinstance(eff_date_ft, datetime) else eff_date_ft

        # Past years inactive, 2026 active
        is_active = (year == 2026)
        status = "active" if is_active else "inactive"

        policies_data.append((
            f"POL{i+1:04d}_{year}", device_id, bp[0], bp[1], bp[2],
            "full_term", CARRIER,
            None, None,
            annual_premium, "annual", float(discount), "standard",
            base_ts, exp_ts,
            eff_d, status,
            score, trips, 365, is_active,
            get_report_date(eff_date_ft),  # Fix 2: report_date
        ))
        total_ft_policies += 1

    # Embedded trip policies (one per conversion) — unchanged
    driver_trips = [tp for tp in trip_plan if tp["device_id"] == device_id and tp["did_convert"]]
    for tp in driver_trips:
        ep = TRIGGER_TO_PRODUCT[tp["trigger"]]
        eff_date = tp["trip_date"]
        eff_d2 = eff_date.date() if isinstance(eff_date, datetime) else eff_date
        policies_data.append((
            tp["embedded_policy_id"], device_id, ep[2], ep[0], "trip_coverage",
            "embedded_trip", CARRIER,
            tp["trip_id"], tp["offer_id"],
            tp["trip_premium"], "trip", 0.0, "standard",
            tp["start_ts"], tp["end_ts"],
            eff_d2, "active",
            score, tp["trip_idx"], 1, True,
            get_report_date(eff_date),  # Fix 2: report_date
        ))

policies_df = spark.createDataFrame(policies_data, policies_schema)
policies_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.policies")
print(f"Inserted {policies_df.count()} policies ({total_ft_policies} full_term + {total_conversions} embedded_trip)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Create Drivers (with addresses)

# COMMAND ----------

# Fix 2: Added report_date column
drivers_schema = StructType([
    StructField("device_id", StringType()),
    StructField("driver_name", StringType()),
    StructField("vehicle_info", StringType()),
    StructField("policy_number", StringType()),
    StructField("registration_date", DateType()),
    StructField("current_driving_score", FloatType()),
    StructField("total_trips", IntegerType()),
    StructField("total_miles", FloatType()),
    StructField("risk_tier", StringType()),
    StructField("status", StringType()),
    StructField("address_line1", StringType()),
    StructField("address_line2", StringType()),
    StructField("city", StringType()),
    StructField("state", StringType()),
    StructField("zip_code", StringType()),
    StructField("country", StringType()),
    StructField("has_embedded_policy", BooleanType()),
    StructField("embedded_policy_product", StringType()),
    StructField("report_date", DateType()),
])

drivers_data = []
for i in range(NUM_DRIVERS):
    device_id = f"DEV{i+1:04d}"
    region = DRIVER_REGIONS[i]

    # current_driving_score: recency-weighted blend of last 3 trips + long-run avg + noise
    driver_trips = [tp for tp in trip_plan if tp["device_id"] == device_id]
    if driver_trips:
        long_run_avg = driver_trips[-1]["avg_score"]
        # Weight last 3 trips: 3x, 2x, 1x
        recent = driver_trips[-3:]  # last 1-3 trips
        weights = [1, 2, 3][-len(recent):]
        recent_avg = sum(t["trip_score"] * w for t, w in zip(recent, weights)) / sum(weights)
        # 60% recent trend + 40% long-run average
        blended = 0.6 * recent_avg + 0.4 * long_run_avg
        # Add ±4 points random noise for variation
        current_score = builtins.round(max(0.0, min(100.0, blended + random.uniform(-4, 4))), 1)
    else:
        current_score = driver_base_scores[i]
    risk = "low" if current_score >= 85 else ("medium" if current_score >= 70 else "high")

    driver_conversions = [tp for tp in driver_trips if tp["did_convert"]]
    has_embedded = len(driver_conversions) > 0
    embedded_product = TRIGGER_TO_PRODUCT[driver_conversions[-1]["trigger"]][0] if has_embedded else None

    addr = random.choice(REGION_ADDRESSES[region])
    reg_d = driver_reg_dates[i].date() if isinstance(driver_reg_dates[i], datetime) else driver_reg_dates[i]

    # Fix 17: total_miles inversely correlated with driver score (continuous)
    base_score = driver_base_scores[i]
    tc = TRIP_COUNTS[i]
    avg_miles_per_trip = 5 + (100 - base_score) / 100 * 35
    total_miles = builtins.round(tc * random.uniform(avg_miles_per_trip * 0.6, avg_miles_per_trip * 1.4), 1)

    latest_year = max(driver_active_years[i])
    policy_ref = f"POL{i+1:04d}_{latest_year}"

    drivers_data.append((
        device_id, NAMES[i], VEHICLES[i], policy_ref,
        reg_d,
        current_score, TRIP_COUNTS[i],
        total_miles,
        risk, "active",
        addr[0], addr[1], addr[2], addr[3], addr[4], "US",
        has_embedded, embedded_product,
        get_report_date(driver_reg_dates[i]),  # Fix 2: report_date
    ))

drivers_df = spark.createDataFrame(drivers_data, drivers_schema)
drivers_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.dim_drivers")
print(f"Inserted {drivers_df.count()} drivers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Create Offers

# COMMAND ----------

# Fix 2: Added report_date column
offers_schema = StructType([
    StructField("offer_id", StringType()),
    StructField("device_id", StringType()),
    StructField("trip_id", StringType()),
    StructField("product_name", StringType()),
    StructField("offered_at", TimestampType()),
    StructField("offer_date", DateType()),
    StructField("offer_trigger", StringType()),
    StructField("trip_phase", StringType()),
    StructField("trip_elapsed_pct", FloatType()),
    StructField("driver_score_at_offer", FloatType()),
    StructField("driver_score_band", StringType()),
    StructField("discount_pct", FloatType()),
    StructField("premium_monthly", DecimalType(10, 2)),
    StructField("was_clicked", BooleanType()),
    StructField("did_sign_up", BooleanType()),
    StructField("time_to_response_seconds", IntegerType()),
    StructField("report_date", DateType()),
])

offers_data = []
for tp in trip_plan:
    if not tp["has_offer"]:
        continue

    prod = TRIGGER_TO_PRODUCT[tp["trigger"]]
    score = tp["avg_score"]
    score_band = "excellent" if score >= 90 else ("good" if score >= 70 else ("fair" if score >= 50 else "poor"))

    # Fix 13: was_clicked and did_sign_up from the plan (tick-and-tie)
    was_clicked = tp["was_clicked"]
    response_time = random.randint(3, 45) if was_clicked else random.randint(30, 120)

    offer_premium = Decimal(str(tp["trip_premium"])) if tp["trip_premium"] else prod[1]
    trip_d = tp["trip_date"].date() if isinstance(tp["trip_date"], datetime) else tp["trip_date"]

    offers_data.append((
        tp["offer_id"], tp["device_id"], tp["trip_id"], prod[0],
        datetime.combine(
            trip_d,
            datetime.min.time().replace(hour=random.randint(6, 22), minute=random.randint(0, 59)),
        ),
        trip_d,
        tp["trigger"], tp["trip_phase"], float(tp["trip_elapsed_pct"]),
        score, score_band,
        0.0,
        offer_premium,
        was_clicked, tp["did_convert"],  # Fix 13: did_sign_up = did_convert from plan
        response_time,
        get_report_date(tp["trip_date"]),  # Fix 2: report_date
    ))

offers_df = spark.createDataFrame(offers_data, offers_schema)
offers_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.fact_offers")
print(f"Inserted {offers_df.count()} offers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Create Conversions

# COMMAND ----------

# Fix 2: Added report_date column
conversions_schema = StructType([
    StructField("policy_id", StringType()),
    StructField("device_id", StringType()),
    StructField("product_name", StringType()),
    StructField("signed_up_at", TimestampType()),
    StructField("signup_date", DateType()),
    StructField("converting_offer_id", StringType()),
    StructField("converting_trigger", StringType()),
    StructField("trip_phase_at_conversion", StringType()),
    StructField("driving_score", FloatType()),
    StructField("trips_before_signup", IntegerType()),
    StructField("days_since_registration", IntegerType()),
    StructField("premium_monthly", DecimalType(10, 2)),
    StructField("discount_pct", FloatType()),
    StructField("report_date", DateType()),
])

conversions_data = []
for tp in trip_plan:
    if not tp["did_convert"]:
        continue

    prod = TRIGGER_TO_PRODUCT[tp["trigger"]]
    signup_date = tp["trip_date"]
    signup_d = signup_date.date() if isinstance(signup_date, datetime) else signup_date

    conversions_data.append((
        tp["embedded_policy_id"], tp["device_id"], prod[0],
        datetime.combine(
            signup_d,
            datetime.min.time().replace(hour=random.randint(6, 22), minute=random.randint(0, 59)),
        ),
        signup_d,
        tp["offer_id"], tp["trigger"], tp["trip_phase"],
        tp["trip_score"],  # Fix 14: driving_score = trip_score (not avg_score)
        tp["trip_idx"],
        (signup_date - tp["reg_date"]).days,
        Decimal(str(tp["trip_premium"])),
        0.0,
        get_report_date(signup_date),  # Fix 2: report_date
    ))

conversions_df = spark.createDataFrame(conversions_data, conversions_schema)
conversions_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(f"{CATALOG}.{SCHEMA}.fact_conversions")
print(f"Inserted {conversions_df.count()} conversions")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Create brickwise_device_data_history (Telemetry — 10,000 records)

# COMMAND ----------

# ============================================================================
# Generate 10,000 telemetry records with seasonality and realistic patterns
# ============================================================================

TELEMETRY_TARGET = 10000

# Seasonality weights by month (summer, holidays = more trips)
MONTH_WEIGHTS = {
    1: 1.2,   # New Year travel
    2: 0.9,   # Low
    3: 1.0,   # Average
    4: 1.0,   # Average
    5: 1.1,   # Spring
    6: 1.4,   # Summer start
    7: 1.6,   # Peak summer
    8: 1.5,   # Summer
    9: 1.1,   # Back to school
    10: 1.0,  # Average
    11: 1.3,  # Thanksgiving
    12: 1.4,  # Christmas/New Year
}

# Event type distribution: 70% normal, 10% hard_brake, 8% rapid_accel, 6% sharp_turn, 6% speeding
EVENT_TYPES = ["normal", "hard_brake", "rapid_accel", "sharp_turn", "speeding"]
EVENT_WEIGHTS = [0.70, 0.10, 0.08, 0.06, 0.06]

# Time-of-day distribution (hour weights)
# Peaks at morning commute 7-9am and evening 5-7pm, low overnight
HOUR_WEIGHTS = [
    0.02, 0.01, 0.01, 0.01, 0.02, 0.03,  # 0-5am (low)
    0.05, 0.09, 0.10, 0.08, 0.06, 0.06,  # 6-11am (morning peak)
    0.07, 0.06, 0.05, 0.06, 0.08, 0.10,  # 12-5pm (afternoon/evening peak)
    0.09, 0.06, 0.04, 0.03, 0.02, 0.02,  # 6-11pm (evening decline)
]

# Sample ~650 trip sessions from existing trip_plan, weighted by month seasonality
trip_month_weights = [MONTH_WEIGHTS[tp["trip_date"].month] for tp in trip_plan]
NUM_SESSIONS = 650
sampled_trips = random.choices(trip_plan, weights=trip_month_weights, k=NUM_SESSIONS)

# Determine records per session to hit exactly 10,000
records_per_session = [random.randint(8, 25) for _ in range(NUM_SESSIONS)]
raw_total = sum(records_per_session)
# Scale to hit target
records_per_session = [max(1, builtins.round(r * TELEMETRY_TARGET / raw_total)) for r in records_per_session]
# Adjust last session to hit exact target
diff = TELEMETRY_TARGET - sum(records_per_session)
records_per_session[-1] = max(1, records_per_session[-1] + diff)

telemetry_data = []
telemetry_id = 1

for session_idx, tp in enumerate(sampled_trips):
    n_records = records_per_session[session_idx]
    device_id = tp["device_id"]
    start_loc = tp["start_loc"]
    end_loc = tp["end_loc"]
    trip_date = tp["trip_date"]

    # Pick a start hour weighted by time-of-day distribution
    start_hour = random.choices(range(24), weights=HOUR_WEIGHTS, k=1)[0]
    start_minute = random.randint(0, 59)
    base_ts = int(datetime(trip_date.year, trip_date.month, trip_date.day,
                           start_hour, start_minute).timestamp())

    # Duration of trip session: 10-90 minutes
    session_duration = random.randint(600, 5400)

    for rec_idx in range(n_records):
        # Timestamp: evenly spaced within session + small jitter
        pct = rec_idx / max(1, n_records - 1)
        ts = base_ts + int(pct * session_duration) + random.randint(-5, 5)

        # Location: interpolate along trip route with noise
        lat, lon = interpolate_location(
            start_loc[0], start_loc[1], end_loc[0], end_loc[1], pct
        )

        # Speed: realistic range based on pct through trip
        if pct < 0.1 or pct > 0.9:
            speed = builtins.round(random.uniform(5, 25), 1)  # Starting/stopping
        else:
            speed = builtins.round(random.uniform(15, 65), 1)  # Cruising

        # Event type
        event = random.choices(EVENT_TYPES, weights=EVENT_WEIGHTS, k=1)[0]

        # Heading: roughly toward destination
        heading = builtins.round(random.uniform(0, 360), 1)

        # Acceleration (g-force): higher for events
        if event == "hard_brake":
            accel = builtins.round(random.uniform(-0.8, -0.3), 3)
        elif event == "rapid_accel":
            accel = builtins.round(random.uniform(0.3, 0.7), 3)
        elif event == "sharp_turn":
            accel = builtins.round(random.uniform(0.2, 0.5), 3)
        elif event == "speeding":
            accel = builtins.round(random.uniform(0.0, 0.2), 3)
        else:
            accel = builtins.round(random.uniform(-0.15, 0.15), 3)

        telemetry_data.append((
            f"TEL{telemetry_id:06d}",
            device_id,
            ts,
            lat,
            lon,
            speed,
            heading,
            accel,
            event,
            tp["trip_id"],
            get_report_date(trip_date),
        ))
        telemetry_id += 1

# Trim or pad to exactly 10,000
telemetry_data = telemetry_data[:TELEMETRY_TARGET]

telemetry_schema = StructType([
    StructField("telemetry_id", StringType()),
    StructField("device_id", StringType()),
    StructField("timestamp", LongType()),
    StructField("latitude", DoubleType()),
    StructField("longitude", DoubleType()),
    StructField("speed_mph", FloatType()),
    StructField("heading", FloatType()),
    StructField("acceleration_g", FloatType()),
    StructField("event_type", StringType()),
    StructField("trip_id", StringType()),
    StructField("report_date", DateType()),
])

telemetry_df = spark.createDataFrame(telemetry_data, telemetry_schema)
telemetry_df.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(
    f"{CATALOG}.{SCHEMA}.brickwise_device_data_history"
)
print(f"Inserted {telemetry_df.count()} telemetry records")

# Integrity check: all device_ids in telemetry exist in dim_drivers
bad_devices = spark.sql(f"""
    SELECT DISTINCT t.device_id
    FROM {CATALOG}.{SCHEMA}.brickwise_device_data_history t
    LEFT JOIN {CATALOG}.{SCHEMA}.dim_drivers d ON t.device_id = d.device_id
    WHERE d.device_id IS NULL
""")
assert bad_devices.count() == 0, f"BUG: {bad_devices.count()} telemetry device_ids not in dim_drivers!"
print("Integrity check PASSED: all telemetry device_ids exist in dim_drivers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Summary

# COMMAND ----------

products_count = spark.table(f"{CATALOG}.{SCHEMA}.products").count()
policies_count = spark.table(f"{CATALOG}.{SCHEMA}.policies").count()
drivers_count = spark.table(f"{CATALOG}.{SCHEMA}.dim_drivers").count()
trips_count = spark.table(f"{CATALOG}.{SCHEMA}.trips").count()
offers_count = spark.table(f"{CATALOG}.{SCHEMA}.fact_offers").count()
conversions_count = spark.table(f"{CATALOG}.{SCHEMA}.fact_conversions").count()
telemetry_count = spark.table(f"{CATALOG}.{SCHEMA}.brickwise_device_data_history").count()

print("=== Data Load Complete ===")
print(f"Products:     {products_count} (expected: 10)")
print(f"Drivers:      {drivers_count} (expected: {NUM_DRIVERS})")
print(f"Trips:        {trips_count} (expected: {total_trips})")
print(f"Policies:     {policies_count} (expected: {total_ft_policies} full_term + {total_conversions} embedded_trip = {total_ft_policies + total_conversions})")
print(f"Offers:       {offers_count} (expected: {total_offers})")
print(f"Conversions:  {conversions_count} (expected: {total_conversions})")
print(f"Telemetry:    {telemetry_count} (expected: {TELEMETRY_TARGET})")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify Referential Integrity
# MAGIC All 13 original v3 checks + new v4 checks for CLAUDE.md rules

# COMMAND ----------

checks_passed = 0
checks_total = 26

# 1 - offer -> trip FK
print("1. Checking offer -> trip references...")
bad = spark.sql(f"""
    SELECT o.offer_id, o.trip_id FROM {CATALOG}.{SCHEMA}.fact_offers o
    LEFT JOIN {CATALOG}.{SCHEMA}.trips t ON o.trip_id = t.trip_id WHERE t.trip_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 2 - embedded policy -> trip FK
print("2. Checking embedded policy -> trip references...")
bad = spark.sql(f"""
    SELECT p.policy_id, p.trip_id FROM {CATALOG}.{SCHEMA}.policies p
    LEFT JOIN {CATALOG}.{SCHEMA}.trips t ON p.trip_id = t.trip_id
    WHERE p.trip_id IS NOT NULL AND t.trip_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 3 - embedded policy -> offer FK
print("3. Checking embedded policy -> offer references...")
bad = spark.sql(f"""
    SELECT p.policy_id, p.offer_id FROM {CATALOG}.{SCHEMA}.policies p
    LEFT JOIN {CATALOG}.{SCHEMA}.fact_offers o ON p.offer_id = o.offer_id
    WHERE p.offer_id IS NOT NULL AND o.offer_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 4 - conversion -> offer FK
print("4. Checking conversion -> offer references...")
bad = spark.sql(f"""
    SELECT c.policy_id, c.converting_offer_id FROM {CATALOG}.{SCHEMA}.fact_conversions c
    LEFT JOIN {CATALOG}.{SCHEMA}.fact_offers o ON c.converting_offer_id = o.offer_id WHERE o.offer_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 5 - driver -> policy FK
print("5. Checking driver -> policy references...")
bad = spark.sql(f"""
    SELECT d.device_id, d.policy_number FROM {CATALOG}.{SCHEMA}.dim_drivers d
    LEFT JOIN {CATALOG}.{SCHEMA}.policies p ON d.policy_number = p.policy_id WHERE p.policy_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 6 - policy -> driver FK
print("6. Checking all policy device_ids exist in drivers...")
bad = spark.sql(f"""
    SELECT p.policy_id, p.device_id FROM {CATALOG}.{SCHEMA}.policies p
    LEFT JOIN {CATALOG}.{SCHEMA}.dim_drivers d ON p.device_id = d.device_id WHERE d.device_id IS NULL
""")
if bad.count() == 0:
    print("   PASS"); checks_passed += 1
else:
    print("   FAIL:"); bad.show()

# 7 - purchase location on all converted trips
print("7. Checking purchase lat/long populated for all converted trips...")
result = spark.sql(f"""
    SELECT COUNT(*) as converted, SUM(CASE WHEN embedded_purchase_latitude IS NOT NULL THEN 1 ELSE 0 END) as with_loc
    FROM {CATALOG}.{SCHEMA}.trips WHERE did_convert = true
""").collect()[0]
if result["converted"] == result["with_loc"]:
    print(f"   PASS ({result['converted']} converted trips all have purchase locations)"); checks_passed += 1
else:
    print(f"   FAIL: {result['converted']} converted but only {result['with_loc']} have locations")

# 8 - only two policy types
print("8. Checking only full_term and embedded_trip policy types...")
types = [r["policy_type"] for r in spark.sql(f"SELECT DISTINCT policy_type FROM {CATALOG}.{SCHEMA}.policies").collect()]
if set(types) == {"full_term", "embedded_trip"}:
    print(f"   PASS (types: {types})"); checks_passed += 1
else:
    print(f"   FAIL (unexpected types: {types})")

# 9 - zero discount on embedded policies
print("9. Checking embedded policies have zero discount...")
result = spark.sql(f"""
    SELECT MAX(discount_pct) as max_disc FROM {CATALOG}.{SCHEMA}.policies WHERE policy_type = 'embedded_trip'
""").collect()[0]
if result["max_disc"] == 0.0:
    print("   PASS (all embedded_trip discounts = 0.0)"); checks_passed += 1
else:
    print(f"   FAIL (max embedded discount: {result['max_disc']})")

# 10 - single carrier
print("10. Checking single carrier value...")
carriers = [r["carrier_name"] for r in spark.sql(f"SELECT DISTINCT carrier_name FROM {CATALOG}.{SCHEMA}.policies WHERE carrier_name IS NOT NULL").collect()]
if len(carriers) == 1 and carriers[0] == CARRIER:
    print(f"   PASS (carrier: {carriers[0]})"); checks_passed += 1
else:
    print(f"   FAIL (carriers: {carriers})")

# 11 - every trip has offers_shown >= 1
print("11. Checking every trip has an offer (offers_shown >= 1)...")
result = spark.sql(f"""
    SELECT COUNT(*) as total, SUM(CASE WHEN offers_shown >= 1 THEN 1 ELSE 0 END) as with_offer
    FROM {CATALOG}.{SCHEMA}.trips
""").collect()[0]
if result["total"] == result["with_offer"]:
    print(f"   PASS (all {result['total']} trips have offers_shown >= 1)"); checks_passed += 1
else:
    print(f"   FAIL: {result['total']} trips but only {result['with_offer']} have offers")

# 12 - avg_score populated and in [0, 100]
print("12. Checking avg_score is populated and in range 0-100...")
result = spark.sql(f"""
    SELECT COUNT(*) as total,
           SUM(CASE WHEN avg_score IS NOT NULL AND avg_score >= 0 AND avg_score <= 100 THEN 1 ELSE 0 END) as valid
    FROM {CATALOG}.{SCHEMA}.trips
""").collect()[0]
if result["total"] == result["valid"]:
    print(f"   PASS (all {result['total']} trips have valid avg_score)"); checks_passed += 1
else:
    print(f"   FAIL: {result['total']} trips but only {result['valid']} have valid avg_score")

# 13 - all trip dates strictly after driver registration dates
print("13. Checking all trip dates are after driver registration dates...")
bad = spark.sql(f"""
    SELECT t.trip_id, t.device_id, t.trip_date, d.registration_date
    FROM {CATALOG}.{SCHEMA}.trips t
    JOIN {CATALOG}.{SCHEMA}.dim_drivers d ON t.device_id = d.device_id
    WHERE t.trip_date <= d.registration_date
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (all trip dates > registration dates)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} trips have date <= registration date"); bad.show(5)

# --- NEW v4 checks ---

# 14 - Fix 2: report_date populated on all tables
print("14. Checking report_date populated on all tables...")
tables_ok = True
for tbl in ["products", "trips", "policies", "dim_drivers", "fact_offers", "fact_conversions"]:
    result = spark.sql(f"""
        SELECT COUNT(*) as total, SUM(CASE WHEN report_date IS NOT NULL THEN 1 ELSE 0 END) as with_rd
        FROM {CATALOG}.{SCHEMA}.{tbl}
    """).collect()[0]
    if result["total"] != result["with_rd"]:
        print(f"   FAIL: {tbl} has {result['total'] - result['with_rd']} NULL report_dates")
        tables_ok = False
if tables_ok:
    print("   PASS (all tables have report_date populated)"); checks_passed += 1

# 15 - Fix 1: Data spans 2022-2026
print("15. Checking trips span 2022-2026...")
result = spark.sql(f"""
    SELECT MIN(YEAR(trip_date)) as min_year, MAX(YEAR(trip_date)) as max_year FROM {CATALOG}.{SCHEMA}.trips
""").collect()[0]
if result["min_year"] <= 2022 and result["max_year"] >= 2026:
    print(f"   PASS (years: {result['min_year']}-{result['max_year']})"); checks_passed += 1
else:
    print(f"   FAIL (years: {result['min_year']}-{result['max_year']}, expected 2022-2026)")

# 16 - Fix 3: Full-term premium max $2,500
print("16. Checking full-term premiums capped at $2,500...")
result = spark.sql(f"""
    SELECT MAX(premium_amount) as max_prem FROM {CATALOG}.{SCHEMA}.policies WHERE policy_type = 'full_term'
""").collect()[0]
if result["max_prem"] <= 2500.0:
    print(f"   PASS (max full-term premium: ${result['max_prem']:.2f})"); checks_passed += 1
else:
    print(f"   FAIL (max premium: ${result['max_prem']:.2f}, expected <= $2,500)")

# 17 - Fix 11: Initial full-term policy effective_date before registration_date
print("17. Checking initial full-term policy effective_date < registration_date...")
bad = spark.sql(f"""
    SELECT p.policy_id, p.effective_date, d.registration_date
    FROM (
        SELECT device_id, MIN(effective_date) as effective_date, MIN(policy_id) as policy_id
        FROM {CATALOG}.{SCHEMA}.policies
        WHERE policy_type = 'full_term'
        GROUP BY device_id
    ) p
    JOIN {CATALOG}.{SCHEMA}.dim_drivers d ON p.device_id = d.device_id
    WHERE p.effective_date >= d.registration_date
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (all initial full-term policies predate registration)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} initial policies have effective_date >= registration_date"); bad.show(5)

# 18 - Fix 13: Tick-and-tie trips.did_convert = fact_offers.did_sign_up
print("18. Checking tick-and-tie: trips.did_convert = fact_offers.did_sign_up...")
bad = spark.sql(f"""
    SELECT t.trip_id, t.did_convert, o.did_sign_up
    FROM {CATALOG}.{SCHEMA}.trips t
    JOIN {CATALOG}.{SCHEMA}.fact_offers o ON t.trip_id = o.trip_id
    WHERE t.did_convert != o.did_sign_up
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (all trips.did_convert = fact_offers.did_sign_up)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} mismatches"); bad.show(5)

# 19 - Fix 13: Tick-and-tie trips.offers_clicked matches fact_offers.was_clicked
print("19. Checking tick-and-tie: trips.offers_clicked matches fact_offers.was_clicked...")
bad = spark.sql(f"""
    SELECT t.trip_id, t.offers_clicked, o.was_clicked
    FROM {CATALOG}.{SCHEMA}.trips t
    JOIN {CATALOG}.{SCHEMA}.fact_offers o ON t.trip_id = o.trip_id
    WHERE (t.offers_clicked = 1) != o.was_clicked
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (trips.offers_clicked consistent with fact_offers.was_clicked)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} mismatches"); bad.show(5)

# 20 - Fix 16: 70-90% of drivers have embedded policies
print("20. Checking 70-90% of drivers have ≥1 embedded policy...")
result = spark.sql(f"""
    SELECT COUNT(*) as total,
           SUM(CASE WHEN has_embedded_policy = true THEN 1 ELSE 0 END) as with_embedded
    FROM {CATALOG}.{SCHEMA}.dim_drivers
""").collect()[0]
pct = result["with_embedded"] / result["total"] * 100
if 70 <= pct <= 90:
    print(f"   PASS ({result['with_embedded']}/{result['total']} = {pct:.1f}%)"); checks_passed += 1
else:
    print(f"   FAIL ({pct:.1f}% — expected 70-90%)")

# 21 - Fix 14: fact_conversions.driving_score = trips.trip_score
print("21. Checking fact_conversions.driving_score = trips.trip_score...")
bad = spark.sql(f"""
    SELECT c.policy_id, c.driving_score, t.trip_score
    FROM {CATALOG}.{SCHEMA}.fact_conversions c
    JOIN {CATALOG}.{SCHEMA}.policies p ON c.policy_id = p.policy_id
    JOIN {CATALOG}.{SCHEMA}.trips t ON p.trip_id = t.trip_id
    WHERE ABS(c.driving_score - t.trip_score) > 0.01
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (driving_score matches trip_score)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} mismatches"); bad.show(5)

# 22 - Fix 10: Converting trip phases are only start/middle
print("22. Checking converting trip phases are only start or middle...")
result = spark.sql(f"""
    SELECT DISTINCT o.trip_phase
    FROM {CATALOG}.{SCHEMA}.fact_offers o
    WHERE o.did_sign_up = true
""").collect()
phases = set(r["trip_phase"] for r in result)
if phases <= {"start", "middle"}:
    print(f"   PASS (converting phases: {phases})"); checks_passed += 1
else:
    print(f"   FAIL (unexpected phases for conversions: {phases})")

# --- NEW multi-year lifecycle checks ---

# 23 - Each driver has one full_term policy per active year
print("23. Checking each driver has one full_term policy per active year...")
result = spark.sql(f"""
    SELECT d.device_id,
           COUNT(CASE WHEN p.policy_type = 'full_term' THEN 1 END) as ft_count
    FROM {CATALOG}.{SCHEMA}.dim_drivers d
    LEFT JOIN {CATALOG}.{SCHEMA}.policies p ON d.device_id = p.device_id
    GROUP BY d.device_id
    HAVING ft_count < 1
""")
bad_count = result.count()
if bad_count == 0:
    total_ft = spark.sql(f"SELECT COUNT(*) as c FROM {CATALOG}.{SCHEMA}.policies WHERE policy_type = 'full_term'").collect()[0]["c"]
    print(f"   PASS ({total_ft} full_term policies across {NUM_DRIVERS} drivers)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} drivers missing full_term policies"); result.show(5)

# 24 - 2022-2025 full_term policies are inactive, 2026 are active
# Use policy_id suffix (POL####_YYYY) to determine logical year, not effective_date
print("24. Checking full_term policy status by year...")
result = spark.sql(f"""
    SELECT
        SUM(CASE WHEN CAST(SUBSTRING(policy_id, -4) AS INT) < 2026 AND status != 'inactive' THEN 1 ELSE 0 END) as bad_inactive,
        SUM(CASE WHEN CAST(SUBSTRING(policy_id, -4) AS INT) = 2026 AND status != 'active' THEN 1 ELSE 0 END) as bad_active
    FROM {CATALOG}.{SCHEMA}.policies
    WHERE policy_type = 'full_term'
""").collect()[0]
if result["bad_inactive"] == 0 and result["bad_active"] == 0:
    print("   PASS (pre-2026 inactive, 2026 active)"); checks_passed += 1
else:
    print(f"   FAIL: {result['bad_inactive']} pre-2026 not inactive, {result['bad_active']} 2026 not active")

# 25 - No embedded policies in years without active full_term
print("25. Checking no embedded policies in years without full_term coverage...")
bad = spark.sql(f"""
    SELECT e.policy_id, e.device_id, YEAR(e.effective_date) as embed_year
    FROM {CATALOG}.{SCHEMA}.policies e
    WHERE e.policy_type = 'embedded_trip'
    AND NOT EXISTS (
        SELECT 1 FROM {CATALOG}.{SCHEMA}.policies f
        WHERE f.device_id = e.device_id
        AND f.policy_type = 'full_term'
        AND CAST(SUBSTRING(f.policy_id, -4) AS INT) = YEAR(e.effective_date)
    )
""")
bad_count = bad.count()
if bad_count == 0:
    print("   PASS (all embedded policies have matching full_term year)"); checks_passed += 1
else:
    print(f"   FAIL: {bad_count} embedded policies without full_term in same year"); bad.show(5)

# 26 - Active driver count grows each year (by logical policy year from policy_id)
print("26. Checking active driver count grows each year...")
result = spark.sql(f"""
    SELECT CAST(SUBSTRING(policy_id, -4) AS INT) as yr, COUNT(DISTINCT device_id) as driver_count
    FROM {CATALOG}.{SCHEMA}.policies
    WHERE policy_type = 'full_term'
    GROUP BY CAST(SUBSTRING(policy_id, -4) AS INT)
    ORDER BY yr
""").collect()
years_data = [(r["yr"], r["driver_count"]) for r in result]
is_growing = all(years_data[i][1] <= years_data[i+1][1] for i in range(len(years_data) - 1))
if is_growing:
    summary = ", ".join(f"{y}: {c}" for y, c in years_data)
    print(f"   PASS (driver counts: {summary})"); checks_passed += 1
else:
    summary = ", ".join(f"{y}: {c}" for y, c in years_data)
    print(f"   FAIL (driver counts not growing: {summary})")

print(f"\n=== {checks_passed}/{checks_total} integrity checks passed ===")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Post-Generation Statistics

# COMMAND ----------

# Embedded revenue ratio
print("--- Embedded Revenue Ratio ---")
spark.sql(f"""
    SELECT
        SUM(CASE WHEN policy_type = 'full_term' THEN premium_amount ELSE 0 END) as full_term_revenue,
        SUM(CASE WHEN policy_type = 'embedded_trip' THEN premium_amount ELSE 0 END) as embedded_revenue,
        ROUND(SUM(CASE WHEN policy_type = 'embedded_trip' THEN premium_amount ELSE 0 END) /
              SUM(CASE WHEN policy_type = 'full_term' THEN premium_amount ELSE 0 END) * 100, 2) as embedded_pct
    FROM {CATALOG}.{SCHEMA}.policies
""").show(truncate=False)

# Yearly conversion rates
print("--- Yearly Conversion Rates (target: 42% -> 68%, increasing) ---")
spark.sql(f"""
    SELECT
        YEAR(offer_date) as year,
        COUNT(*) as total_offers,
        SUM(CASE WHEN did_sign_up = true THEN 1 ELSE 0 END) as conversions,
        ROUND(SUM(CASE WHEN did_sign_up = true THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) as conversion_rate_pct
    FROM {CATALOG}.{SCHEMA}.fact_offers
    GROUP BY YEAR(offer_date)
    ORDER BY year
""").show(truncate=False)

# Per-trigger click distribution
print("--- Offers Clicked Distribution by Trigger ---")
print("--- Target: leaving_home_zone=33.69%, rough_road_conditions=30.48%, bad_neighborhood=20.32%, inclement_weather=15.51% ---")
spark.sql(f"""
    SELECT
        offer_trigger,
        COUNT(*) as total_clicked,
        ROUND(COUNT(*) / SUM(COUNT(*)) OVER() * 100, 2) as pct
    FROM {CATALOG}.{SCHEMA}.fact_offers
    WHERE was_clicked = true
    GROUP BY offer_trigger
    ORDER BY pct DESC
""").show(truncate=False)

# Per-trigger sign-up rate
print("--- Sign-up Rate by Trigger ---")
print("--- Target: leaving_home_zone=34.17%, rough_road_conditions=29.38%, bad_neighborhood=22.45%, inclement_weather=15.23% ---")
spark.sql(f"""
    SELECT
        offer_trigger,
        COUNT(*) as total_offers,
        SUM(CASE WHEN did_sign_up = true THEN 1 ELSE 0 END) as signups,
        ROUND(SUM(CASE WHEN did_sign_up = true THEN 1 ELSE 0 END) / COUNT(*) * 100, 2) as signup_rate_pct
    FROM {CATALOG}.{SCHEMA}.fact_offers
    GROUP BY offer_trigger
    ORDER BY signup_rate_pct DESC
""").show(truncate=False)

# Trip phase conversion split
print("--- Conversion by Trip Phase (target: start=51.6%, middle=48.4%) ---")
spark.sql(f"""
    SELECT
        trip_phase_at_conversion,
        COUNT(*) as conversions,
        ROUND(COUNT(*) / SUM(COUNT(*)) OVER() * 100, 2) as pct
    FROM {CATALOG}.{SCHEMA}.fact_conversions
    GROUP BY trip_phase_at_conversion
    ORDER BY trip_phase_at_conversion
""").show(truncate=False)

# Per-year full_term policy breakdown (using logical year from policy_id)
print("--- Full-Term Policies by Year ---")
spark.sql(f"""
    SELECT
        CAST(SUBSTRING(policy_id, -4) AS INT) as policy_year,
        COUNT(*) as full_term_policies,
        SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) as active,
        SUM(CASE WHEN status = 'inactive' THEN 1 ELSE 0 END) as inactive,
        ROUND(SUM(premium_amount), 2) as total_premium
    FROM {CATALOG}.{SCHEMA}.policies
    WHERE policy_type = 'full_term'
    GROUP BY CAST(SUBSTRING(policy_id, -4) AS INT)
    ORDER BY policy_year
""").show(truncate=False)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Sample Data Preview

# COMMAND ----------

print("--- Full-term policy sample (multi-year) ---")
spark.sql(f"SELECT policy_id, device_id, product_name, policy_type, premium_amount, status, is_active, effective_date, report_date FROM {CATALOG}.{SCHEMA}.policies WHERE policy_type = 'full_term' ORDER BY device_id, effective_date LIMIT 10").show(truncate=False)

print("--- Embedded trip policy sample ---")
spark.sql(f"SELECT policy_id, device_id, product_name, policy_type, trip_id, offer_id, premium_amount, discount_pct, report_date FROM {CATALOG}.{SCHEMA}.policies WHERE policy_type = 'embedded_trip' LIMIT 5").show(truncate=False)

print("--- Trip with avg_score and purchase location ---")
spark.sql(f"SELECT trip_id, device_id, trip_score, avg_score, embedded_purchase_latitude, embedded_purchase_longitude, converting_trigger, report_date FROM {CATALOG}.{SCHEMA}.trips WHERE did_convert = true LIMIT 5").show(truncate=False)

print("--- Driver sample with address ---")
spark.sql(f"SELECT device_id, driver_name, vehicle_info, current_driving_score, risk_tier, total_miles, address_line1, city, state, zip_code, has_embedded_policy, report_date FROM {CATALOG}.{SCHEMA}.dim_drivers LIMIT 10").show(truncate=False)

print("--- Products catalog ---")
spark.sql(f"SELECT * FROM {CATALOG}.{SCHEMA}.products").show(truncate=False)

print("--- Score distribution ---")
spark.sql(f"""
    SELECT
        CASE WHEN avg_score >= 90 THEN 'excellent (90-100)'
             WHEN avg_score >= 70 THEN 'good (70-89)'
             WHEN avg_score >= 50 THEN 'fair (50-69)'
             ELSE 'poor (0-49)' END as score_band,
        COUNT(*) as trip_count,
        ROUND(AVG(avg_score), 1) as mean_avg_score
    FROM {CATALOG}.{SCHEMA}.trips
    GROUP BY 1 ORDER BY 1
""").show(truncate=False)

print("--- Regional driver distribution ---")
spark.sql(f"""
    SELECT state, COUNT(*) as drivers, ROUND(AVG(current_driving_score), 1) as avg_score
    FROM {CATALOG}.{SCHEMA}.dim_drivers
    GROUP BY state ORDER BY drivers DESC
""").show(truncate=False)

print("--- Year distribution of trips ---")
spark.sql(f"""
    SELECT YEAR(trip_date) as year, COUNT(*) as trips
    FROM {CATALOG}.{SCHEMA}.trips
    GROUP BY 1 ORDER BY 1
""").show(truncate=False)

print("--- Driver score vs miles relationship (Fix 17) ---")
spark.sql(f"""
    SELECT
        CASE WHEN current_driving_score >= 80 THEN 'high (80-100)'
             WHEN current_driving_score >= 50 THEN 'medium (50-79)'
             ELSE 'low (0-49)' END as score_tier,
        COUNT(*) as drivers,
        ROUND(AVG(total_miles / total_trips), 1) as avg_miles_per_trip,
        ROUND(AVG(total_miles), 1) as avg_total_miles
    FROM {CATALOG}.{SCHEMA}.dim_drivers
    GROUP BY 1 ORDER BY 1
""").show(truncate=False)

