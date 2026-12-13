CREATE TABLE demo_rows (
    id   serial PRIMARY KEY,
    name text NOT NULL
);

INSERT INTO demo_rows (name)
SELECT 'строка ' || g
FROM generate_series(1, 1000) AS g;
