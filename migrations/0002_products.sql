CREATE TABLE IF NOT EXISTS products (
    parent_asin    text PRIMARY KEY,
    title          text,
    store          text,
    main_category  text,
    price          numeric(12,2),
    average_rating numeric(3,2),
    rating_number  integer,
    categories     jsonb NOT NULL DEFAULT '[]',
    features       jsonb NOT NULL DEFAULT '[]',
    description    jsonb NOT NULL DEFAULT '[]',
    details        jsonb NOT NULL DEFAULT '{}',
    loaded_at      timestamptz NOT NULL DEFAULT now()
);
