CREATE TABLE products (
    product_id TEXT PRIMARY KEY,
    brand      TEXT NOT NULL,
    model      TEXT NOT NULL,
    category   TEXT NOT NULL
);

CREATE TABLE variants (
    variant_id TEXT PRIMARY KEY,
    product_id TEXT NOT NULL REFERENCES products,
    name       TEXT NOT NULL
);

CREATE TABLE sources (
    source_id  TEXT PRIMARY KEY,
    url        TEXT NOT NULL,
    title      TEXT NOT NULL,
    publisher  TEXT NOT NULL,
    retrieved  TEXT NOT NULL,
    type       TEXT NOT NULL,
    product_id TEXT REFERENCES products
);

-- Two sources may give different values for one attribute. Both are kept.
CREATE TABLE specs (
    spec_id    INTEGER PRIMARY KEY,
    variant_id TEXT NOT NULL REFERENCES variants,
    attribute  TEXT NOT NULL,
    value      TEXT NOT NULL,
    unit       TEXT NOT NULL,
    source_id  TEXT NOT NULL REFERENCES sources,
    quote      TEXT NOT NULL,
    UNIQUE (variant_id, attribute, source_id)
);

CREATE TABLE offers (
    offer_id        INTEGER PRIMARY KEY,
    variant_id      TEXT NOT NULL REFERENCES variants,
    store           TEXT NOT NULL,
    price_egp       INTEGER NOT NULL,
    stock           TEXT NOT NULL,
    warranty        TEXT NOT NULL,
    warranty_months INTEGER,
    os              TEXT NOT NULL,
    part_number     TEXT NOT NULL,
    url             TEXT NOT NULL,
    checked         TEXT NOT NULL,
    source_id       TEXT NOT NULL REFERENCES sources
);

CREATE TABLE chunks (
    chunk_id  TEXT PRIMARY KEY,
    source_id TEXT NOT NULL REFERENCES sources,
    section   TEXT NOT NULL,
    page      INTEGER,
    text      TEXT NOT NULL
);
