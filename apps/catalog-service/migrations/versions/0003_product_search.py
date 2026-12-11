"""Accent-insensitive product search: normalized search_text and a trigram index.

Revision ID: 0003_product_search
Revises: 0002_catalog_tables

unaccent and pg_trgm are installed by the database bootstrap (service roles cannot).
Their schema differs between plain PostgreSQL (public) and Supabase (extensions), so
DO blocks look it up inside the database (this also works for --sql output) and write
it into SQL-standard function bodies. Those bind the references once instead of
resolving them through each caller's search_path (runtime: commerce_catalog,pg_catalog).
"""

from alembic import op

revision = "0003_product_search"
down_revision = "0002_catalog_tables"
branch_labels = None
depends_on = None

SCHEMA = "commerce_catalog"
RUNTIME = "catalog_runtime"


def _with_extension_schema(extension: str, statement: str) -> str:
    """DO block running `statement` with @ext@ replaced by the extension's quoted schema.

    Plain replace() instead of format(): no % or :name in the SQL text, which
    SQLAlchemy would otherwise treat as parameter syntax.
    """
    literal = statement.replace("'", "''")
    return f"""
DO $migration$
DECLARE
    found text;
BEGIN
    SELECT quote_ident(n.nspname) INTO found
    FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace
    WHERE e.extname = '{extension}';
    IF found IS NULL THEN
        RAISE EXCEPTION 'Extension {extension} is missing; run the database bootstrap first';
    END IF;
    EXECUTE replace('{literal}', '@ext@', found);
END
$migration$
"""


def upgrade() -> None:
    op.execute(
        _with_extension_schema(
            "unaccent",
            f"CREATE FUNCTION {SCHEMA}.search_normalize(value text) RETURNS text "
            "LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE "
            "RETURN btrim(regexp_replace("
            "lower(@ext@.unaccent('@ext@.unaccent'::regdictionary, normalize(value, NFC))), "
            r"'\s+', ' ', 'g'))",
        )
    )
    op.execute(
        _with_extension_schema(
            "pg_trgm",
            f"CREATE FUNCTION {SCHEMA}.search_similarity(query text, target text) "
            "RETURNS real LANGUAGE sql IMMUTABLE STRICT PARALLEL SAFE "
            "RETURN @ext@.word_similarity(query, target)",
        )
    )
    for signature in ("search_normalize(text)", "search_similarity(text, text)"):
        op.execute(f"REVOKE ALL ON FUNCTION {SCHEMA}.{signature} FROM PUBLIC")
        op.execute(f"GRANT EXECUTE ON FUNCTION {SCHEMA}.{signature} TO {RUNTIME}")
    op.execute(
        f"ALTER TABLE {SCHEMA}.products ADD COLUMN search_text text "
        f"GENERATED ALWAYS AS ({SCHEMA}.search_normalize(name || ' ' || sku)) STORED"
    )
    op.execute(
        _with_extension_schema(
            "pg_trgm",
            f"CREATE INDEX ix_products_search_text_trgm ON {SCHEMA}.products "
            "USING gin (search_text @ext@.gin_trgm_ops)",
        )
    )


def downgrade() -> None:
    op.execute(f"DROP INDEX {SCHEMA}.ix_products_search_text_trgm")
    op.execute(f"ALTER TABLE {SCHEMA}.products DROP COLUMN search_text")
    op.execute(f"DROP FUNCTION {SCHEMA}.search_similarity(text, text)")
    op.execute(f"DROP FUNCTION {SCHEMA}.search_normalize(text)")
