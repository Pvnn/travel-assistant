-- Travel Assistant: Postgres + pgvector schema v3 (MVP, tailored for HPTDC scraped data)
-- Changes from v2: image columns removed; all availability treated as synthetic;
-- search query filters on rate_plan = 'standard'; notes on state-wide chunks and unknown amenities.
-- All example rows at the bottom are illustrative. Coordinates are approximate.

CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================
-- 1. CATALOGUE
-- ============================================================

CREATE TABLE destinations (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,                   -- city/town name, e.g. 'Manali', 'Shimla'
    district    TEXT,                            -- e.g. 'Kullu', 'Kangra', 'Shimla'
    state       TEXT NOT NULL,                   -- e.g. 'HP', 'CH' (Himachal Bhawan is in Chandigarh)
    lat         NUMERIC(9,6) NOT NULL,           -- centre point, always present (geocode once)
    lng         NUMERIC(9,6) NOT NULL,
    UNIQUE (name, state)
);
CREATE INDEX idx_destinations_district ON destinations(district);

CREATE TABLE properties (
    id              SERIAL PRIMARY KEY,
    external_id     INT UNIQUE,                  -- HPTDC hotel_id (idempotent re-scrapes). Add a `source` column when other sources arrive.
    destination_id  INT NOT NULL REFERENCES destinations(id),
    name            TEXT NOT NULL,
    type            TEXT NOT NULL CHECK (type IN (
                        'hotel','resort','cottage','hut','camp',
                        'palace','bhawan','yatri_niwas','tourist_inn',
                        'hostel','homestay'
                    )),
    categories      TEXT[] NOT NULL DEFAULT '{}', -- facts from the source site: 'heritage','religious','loghuts_cottages','tribal_tourism','wedding_destination'
    locality        TEXT,                         -- e.g. 'Chaura Maidan', 'Old Manali'
    address         TEXT,
    email           TEXT,
    phones          TEXT[] NOT NULL DEFAULT '{}',
    distances       TEXT[] NOT NULL DEFAULT '{}', -- raw drive-distance/time bullets from source
    raw_facilities  TEXT[] NOT NULL DEFAULT '{}', -- original strings incl. capacities (e.g. '60-65 Pax'); input for amenity extraction
    lat             NUMERIC(9,6),                 -- nullable: geocode from address if the page has none;
    lng             NUMERIC(9,6),                 -- used for the radius search (falls back to destination centre)
    price_band      TEXT CHECK (price_band IN ('budget','mid','premium')),  -- a guess in the MVP (pages have no tariffs)
    summary         TEXT,                         -- optional LLM-written profile card
    source_url      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (destination_id, name)
);
CREATE INDEX idx_properties_destination ON properties(destination_id);
CREATE INDEX idx_properties_categories ON properties USING gin (categories);

CREATE TABLE room_types (
    id          SERIAL PRIMARY KEY,
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    rate_plan   TEXT NOT NULL DEFAULT 'standard', -- 'standard' is what normal searches use; others e.g. 'package_nye_2026'
    capacity    INT NOT NULL CHECK (capacity > 0),
    base_price  NUMERIC(10,2) NOT NULL,
    UNIQUE (property_id, name, rate_plan)
);

-- MVP: every row is synthetic. If real seasonal rates turn up later, add them as extra
-- room_types rows with their own rate_plan and set is_synthetic = false.
CREATE TABLE availability (
    room_type_id INT NOT NULL REFERENCES room_types(id) ON DELETE CASCADE,
    date         DATE NOT NULL,
    price        NUMERIC(10,2) NOT NULL,
    units_left   INT NOT NULL CHECK (units_left >= 0),
    is_synthetic BOOLEAN NOT NULL DEFAULT true,   -- the answer should say when prices come from demo data
    PRIMARY KEY (room_type_id, date)
);
CREATE INDEX idx_availability_date ON availability(date);

-- ============================================================
-- 2. FACTS EXTRACTED FROM SCRAPED TEXT
-- ============================================================

