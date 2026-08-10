"""Shared column types.

PostgreSQL maps BigInteger primary keys to BIGSERIAL and autoincrements
them. SQLite only autoincrements plain INTEGER, so an unqualified
BigInteger PK breaks the pytest suite. This variant keeps BIGINT in
Postgres (what we deploy on) and falls back to INTEGER under SQLite
(what we test on).

Use BigInt for every primary key and foreign key column.
"""
from app.extensions import db

BigInt = db.BigInteger().with_variant(db.Integer, "sqlite")
