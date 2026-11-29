-- Run as the database owner in pgAdmin Query Tool on the intended database.
-- The API never creates a database, drops existing tables or installs PostGIS binaries.
CREATE EXTENSION IF NOT EXISTS postgis;
SELECT current_database(), postgis_full_version();
