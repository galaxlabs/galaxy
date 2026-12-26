# Error: Metadata form context rejected database value types

## Area

UI / API

## Symptom

Desk record forms and metadata detail responses failed while serializing installed
metadata containing PostgreSQL `UUID` and timezone-aware `datetime` values.

## Root Cause

The normalized metadata projection thawed immutable mappings but did not convert
database-native scalar values into JSON-safe values before Jinja `tojson` and
Starlette `JSONResponse` encoded it.

## Fix Applied

`DeskData.jsonable` now converts the complete thawed projection through one JSON
boundary with string fallback for database-native scalar types. Both the metadata
API and embedded form context reuse that serializer.

## Verification

`tests/test_web.py` passes all 20 tests, the full suite passes all 415 tests, and
the live-site doctor reports `RESULT HEALTHY`.

## Prevention

Any server projection shared by HTML script context and JSON endpoints must pass
through the common JSON-safe serializer and include database-native value tests.
