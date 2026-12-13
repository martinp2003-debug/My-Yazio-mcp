# Architecture

```mermaid
flowchart LR
    subgraph client["CLIENT"]
        claude["Claude<br/>Desktop or Code"]
    end

    subgraph server["YAZIO-MCP SERVER"]
        direction LR
        tools["<b>Tools</b><br/>server.py"]
        views["<b>Views</b><br/>what Claude may see"]
        services["<b>Services</b><br/>diary and search rules"]
        adapter["<b>Adapter</b><br/>speaks YAZIO's HTTP"]
        models["<b>Models</b><br/>shape of YAZIO data"]
    end

    subgraph external["EXTERNAL"]
        yazio["YAZIO API<br/>private, v22"]
    end

    claude <-->|stdio| tools
    tools --> services
    services -->|YazioGateway| adapter
    adapter <-->|HTTPS| yazio
    tools -.->|filter output| views
    services -.-> models
    adapter -.->|validate| models

    classDef blue fill:#a5d8ff,stroke:#1971c2,color:#1e1e1e
    classDef purple fill:#eebefa,stroke:#9c36b5,color:#1e1e1e
    classDef teal fill:#99e9f2,stroke:#0c8599,color:#1e1e1e
    classDef orange fill:#ffd8a8,stroke:#e8590c,color:#1e1e1e
    classDef yellow fill:#ffec99,stroke:#e67700,color:#1e1e1e
    classDef green fill:#b2f2bb,stroke:#2f9e44,color:#1e1e1e
    class claude blue
    class tools,views purple
    class services teal
    class adapter orange
    class models yellow
    class yazio green
    style client fill:#e7f5ff,stroke:#1971c2,color:#1971c2
    style server fill:#f8f9fa,stroke:#868e96,color:#495057
    style external fill:#ebfbee,stroke:#2f9e44,color:#2f9e44
```

Solid arrows are calls; dotted arrows are data definitions being used. Reads
with no extra rule, such as `get_user`, go from the tool straight to the adapter.

## Example: logging a product

```mermaid
sequenceDiagram
    participant C as Claude
    participant T as Tool
    participant S as Service
    participant A as Adapter
    participant Y as YAZIO
    C->>T: add_consumed_product
    T->>S: add this product
    S->>A: get_product(id)
    A->>Y: GET /products/{id}
    Y-->>A: product
    A-->>S: servings and base unit
    Note over S: 2 slices = 60 g
    S->>A: add_consumed_product(item)
    A->>Y: POST /user/consumed-items
    Y-->>A: 204
    S->>A: get_user_consumed_items(day)
    A->>Y: GET /user/consumed-items
    Y-->>A: diary
    A-->>S: diary
    S-->>T: entry found, verified
    T-->>C: result
```

## What the adapter is for

The adapter translates between our code and YAZIO, like a power adapter between
a plug and a foreign socket. The service asks to "add this product"; the adapter
knows the URL, the login, the JSON format and the error codes.

The plug's shape is `YazioGateway`, in `ports/`: the list of operations a
service may ask for. Anything that offers them fits:

| Plugged in | Used for |
|---|---|
| `YazioHttpClient` | The real YAZIO API |
| `FakeYazioGateway` | Tests, with no network or account |

If YAZIO changes its API, the fix should stay in the adapter and the models.

## Rules

- **Usage rules ship with the server.** Rules spanning several tools are in
  `INSTRUCTIONS` (`server.py`); a rule about one tool stays in its docstring.
  They guide the model but enforce nothing.
- **stdout is reserved for MCP.** Logs go to stderr.
- **HTTP mode is for local development.** It has no authentication, so never
  expose it.
- **Models accept unknown fields; views drop them.** New private YAZIO data stays
  hidden until it is added to a view.
- **Writes are read back**, because YAZIO can acknowledge a request that changed
  nothing.
- **A write that times out is not retried**: it could log the meal twice.
- **The server converts servings** and rejects unknown ones, so the model never
  computes an amount.
- **A missing macro is omitted**, never sent as 0.
- **Search needs a sex and a country.** They are read once from the profile, sent
  to YAZIO and never shown to the model.
- **Errors never contain** credentials or response bodies.

## Known API behaviour

Observed, not guaranteed. See also the
[community specification](https://github.com/yazio-community/yazio-api-specification).

- An outdated `User-Agent` returns `version_blocked`.
- Nutrients are per **one** gram or millilitre, not per 100.
- `daytime` is `breakfast`, `lunch`, `dinner` or `snack`.
- Entry dates are local timestamps without a time zone.
- For a raw amount, `serving` is `gram` or `milliliter` and `serving_quantity`
  equals the amount.
- The app may need a restart to show a new entry.

Last checked on a test account with `pytest -m live`: December 13, 2026.
