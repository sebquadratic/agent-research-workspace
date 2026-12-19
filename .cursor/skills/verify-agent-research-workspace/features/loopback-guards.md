# Loopback and write guards

The prototype binds to IPv4 loopback and rejects writes that lack the demo header or carry a foreign Origin.

## Sub-features

- `host-guard` rejects a non-loopback Host header.
- `header-guard` rejects writes without `X-Local-Prototype: 1`.
- `origin-guard` rejects writes from a foreign Origin.

## How to get to it (user POV)

- Open `http://127.0.0.1:<port>`. Any other host or a cross-origin write is outside the supported path.

## Driving it with verify.py

Preconditions:

- Doctor has confirmed health on the isolated loopback URL.

- **Host.** `GET /api/v1/health` with `Host: example.invalid` returns 403.
- **Missing header.** `POST /api/v1/projects` without `X-Local-Prototype` returns 403.
- **Foreign Origin.** `POST /api/v1/projects` with `Origin: http://evil.example` returns 403.

## Gotchas

- These checks are prototype request filters. They are not authentication.
