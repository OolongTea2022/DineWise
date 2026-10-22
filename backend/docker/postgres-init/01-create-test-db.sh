#!/bin/bash
# Runs once, when the Postgres container is created for the first time.
# Creates a second, empty database for pytest.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<-EOSQL
    CREATE DATABASE "${TEST_DB_NAME}" OWNER "${POSTGRES_USER}";
EOSQL
