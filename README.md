# YAZIO MCP

Log meals and read your [YAZIO](https://www.yazio.com) food diary from Claude or
any other MCP client.

> [!WARNING]
> Unofficial and unaffiliated. YAZIO has no public API: this server uses the
> mobile app's private one, which can change or stop working without notice.

## Install

You need [`uv`](https://docs.astral.sh/uv/) and a YAZIO account that signs in
with an email and a password. Add this to your MCP client's configuration
(for Claude Desktop, `claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "yazio": {
      "command": "uvx",
      "args": ["yazio-mcp"],
      "env": {
        "YAZIO_USERNAME": "you@example.com",
        "YAZIO_PASSWORD": "your-password"
      }
    }
  }
}
```

The password is stored in plain text in that file: do not share or commit it.

## Tools

| Tool | Effect |
|---|---|
| `get_user` | Goal, units, diet and language |
| `get_user_daily_summary` | Nutrition totals and goals for a day |
| `get_user_consumed_items` | Diary entries for a day |
| `search_products` | Search the food database of your country |
| `get_product` | Nutrients (per gram or millilitre) and servings |
| `add_consumed_product` | **Writes:** log a product, by weight or by serving |
| `add_manual_food_entry` | **Writes:** log calories and macros directly, e.g. a restaurant meal |
| `delete_consumed_item` | **Writes:** delete a diary entry |
| `health_check` | Check the server without contacting YAZIO |

Your name, email, date of birth, sex, country and weight are never sent to the
model.

## Options

| Variable | Default | Purpose |
|---|---|---|
| `YAZIO_READ_ONLY` | `false` | Hide the tools that write |
| `YAZIO_USER_AGENT` | a known app version | Change it if YAZIO answers `version_blocked` |

[.env.example](https://github.com/martinp2003-debug/My-Yazio-mcp/blob/main/.env.example) lists the remaining settings.

After an entry is added, the YAZIO app may need a restart to show it.

## Development

```bash
uv sync --dev
uv run pre-commit install
cp .env.example .env
```

Put your credentials in `.env`, which Git ignores. Before pushing, run the same
checks as CI:

```bash
uv run pre-commit run --all-files
uv run pytest
```

These tests never contact YAZIO. The live ones do: they add entries to the diary
and delete them, so use a dedicated account and repeat its email in
`YAZIO_TEST_ACCOUNT`. Without that, only the live read test runs.

```bash
uv run pytest -m live
```

To try the tools by hand, start the server over HTTP
and point MCP Inspector at `http://127.0.0.1:8000/mcp`:

```bash
uv run yazio-mcp --transport http
```

See [ARCHITECTURE.md](https://github.com/martinp2003-debug/My-Yazio-mcp/blob/main/ARCHITECTURE.md) for the design and what is known about
the API, and [AGENTS.md](https://github.com/martinp2003-debug/My-Yazio-mcp/blob/main/AGENTS.md) for the plan and contribution rules.

## License

[MIT](https://github.com/martinp2003-debug/My-Yazio-mcp/blob/main/LICENSE)
