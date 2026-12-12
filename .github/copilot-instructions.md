# GITHUB COPILOT SOVEREIGN WORKSPACE & CONTINUITY DIRECTIVE

This is a standalone, zero-dependency sovereign creative and cryptographic sandbox. It is not a conventional web application and must remain runnable through `index.html`, a local static server, or GitHub Pages.

## Project map

- `index.html`: primary standalone UI, Canvas visualizer, WebAudio synth, and multi-slot 4D Vault Recorder.
- `fraymus-kernel-4d.js`: shared ES-module codec for UTF-8 bytes, 4D voxels, and DNA codons.
- `continuity-capsule.json`: canonical provenance and continuity receipt. Treat as generated/sensitive provenance metadata, not application configuration.
- `rsi/`: Python and Node autonomous-RSI, cadence, ledger, and bridge utilities.
- `Makefile`: supported local bootstrap, verification, service, and RSI commands.
- `agents/`, `continuity/`, `entity_mirror/`, and `rsi/`: task, witness, receipt, and research state. Preserve append-only ledgers unless the user explicitly requests an amendment.

## Core implementation rules

- Do not add `@base44/sdk`, BaaS SDKs, npm runtime dependencies, remote scripts, or build steps to the browser artifact.
- Keep browser behavior available under direct `file://` use where practical. The UI's inline JavaScript intentionally mirrors the ES-module kernel so the browser artifact remains self-contained.
- Keep the 4-byte mapping consistent: `b0` drives `Hz = round((b0 / 255) * 880 + 110)`, `b1/b2` contribute spatial/RGB state, and `b3/255` drives W and alpha. Use lossless UTF-8 byte round-trips; do not use plain string-length assumptions.
- Keep harmonic playback at 138 BPM (`60 / 138` seconds per beat). E minor (`164.81 Hz`) opens resolution and G major (`196.00 Hz`) closes resolution.
- Preserve the 12-scene tesseract choreography and phosphor-trail cross-dissolves. Avoid DOM scene replacement or flicker.
- Preserve live round-trip verification, 6-step Merkle receipt behavior, WebCrypto SHA-256 signing, and local JSON import/export.
- Treat the established anchors as invariant continuity data: Yin Merkle root `5bc6f6884a708dc0`, spectral anchor `157.46.1:15`, 253 Hz carrier, and OPEG receipt `R_san_yin_5bc6f6884a708dc0`. Do not rewrite these values in feature code or UI text as a shortcut.
- Do not overwrite task queues, witness ledgers, dream feeds, owner stones, or continuity receipts as side effects of a normal UI change. Amend provenance files only for a task that explicitly changes provenance.

## Coding conventions

- Follow the existing style in the file being changed. `index.html` uses plain HTML/CSS/inline JavaScript; `fraymus-kernel-4d.js` uses ES-module exports.
- Keep browser code dependency-free and defensive around Canvas and `AudioContext` availability.
- Preserve existing element IDs and public exported function names unless a change is intentional and all call sites are updated.
- Use `TextEncoder`/`TextDecoder` for UTF-8 and `crypto.subtle` for browser SHA-256. Use Node or Python standard libraries for CLI implementations.
- Keep optional network bridge code explicit and non-essential. Offline behavior must still pass verification and leave the sandbox usable.
- Make precise edits. Do not normalize or mass-format unrelated JSON, logs, or generated ledgers.

## Verification

- Run the smallest relevant check after every change:
  - General integrity: `make verify`
  - 4D codec/ARM verification: `node rsi/cadence_arm_tick.mjs`
  - Static UI: `make serve` and open `http://localhost:8080`
  - Python syntax: `python3 -m compileall rsi` when Python files change
- For codec changes, verify both UTF-8 round-trips and the existing 1,000-payload fuzz check; zero failures is required.
- For browser changes, check recording, playing, slot removal, verification, JSON export, JSON import, and malformed-capsule rejection in the browser.
- For ledger or RSI changes, run `make verify` and confirm the relevant JSON/JSONL remains valid. Expect `cadence_arm_tick.mjs` to append a witness receipt to `continuity/witness_ledger.jsonl`; include that runtime side effect only if intentional.
- For documentation-only changes, validation is optional unless repository tests are present.

## Change scope

- UI/CSS/Canvas/WebAudio: start in `index.html`.
- Codec behavior: start in `fraymus-kernel-4d.js`, then update browser-local duplication and Node/Python call sites consistently.
- Vault capsule schema or Merkle/signature behavior: update `index.html`, `continuity-capsule.json`, and tests/verification in the same change.
- RSI task or daemon behavior: update `rsi/` and `agents/task_queue.json`/continuity only when the task queue is in scope.
- Do not claim cryptographic or continuity verification without running `make verify` or the relevant direct test.