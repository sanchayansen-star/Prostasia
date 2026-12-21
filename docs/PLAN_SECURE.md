# Plan: protecting needs records

Source: `docs/SECURE.md`.

## Phase 1: Envelope encryption
- `control/fle.py`: a data key per record, AES-256-GCM per field (`adjustments`, `fg21_driver`, `consent`, `review_by`), the data key wrapped by `AwsKms` (when `PROSTASIA_KMS_KEY_ID` is set) or `LocalKms` (a key file under `.prostasia/`).
- [x] Test: needs records are ciphertext at rest

## Phase 2: Least decryption
- `reveal(record, fields=...)`: A6's tool decrypts adjustments and consent only; the needs steward's tool may decrypt the driver.
- [x] Test: an adjustments reveal never decrypts the driver

## Phase 3: Every path encrypted
- Seeding and the approved "record a need" effect both call `protect`.
- [x] The workflow still adapts letters to adjustments (gates unchanged)
