-- Travel Assistant: Postgres + pgvector schema (MVP)
-- All example rows are made up. Coordinates are approximate.

CREATE EXTENSION IF NOT EXISTS vector;

-- ============================================================
-- 1. CATALOGUE
-- ============================================================

CREATE TABLE destinations (
    id          SERIAL PRIMARY KEY,
    name        TEXT NOT NULL,
    state       TEXT NOT NULL,
    lat         NUMERIC(9,6) NOT NULL,          -- centre point, always present
    lng         NUMERIC(9,6) NOT NULL,
    UNIQUE (name, state)
);

CREATE TABLE properties (
    id              SERIAL PRIMARY KEY,
    destination_id  INT NOT NULL REFERENCES destinations(id),
    name            TEXT NOT NULL,
    type            TEXT NOT NULL CHECK (type IN ('hotel','hostel','homestay','resort')),
    locality        TEXT,                        -- e.g. 'Old Manali'
    address         TEXT,
    lat             NUMERIC(9,6),                -- nullable: geocode from address if the page has none;
    lng             NUMERIC(9,6),                -- used for the radius search (falls back to destination centre)
    price_band      TEXT CHECK (price_band IN ('budget','mid','premium')),
    summary         TEXT,                        -- optional LLM-written profile card
    source_url      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (destination_id, name)
);
CREATE INDEX idx_properties_destination ON properties(destination_id);

CREATE TABLE room_types (
    id          SERIAL PRIMARY KEY,
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    capacity    INT NOT NULL CHECK (capacity > 0),
    base_price  NUMERIC(10,2) NOT NULL,
    UNIQUE (property_id, name)
);

-- Synthetic in the MVP: one row per room type per night
CREATE TABLE availability (
    room_type_id INT NOT NULL REFERENCES room_types(id) ON DELETE CASCADE,
    date         DATE NOT NULL,
    price        NUMERIC(10,2) NOT NULL,
    units_left   INT NOT NULL CHECK (units_left >= 0),
    PRIMARY KEY (room_type_id, date)
);
CREATE INDEX idx_availability_date ON availability(date);

-- ============================================================
-- 2. FACTS EXTRACTED FROM SCRAPED TEXT
-- ============================================================

CREATE TABLE amenities (                         -- canonical vocabulary
    id    SERIAL PRIMARY KEY,
    key   TEXT NOT NULL UNIQUE,                  -- 'heater', 'hot_water', 'wifi'
    label TEXT NOT NULL
);

CREATE TABLE property_amenities (
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    amenity_id  INT NOT NULL REFERENCES amenities(id),
    status      TEXT NOT NULL CHECK (status IN ('yes','no','unknown')),
    evidence    TEXT,                            -- sentence the LLM based it on
    source_url  TEXT,
    PRIMARY KEY (property_id, amenity_id)
);

CREATE TABLE property_tags (                     -- soft traits, used for ranking only
    property_id INT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    tag         TEXT NOT NULL,                   -- 'solo_friendly', 'foodie', 'quiet'
    confidence  NUMERIC(3,2) NOT NULL CHECK (confidence BETWEEN 0 AND 1),
    evidence    TEXT,
    PRIMARY KEY (property_id, tag)
);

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
-- 3. TEXT: RAW PAGES AND CHUNKS (pgvector)
-- ============================================================

