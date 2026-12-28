# ADR-0003: Network drivers — simulator and Netmiko

- **Status:** Accepted
- **Date:** 2026-12

## Context

The project must work without physical devices (development, demo, tests) while allowing real usage in production.

## Decision

An abstract **driver** pattern (`drivers/base.py`) with a factory (`drivers/factory.py`):

- **`SimulatedDriver`**: hybrid/simulator mode that generates realistic EOS/IOS/IOS XE CLI transcripts and updates the simulated `running-config`. Allows testing the entire workflow without hardware.
- **`NetmikoDriver`**: SSH via Netmiko for EOS, IOS, IOS XE.
- **`AristaEAPIDriver`**: Arista eAPI (JSON-RPC) via Requests.

The mode is chosen per device (`Device.connection_mode`, `Device.transport`).

## Consequences

- Adding a driver = implement the base interface and register it in the factory.
- The `__SIMULATE_ERROR__` line in a configlet simulates an execution error (useful to test change control error handling).
- Real drivers must never be invoked in simulated mode.
