# Protecting needs records

From the Data Protection Officer, with Information Security.

## Why

Needs records can reveal health. The FCA and ICO joint statement (March 2026) supports recording them, proportionately and with safeguards. A database administrator, a backup or a generic database tool must see only ciphertext.

## What we want

1. **Field-level envelope encryption.** `adjustments`, `fg21_driver`, `consent` and `review_by` are encrypted with AES-256-GCM before they reach the store, under a data key wrapped by AWS KMS (a local key file for the course).
2. **Least decryption.** A6 decrypts only adjustments and consent. Only A7 and the needs steward see the driver.
3. **Encrypted on every path.** Seeding, and records created by an approved proposal, are both encrypted.

## What done looks like

- Tests: needs records are ciphertext at rest; a partial reveal never decrypts the driver; the workflow still adapts letters to adjustments.

## Planning

Write the plan to `docs/PLAN_SECURE.md`. Reference build: `week3day7-end`.