CREATE TABLE raw_pages (
    id             SERIAL PRIMARY KEY,
    url            TEXT NOT NULL UNIQUE,
    page_type      TEXT NOT NULL CHECK (page_type IN ('hotel','destination','policy','faq','review','other')),
    property_id    INT REFERENCES properties(id) ON DELETE SET NULL,
    destination_id INT REFERENCES destinations(id) ON DELETE SET NULL,
    text           TEXT NOT NULL,
    scraped_at     TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE chunks (
    id             SERIAL PRIMARY KEY,
    raw_page_id    INT REFERENCES raw_pages(id) ON DELETE CASCADE,
    property_id    INT REFERENCES properties(id) ON DELETE CASCADE,
    destination_id INT REFERENCES destinations(id) ON DELETE CASCADE,
    doc_type       TEXT NOT NULL CHECK (doc_type IN ('description','policy','faq','review','guide')),
    chunk_index    INT NOT NULL DEFAULT 0,
    text           TEXT NOT NULL,
    embedding      vector(1536),                 -- dimension depends on the embedding model
    tsv            tsvector GENERATED ALWAYS AS (to_tsvector('english', text)) STORED,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (property_id IS NOT NULL OR destination_id IS NOT NULL)
);
CREATE INDEX idx_chunks_property ON chunks(property_id);
CREATE INDEX idx_chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX idx_chunks_tsv ON chunks USING gin (tsv);

-- ============================================================
-- 4. RUNTIME: SESSIONS, MESSAGES, PROFILE (no sign-in)
-- ============================================================

CREATE TABLE sessions (
    id           UUID PRIMARY KEY,               -- generated in the browser, kept in localStorage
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
-- EXAMPLE ROWS
-- ============================================================

INSERT INTO destinations (id, name, state, lat, lng) VALUES
  (1, 'Manali', 'HP', 32.2432, 77.1892),
  (2, 'Naggar', 'HP', 32.1230, 77.1730);

INSERT INTO properties (id, destination_id, name, type, locality, address, lat, lng, price_band, source_url) VALUES
  (12, 1, 'Snow Valley Retreat', 'hotel',  'Old Manali', 'Old Manali Rd, Manali', 32.2590, 77.1760, 'mid',    'https://example.com/snow-valley'),
  (13, 1, 'Pine Nest Hostel',    'hostel', 'Old Manali', 'Old Manali Rd, Manali', 32.2601, 77.1755, 'budget', 'https://example.com/pine-nest');

INSERT INTO room_types (id, property_id, name, capacity, base_price) VALUES
  (101, 12, 'Deluxe Double', 2, 3200),
  (102, 13, 'Dorm Bed',      1,  900);

INSERT INTO availability (room_type_id, date, price, units_left) VALUES
  (101, '2026-12-23', 4900, 0),
  (101, '2026-12-24', 5200, 0),
  (101, '2026-12-25', 5200, 2),
  (102, '2026-12-23', 1400, 3),
  (102, '2026-12-24', 1500, 2),
  (102, '2026-12-25', 1500, 4);

INSERT INTO amenities (id, key, label) VALUES
  (1, 'heater',    'Room heater'),
  (2, 'hot_water', 'Hot water'),
  (3, 'wifi',      'WiFi');

INSERT INTO property_amenities VALUES
  (12, 1, 'yes',     'rooms stay cozy in winter with a Bukhari in each room', 'https://example.com/snow-valley'),
  (12, 3, 'unknown', NULL, NULL),
  (13, 1, 'no',      'no heating, bring warm clothes', 'https://example.com/pine-nest');

INSERT INTO property_tags VALUES
  (13, 'solo_friendly', 0.90, 'common room, women-only dorm floor'),
  (12, 'quiet',         0.60, 'tucked away from the main road');

INSERT INTO nearby_places (property_id, name, category, distance_km, lat, lng) VALUES
  (12, 'Cafe 1947', 'restaurant', 0.40, 32.2594, 77.1771);

INSERT INTO raw_pages (id, url, page_type, property_id, destination_id, text) VALUES
  (1, 'https://example.com/snow-valley/policies', 'policy', 12, 1,
   'Free cancellation up to 7 days before check-in. After that, the first night is charged...');

INSERT INTO chunks (raw_page_id, property_id, destination_id, doc_type, chunk_index, text, embedding) VALUES
  (1, 12, 1, 'policy',      0, 'Free cancellation up to 7 days before check-in. After that, the first night is charged.', NULL),  -- embedding filled by the ingestion job
  (NULL, 13, 1, 'review',   0, 'Great for solo travellers, easy to meet people in the common room.', NULL);

INSERT INTO sessions (id) VALUES ('7c9e6679-7425-40de-944b-e07fc1f90ae7');

INSERT INTO messages (session_id, role, content, tool_calls) VALUES
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7', 'user', 'Solo trip to Manali, 23-25 Dec, need a heater, under 4000', NULL),
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7', 'assistant', 'No heated rooms are free on those dates...', '[{"tool":"search_properties","args":{"destination":"Manali"}}]');

INSERT INTO profiles (session_id, trip, traveller) VALUES
  ('7c9e6679-7425-40de-944b-e07fc1f90ae7',
   '{"destination":"Manali","check_in":"2026-12-23","check_out":"2026-12-25","guests":1,"must_have":["heater"],"budget_max":4000}',
   '{"stated":{"party":"solo"},"inferred":{}}');

-- ============================================================
-- Core search query: a room is bookable only if EVERY night is available
-- ============================================================
-- SELECT p.id, p.name, rt.id AS room_type_id, SUM(a.price) AS total
-- FROM properties p
-- JOIN room_types rt   ON rt.property_id = p.id
-- JOIN availability a  ON a.room_type_id = rt.id
-- WHERE p.destination_id = :destination_id
--   AND rt.capacity >= :guests
--   AND a.date >= :check_in AND a.date < :check_out
-- GROUP BY p.id, rt.id
-- HAVING COUNT(*) = (:check_out::date - :check_in::date) AND MIN(a.units_left) > 0;

-- ============================================================
-- "Try somewhere nearby" relaxation: radius search over properties
-- (replaces a neighbours table). Swap the destination filter above for this one.
-- ============================================================
-- JOIN destinations d ON d.id = :destination_id
-- WHERE 6371 * acos(least(1, greatest(-1,
--         cos(radians(d.lat)) * cos(radians(COALESCE(p.lat, pd.lat)))
--         * cos(radians(COALESCE(p.lng, pd.lng)) - radians(d.lng))
--         + sin(radians(d.lat)) * sin(radians(COALESCE(p.lat, pd.lat)))
--       ))) <= :radius_km
-- (pd = the property's own destination row, joined for the coordinate fallback)
