#!/usr/bin/env bash
# PostgreSQL bootstrap (spec §20.3): create agora_dbos alongside agora,
# create schema agora, enable vector. docker-entrypoint executes .sh hooks.
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
CREATE DATABASE agora_dbos;
CREATE SCHEMA IF NOT EXISTS agora;
CREATE EXTENSION IF NOT EXISTS vector;
SQL
echo "init: agora_dbos created, schema agora, vector extension enabled"
