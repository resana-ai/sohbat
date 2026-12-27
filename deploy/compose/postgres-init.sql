-- Local stand-in for the CloudNativePG bootstrap: the product role owns its database but is NOT a
-- superuser, so FORCE ROW LEVEL SECURITY applies to it exactly as in staging and production.
CREATE ROLE sohbat LOGIN PASSWORD 'sohbat' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE DATABASE sohbat OWNER sohbat;
