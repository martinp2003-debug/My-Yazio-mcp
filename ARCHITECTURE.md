# Architecture

## Overview

```mermaid
flowchart LR
    A[MCP client<br/>Claude Desktop / Code] <-->|stdio| B[server.py<br/>FastMCP tools]
    B --> C[services/<br/>use cases]
    C --> D[ports/<br/>YazioGateway]
    E[adapters/<br/>YazioHttpClient] -.->|implements| D
    E <-->|HTTPS / JSON| F[Private YAZIO<br/>v22 API]
    B --> V[views.py<br/>allow-list]
```

The client starts the server as a child process and stops it. Every exchange is
a request followed by a response: the server never starts a conversation, and a
change made in the YAZIO app is only seen at the next read.

| Part | Responsibility |
|---|---|
| `server.py` | Declares the tools and starts the server; no YAZIO logic |
| `views.py` | Declares the only fields the model may see |
| `services/` | Use cases, such as writing and then reading back |
| `ports/` | The interface services depend on, so tests can fake it |
| `adapters/` | HTTP, OAuth and error translation |
| `models/` | YAZIO payloads, validated with Pydantic |
| `config.py` | Settings from the environment or `.env` |

## Decisions

### stdio by default

One user on one machine needs no open port and no server authentication. Logs
must go to stderr, because stdout carries the protocol.

`--transport http` serves `/mcp` and `/health` on `127.0.0.1` for development.
It has **no authentication**: anyone who can reach the port can change the
diary, so it must not be exposed. Remote hosting would need HTTPS, OAuth and
safe credential storage, and is out of scope.

### Tolerant input, strict output

`models/` accept unknown fields, so a YAZIO addition does not break a read.
`views.py` does the reverse: an undeclared field is dropped, so new private data
does not reach the model by default. To expose a field, add it to a view.

### Writes

- Write tools are available by default. `YAZIO_READ_ONLY=true` removes them, and
  calling one then fails. Confirming each action is up to the MCP client.
- A write is read back before it is reported as successful, because YAZIO can
  acknowledge a request that changed nothing.
- A write is retried only after a 401. After a timeout the outcome is unknown,
  and a retry could log the meal twice.

### Credentials

Users set them in the `env` block of the client's configuration; `.env` is for
development. Access tokens stay in memory, are renewed before they expire, and a
lock prevents concurrent renewals. Errors name the faulty variable, never its
value, and never include a response body.

## What is known about the API

Nothing here is a stable contract. Sources: our own observations and the
[community specification](https://github.com/yazio-community/yazio-api-specification).

- The `User-Agent` must name an accepted app version, otherwise YAZIO answers
  `version_blocked`.
- Product nutrients are per **one** base unit (gram or millilitre), not per 100.
- `daytime` is a meal slot: `breakfast`, `lunch`, `dinner` or `snack`. Passing a
  date there returns HTTP 400.
- An entry's `date` is a local timestamp without a time zone.
- For an amount in grams, the app sends `serving: "gram"` and a
  `serving_quantity` equal to the amount.
- The app's widget is cached: an added entry may only show after a restart.
- A deletion names one id, as a string, under its bucket.

Validated on a real account: the five reads and adding a product. **Not yet
validated:** deletion.

Traffic captures contain OAuth tokens and health data: never commit or share
them.

## Planned

- Quick entries: a name, calories and macros, without a product.
- Search without `sex` and `countries`, read from the profile instead.
- Servings converted to a base-unit amount by the server.
- Optional date and time, defaulting to now.
- Opt-in live tests on a dedicated account, then a PyPI release.