CREATE TABLE amenities (                         -- canonical vocabulary
    id    SERIAL PRIMARY KEY,
    key   TEXT NOT NULL UNIQUE,                  -- 'wifi', 'parking', 'heater', 'ev_charging', 'conference_hall'
    label TEXT NOT NULL
);

-- A MISSING ROW MEANS 'unknown'. Always LEFT JOIN this table when filtering (see query at the bottom).
CREATE TABLE property_amenities (
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    amenity_id  INT NOT NULL REFERENCES amenities(id),
    status      TEXT NOT NULL CHECK (status IN ('yes','no','unknown')),
    evidence    TEXT,                            -- sentence/bullet the LLM based it on
    source_url  TEXT,
    PRIMARY KEY (property_id, amenity_id)
);

CREATE TABLE property_tags (                     -- inferred soft traits, used for ranking only (never as hard filters)
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    tag         TEXT NOT NULL,                   -- 'solo_friendly', 'heritage_vibe', 'quiet', 'family'
    confidence  NUMERIC(3,2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    evidence    TEXT,
    PRIMARY KEY (property_id, tag)
);

-- Generic nearby places (for third-party / non-HPTDC POIs discovered later, e.g. from OpenStreetMap)
CREATE TABLE nearby_places (
    id          SERIAL PRIMARY KEY,
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    category    TEXT NOT NULL,                   -- 'restaurant', 'sight', 'trek_start'
    distance_km NUMERIC(5,2),
    lat         NUMERIC(9,6),
    lng         NUMERIC(9,6)
);
CREATE INDEX idx_nearby_property ON nearby_places(property_id);

-- ============================================================
-- 3. HPTDC SHARED ENTITIES & GRAPH LINKS
-- ============================================================

CREATE TABLE cafes_restaurants (
    id             SERIAL PRIMARY KEY,
    external_id    INT UNIQUE,                   -- HPTDC cafe_id
    destination_id INT REFERENCES destinations(id),
    name           TEXT NOT NULL,
    facilities     TEXT[] NOT NULL DEFAULT '{}', -- includes seating capacity, signature dishes, etc.
    email          TEXT,
    phones         TEXT[] NOT NULL DEFAULT '{}',
    source_url     TEXT,
    UNIQUE (destination_id, name)
);
CREATE INDEX idx_cafes_destination ON cafes_restaurants(destination_id);

CREATE TABLE attractions (
    id             SERIAL PRIMARY KEY,
    external_id    INT UNIQUE,                   -- HPTDC attraction_id
    destination_id INT REFERENCES destinations(id),
    name           TEXT NOT NULL,
    description    TEXT,
    source_url     TEXT
);
CREATE INDEX idx_attractions_destination ON attractions(destination_id);

CREATE TABLE property_cafes (
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    cafe_id     INT NOT NULL REFERENCES cafes_restaurants(id) ON DELETE CASCADE,
    PRIMARY KEY (property_id, cafe_id)
);

CREATE TABLE property_attractions (
    property_id   INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    attraction_id INT NOT NULL REFERENCES attractions(id) ON DELETE CASCADE,
    PRIMARY KEY (property_id, attraction_id)
);

-- HPTDC's own "nearby hotels" links. Use for "other HPTDC options nearby"; the radius search is the relaxation mechanism.
CREATE TABLE nearby_properties (
    property_id        INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    nearby_property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    PRIMARY KEY (property_id, nearby_property_id),
    CHECK (property_id <> nearby_property_id)
);

-- Circuits, packages and offices: kept as reference tables. For the MVP, also load them as chunks
-- (doc_type 'circuit' / 'package' / 'contact') and don't build agent tools for these tables yet.
CREATE TABLE tourist_circuits (
    id          SERIAL PRIMARY KEY,
    external_id INT UNIQUE,                      -- HPTDC circuit_id
    name        TEXT NOT NULL UNIQUE,
    description TEXT,
    source_url  TEXT
);

CREATE TABLE tour_packages (
    id                SERIAL PRIMARY KEY,
    circuit_id        INT NOT NULL REFERENCES tourist_circuits(id) ON DELETE CASCADE,
    package_name      TEXT NOT NULL,
    duration_days_min INT,                       -- parsed from duration_raw (e.g. 'Minimum 3 days' -> 3)
    duration_raw      TEXT,
    distance_km       INT,                       -- nullable: some packages omit distance or have a non-numeric typo
    distance_raw      TEXT,
    route             TEXT,
    source_url        TEXT,
    UNIQUE (circuit_id, package_name)            -- e.g. 'HERITAGE TOUR' & 'TEMPLE TOUR' appear in 2 circuits
);
CREATE INDEX idx_tour_packages_circuit ON tour_packages(circuit_id);

CREATE TABLE offices_contacts (
    id         SERIAL PRIMARY KEY,
    type       TEXT NOT NULL CHECK (type IN ('marketing_office','general_sales_agent')),
    city       TEXT NOT NULL,
    address    TEXT,
    phone      TEXT,
    fax        TEXT,
    emails     TEXT[] NOT NULL DEFAULT '{}',
    source_url TEXT
);

-- ============================================================
-- 4. TEXT: RAW PAGES AND CHUNKS (pgvector)
-- ============================================================

CREATE TABLE raw_pages (
    id             SERIAL PRIMARY KEY,
    url            TEXT NOT NULL UNIQUE,
    page_type      TEXT NOT NULL CHECK (page_type IN (
                       'hotel','destination','cafe','attraction','circuit',
                       'package','guide','policy','contact','pdf','faq','review','other'
                   )),
    property_id    INT REFERENCES properties(id) ON DELETE SET NULL,
    destination_id INT REFERENCES destinations(id) ON DELETE SET NULL,
    text           TEXT NOT NULL,
    scraped_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- State-wide chunks (e.g. the cancellation policy) have property_id and destination_id both NULL.
-- A search limited to shortlisted property_ids will NOT return them, so the text-search tool must
-- query policy chunks separately: WHERE doc_type = 'policy' (no property filter).
CREATE TABLE chunks (
    id             SERIAL PRIMARY KEY,
    raw_page_id    INT REFERENCES raw_pages(id) ON DELETE CASCADE,
    property_id    INT REFERENCES properties(id) ON DELETE CASCADE,     -- nullable for state-wide docs
    destination_id INT REFERENCES destinations(id) ON DELETE CASCADE,   -- nullable for state-wide docs
    doc_type       TEXT NOT NULL CHECK (doc_type IN (
                       'description','policy','faq','review','guide',
                       'cafe','attraction','circuit','package','contact'
                   )),
    chunk_index    INT NOT NULL DEFAULT 0,
    text           TEXT NOT NULL,
    metadata       JSONB NOT NULL DEFAULT '{}',  -- e.g. {"scope":"state_wide","district":"Shimla","categories":["heritage"]}
    embedding      vector(1536),                 -- adjust to your embedding model (HNSW supports up to 2000 dims)
    tsv            tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_chunks_property ON chunks(property_id);
CREATE INDEX idx_chunks_destination ON chunks(destination_id);
CREATE INDEX idx_chunks_doc_type ON chunks(doc_type);
CREATE INDEX idx_chunks_metadata ON chunks USING gin (metadata);
CREATE INDEX idx_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_tsv ON chunks USING gin (tsv);

-- ============================================================
-- 5. RUNTIME: SESSIONS, MESSAGES, PROFILE (no sign-in)
-- ============================================================

CREATE TABLE sessions (
    id           UUID PRIMARY KEY,               -- generated in the browser (sessionStorage, so it resets when the tab closes)
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE messages (
    id          BIGSERIAL PRIMARY KEY,
    session_id  UUID NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user','assistant','tool')),
    content     TEXT,
    tool_calls  JSONB,                           -- what the agent called, for the "steps" display
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_messages_session ON messages(session_id, created_at);

CREATE TABLE profiles (
    session_id  UUID PRIMARY KEY REFERENCES sessions(id) ON DELETE CASCADE,
    trip        JSONB NOT NULL DEFAULT '{}',     -- destination, dates, guests, must_have, budget
    traveller   JSONB NOT NULL DEFAULT '{}',     -- {"stated": {...}, "inferred": {...}}
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ============================================================
-- EXAMPLE ROWS (illustrative, replace via seed script)
-- ============================================================

INSERT INTO destinations (id, name, district, state, lat, lng) VALUES
  (1, 'Shimla',     'Shimla',     'HP', 31.1048, 77.1734),
  (2, 'Manali',     'Kullu',      'HP', 32.2432, 77.1892),
  (3, 'Chandigarh', 'Chandigarh', 'CH', 30.7333, 76.7794);

INSERT INTO properties (
    id, external_id, destination_id, name, type, categories,
    address, email, phones, distances, raw_facilities, price_band, source_url
) VALUES
  (1, 14, 1, 'Hotel Peterhof', 'hotel', ARRAY['heritage'],
   'HPTDC The Peterhof, Chaura Maidan, District Shimla (H.P.) – 171004',
   'peterhof@hptdc.in',
   ARRAY['0177-2812236','2652538','2813801','2815347'],
   ARRAY['Chandigarh to Shimla: 115 KM – Two and half hour drive'],
   ARRAY['Multi Cuisine Restaurant','Bar','Conference Hall (Capacity 60-65 Pax)','Electric Car charging station'],
   'premium', 'https://hptdc.hp.gov.in/hotel-detail/14'),
  (2, 3, 2, 'The Log Huts', 'hut', ARRAY['loghuts_cottages'],
   NULL, NULL, ARRAY[]::TEXT[], ARRAY[]::TEXT[], ARRAY[]::TEXT[],
   'mid', 'https://hptdc.hp.gov.in/hotel-detail/3'),
  (3, 79, 3, 'Himachal Bhawan', 'bhawan', ARRAY[]::TEXT[],
   NULL, NULL, ARRAY[]::TEXT[], ARRAY[]::TEXT[], ARRAY[]::TEXT[],
   'budget', 'https://hptdc.hp.gov.in/hotel-detail/79');

INSERT INTO room_types (id, property_id, name, rate_plan, capacity, base_price) VALUES
  (101, 1, 'Deluxe Double', 'standard',         2, 5500),
  (102, 2, 'Log Hut 2-Bed', 'standard',         2, 4500),
  (103, 2, 'Log Hut 2-Bed', 'package_nye_2026', 2, 12000);

INSERT INTO availability (room_type_id, date, price, units_left, is_synthetic) VALUES
  (101, '2026-12-23', 5500, 2, true),
  (101, '2026-12-24', 5800, 0, true),
  (101, '2026-12-25', 5800, 1, true),
  (102, '2026-12-23', 4500, 3, true),
  (102, '2026-12-24', 4800, 2, true),
  (103, '2026-12-31', 12000, 1, true);

INSERT INTO amenities (id, key, label) VALUES
  (1, 'wifi', 'WiFi'),
  (2, 'parking', 'Parking'),
  (3, 'ev_charging', 'EV charging station'),
  (4, 'restaurant', 'Restaurant'),
  (5, 'heater', 'Room heater');

INSERT INTO property_amenities (property_id, amenity_id, status, evidence, source_url) VALUES
  (1, 3, 'yes', 'Electric Car charging station', 'https://hptdc.hp.gov.in/hotel-detail/14'),
  (1, 4, 'yes', 'Multi Cuisine Restaurant',      'https://hptdc.hp.gov.in/hotel-detail/14');
-- Note: no heater row for any property, which the search treats as 'unknown'.

INSERT INTO property_tags (property_id, tag, confidence, evidence) VALUES
  (1, 'heritage_vibe', 0.80, 'categorised as a heritage hotel on the source site');

INSERT INTO cafes_restaurants (id, external_id, destination_id, name, facilities, email, phones, source_url) VALUES
  (1, 1, 1, 'Goofa Ashiana Restaurant',
   ARRAY['Ashiana Restaurant (Capacity: 60 Pax)','Singature dish: Jumbo Samosa','Himachali Dham available'],
   'ashiana@hptdc.in', ARRAY['0177 265 8464'], 'https://hptdc.hp.gov.in/cafe-restaurant-detail/1');

INSERT INTO property_cafes (property_id, cafe_id) VALUES (1, 1);

INSERT INTO tourist_circuits (id, external_id, name, source_url) VALUES
  (1, 1, 'Satluj Circuit', 'https://hptdc.hp.gov.in/tourist-circuits-detail/1');

INSERT INTO tour_packages (circuit_id, package_name, duration_days_min, duration_raw, distance_km, distance_raw, route, source_url) VALUES
  (1, 'HERITAGE TOUR', 2, 'Minimum 2 days', 106, '106 Kms Approx.', 'Shimla-Naldehra-Chail-Shimla.', 'https://hptdc.hp.gov.in/tourist-circuits-detail/1');

INSERT INTO raw_pages (id, url, page_type, property_id, destination_id, text) VALUES
  (1, 'https://hptdc.hp.gov.in/cancellation-refunds-policy', 'policy', NULL, NULL,
   'No cancellations will be allowed for current day bookings/ current day check-ins.');

INSERT INTO chunks (raw_page_id, property_id, destination_id, doc_type, chunk_index, text, metadata, embedding) VALUES
  (1, NULL, NULL, 'policy', 0,
   'No cancellations will be allowed for current day bookings/ current day check-ins.',
   '{"scope":"state_wide","slug":"cancellation-refunds-policy"}'::jsonb, NULL);

INSERT INTO sessions (id) VALUES ('7c9e6679-7425-40de-944b-e07fc1f90ae7');

INSERT INTO messages (session_id, role, content, tool_calls) VALUES
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7', 'user', 'Heritage hotel in Shimla, 23-25 Dec, need EV charging', NULL),
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7', 'assistant', 'Hotel Peterhof matches your preferences...', '[{"tool":"search_properties","args":{"destination":"Shimla","category":"heritage"}}]');

INSERT INTO profiles (session_id, trip, traveller) VALUES
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7',
   '{"destination":"Shimla","check_in":"2026-12-23","check_out":"2026-12-25","guests":1,"must_have":["ev_charging"]}',
   '{"stated":{},"inferred":{"prefers_heritage":true}}');

-- ============================================================
-- Core search query: a room is bookable only if EVERY night is available.
-- Normal searches use the 'standard' rate plan only.
-- ============================================================
-- SELECT p.id, p.name, rt.id AS room_type_id, SUM(a.price) AS total, bool_or(a.is_synthetic) AS is_synthetic
-- FROM properties p
-- JOIN room_types rt   ON rt.property_id = p.id
-- JOIN availability a  ON a.room_type_id = rt.id
-- WHERE p.destination_id = :destination_id
--   AND rt.rate_plan = 'standard'
--   AND rt.capacity >= :guests
--   AND a.date >= :check_in AND a.date < :check_out
-- GROUP BY p.id, rt.id
-- HAVING COUNT(*) = (:check_out::date - :check_in::date) AND MIN(a.units_left) > 0;

-- ============================================================
-- Amenity match per property: a missing row counts as 'unknown'
-- ============================================================
-- SELECT p.id, p.name, COALESCE(pa.status, 'unknown') AS heater
-- FROM properties p
-- LEFT JOIN property_amenities pa
--        ON pa.property_id = p.id
--       AND pa.amenity_id = (SELECT id FROM amenities WHERE key = 'heater');

-- ============================================================
-- "Try somewhere nearby" relaxation: radius search over properties
-- ============================================================
-- JOIN destinations d  ON d.id = :destination_id
-- JOIN destinations pd ON pd.id = p.destination_id
-- WHERE 6371 * acos(least(1, greatest(-1,
--         cos(radians(d.lat)) * cos(radians(COALESCE(p.lat, pd.lat)))
--         * cos(radians(COALESCE(p.lng, pd.lng)) - radians(d.lng))
--         + sin(radians(d.lat)) * sin(radians(COALESCE(p.lat, pd.lat)))
--       ))) <= :radius_km;
