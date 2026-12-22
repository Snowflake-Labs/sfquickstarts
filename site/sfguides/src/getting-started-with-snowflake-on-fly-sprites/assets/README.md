# Snowflake on Fly.io Sprites Guide Assets

These files accompany the **Getting Started with Snowflake on Fly.io Sprites** guide.

- `setup.sql` creates the demo warehouse, database, and schema, plus a `SPRITES_DEMO` service user that signs in with a key pair.
- `snowflake_demo.py` creates and loads a demo table, queries it, and writes a JSON summary.
- `requirements.txt` contains the Python dependency.

Validated on 2026-12-22 in a Fly.io Sprite with Python 3.14.8 and `snowflake-connector-python` 5.4.0, against a Snowflake trial account using key-pair authentication.
