<h1 align="center">mercadolivre-mcp</h1>

<p align="center">
  <b>Lets an AI agent manage your Mercado Livre store. Every write is a preview until it is confirmed.</b><br>
  An MCP server for the Mercado Livre seller API: 10 tools, zero runtime dependencies.
</p>

<p align="center">
  <a href="https://github.com/matuck40/mercadolivre-mcp/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/matuck40/mercadolivre-mcp/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="pyproject.toml"><img alt="Python 3.11 or newer" src="https://img.shields.io/badge/python-3.11%2B-3776ab?style=flat-square&logo=python&logoColor=white"></a>
  <a href="pyproject.toml"><img alt="Zero runtime dependencies" src="https://img.shields.io/badge/runtime%20dependencies-0-2ea44f?style=flat-square"></a>
  <a href="https://github.com/astral-sh/ruff"><img alt="Lint: Ruff" src="https://img.shields.io/badge/lint-Ruff-261230?style=flat-square&logo=ruff"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/github/license/matuck40/mercadolivre-mcp?style=flat-square"></a>
</p>

<p align="center">
  <a href="#tools">Tools</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#get-started">Get started</a> ·
  <a href="#security">Security</a> ·
  <a href="#development">Development</a> ·
  <a href="#status-and-limits">Status and limits</a>
</p>

Ask Claude to raise the price of a listing. The agent calls `ml_update_item`, and the server
answers with a preview instead of changing anything:

```json
{
  "preview": true,
  "item_id": "MLB000000001",
  "request": { "method": "PUT", "path": "/items/MLB000000001", "body": { "price": 59.9 } },
  "before": { "price": 50.0 },
  "after": { "price": 59.9 },
  "notice": "Nothing was changed. Show this preview to the user and call again ..."
}
```

<sub>Output of the server against the fake API used by the tests, reformatted and with the notice shortened to fit.</sub>

| Preview by default | Token stays on the API host | Tested without the network |
|---|---|---|
| The 3 write tools send no write request until they are called with `confirm: true` | Redirects are never followed, so the bearer token is not re-sent to another host | 214 tests against a local fake API, plus validation against the official MCP schema |

## Tools

Seven tools read and three write.

| Tool | What it does | Access | Confirm gate |
|---|---|---|---|
| `ml_get_account` | Seller id, nickname, reputation level, power seller status, transactions, metrics | read-only | no |
| `ml_list_items` | List your items by status (`active`, `paused`, `closed`) with a short summary; paginated, `limit` max 50 | read-only | no |
| `ml_get_item` | One item: summary, attributes and plain-text description | read-only | no |
| `ml_get_item_visits` | Daily visit counts for an item over the last N days (1 to 150) | read-only | no |
| `ml_list_questions` | Buyer questions by status (`UNANSWERED` or `ANSWERED`), optionally for one item; `limit` max 50 | read-only | no |
| `ml_list_orders` | Orders from the last N days (1 to 365), one row per order item; `limit` max 50 | read-only | no |
| `ml_api_get` | GET of an API path on the configured API host and nothing else | read-only | no |
| `ml_update_item` | Change fields of one of your items (price, stock, title, status, pictures, variations, ...) | write, `destructiveHint: true` | yes, `confirm` |
| `ml_upload_picture` | Upload a local JPEG, PNG or WEBP file (max 10 MB) and return its picture id; does not attach it to any item | write | yes, `confirm` |
| `ml_answer_question` | Post a public answer to a buyer question | write | yes, `confirm` |

## How it works

[MCP](https://modelcontextprotocol.io) (Model Context Protocol) is how an agent discovers and
calls external tools. This program is a **server** to the agent and a **client** of Mercado Livre,
and each role has its own package:

```text
  Claude Code, Claude Desktop, ...
        |  JSON-RPC over stdin and stdout
        v
  mcp_server/             serves the agent
    server.py             protocol: initialize, ping, tools/list, tools/call
    tools/                what each tool accepts, returns and previews
        |  client.get_item("MLB000000001")
        v
  mercadolivre_client/    calls Mercado Livre
    client.py             one method per endpoint
    auth.py               OAuth token: storage and refresh
    http.py               sends the request
        |  HTTPS
        v
  api.mercadolibre.com
```

- **One direction.** `mcp_server` imports `mercadolivre_client`, never the reverse, so the client
  knows nothing about MCP.
- **Writes are built, then sent.** For item updates and answers, the client builds the request as
  an object. The preview shows it; with `confirm: true` the same code builds it and sends it.
- **No SDK, on purpose.** The JSON-RPC layer is written by hand on the Python standard library.
  There is nothing to install at runtime, and the whole protocol can be read in one file. The
  cost is that new protocol revisions have to be added by hand.

The server supports the protocol versions `2025-11-25`, `2025-06-18`, `2025-03-26` and
`2024-11-05`; if the client asks for another one, it answers with `2025-11-25`.

## Get started

You need Python 3.11 or newer, [uv](https://docs.astral.sh/uv/) and a Mercado Livre seller account.

### 1. Install

```sh
uv tool install git+https://github.com/matuck40/mercadolivre-mcp
mercadolivre-mcp --version
```

### 2. Authorize (OAuth)

1. Create an application in the [Mercado Livre developers portal](https://developers.mercadolivre.com.br/)
   and set its redirect URI. Note the client id and the client secret.
2. Export the three variables (placeholder values shown):

   ```sh
   export ML_CLIENT_ID=your-client-id
   export ML_CLIENT_SECRET=your-client-secret
   export ML_REDIRECT_URI=https://example.com/callback
   ```

   Optionally set `ML_SECRETS_DIR` to choose where the token is stored.
3. Print the authorization URL: `mercadolivre-mcp auth url`
4. Open that URL in a browser where you are logged in as the seller, and approve access.
5. The browser is sent to your redirect URI with `?code=...&state=...`. Copy the full URL from
   the address bar.
6. Exchange it for a token: `mercadolivre-mcp auth code '<the full redirect URL>'`

The `state` value is saved by step 3 and checked in step 6 when you pass the full URL. A bare
code is also accepted, but then the state is not verified. The token is saved to
`ML_SECRETS_DIR/token.json` and refreshed automatically when it is about to expire.

### 3. Connect your agent

**Claude Code**

```sh
claude mcp add mercadolivre \
  --env ML_CLIENT_ID=your-client-id \
  --env ML_CLIENT_SECRET=your-client-secret \
  --env ML_REDIRECT_URI=https://example.com/callback \
  -- mercadolivre-mcp
```

<details>
<summary><b>Claude Code, shared project file</b> (<code>.mcp.json</code>)</summary>

In a project `.mcp.json`, using environment variable expansion so the values come from your
shell and the secret stays out of a file that is often committed:

```json
{
  "mcpServers": {
    "mercadolivre": {
      "command": "mercadolivre-mcp",
      "env": {
        "ML_CLIENT_ID": "${ML_CLIENT_ID}",
        "ML_CLIENT_SECRET": "${ML_CLIENT_SECRET}",
        "ML_REDIRECT_URI": "${ML_REDIRECT_URI}"
      }
    }
  }
}
```

</details>

<details>
<summary><b>Claude Desktop</b></summary>

In `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mercadolivre": {
      "command": "mercadolivre-mcp",
      "env": {
        "ML_CLIENT_ID": "your-client-id",
        "ML_CLIENT_SECRET": "your-client-secret",
        "ML_REDIRECT_URI": "https://example.com/callback"
      }
    }
  }
}
```

</details>

With `claude mcp add` and with Claude Desktop, the client secret ends up in the client's config
file: keep it private and do not commit it. If the client cannot find `mercadolivre-mcp` on its
PATH, use the absolute path of the executable as `command`.

Then ask something that only reads, such as "list my active items".

## Security

- **The gate needs you.** The server cannot know whether a human approved a change: an agent can
  send `confirm: true` on its first call. Keep per-call approval on for the write tools in your
  MCP client, and read each preview.
- **Other people's text reaches the model.** Buyer questions and listing text can carry
  instructions (prompt injection). Do not confirm a write you did not ask for.
- **The token stays on your machine**, in a file only your user can read (mode 0600), and is sent
  only to the Mercado Livre API. There is no telemetry.
- **Uploads are checked.** Only real JPEG, PNG or WEBP files up to 10 MB are accepted, by absolute
  path. An uploaded picture gets a public URL even before it is attached to a listing.

The full model, the three behaviors hardened from the original script, and the test behind
each claim: [docs/security.md](docs/security.md).

## Development

```sh
git clone https://github.com/matuck40/mercadolivre-mcp
cd mercadolivre-mcp
uv sync
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

The tests use a local fake API (`tests/fake_ml.py`) and never call Mercado Livre. Conformance tests
validate the responses against the official MCP JSON Schema for revision 2025-11-25
([source](tests/fixtures/README.md)). CI runs lint, the tests on Python 3.11, 3.12 and 3.13, and
gitleaks.

## Status and limits

Version 0.1.0.

- **Tested live:** on 2026-10-18, against a real seller account, only `ml_get_account`,
  `ml_list_items`, `ml_get_item` and the preview of `ml_update_item`. **No write has been confirmed
  against the live API.** The code was reorganized after that date and has not been run live since.
- **Brazil only:** the authorization URL is the Brazil site (`auth.mercadolivre.com.br`).
- **Run it on the seller's own machine:** in practice the API has refused requests from some cloud
  IP ranges.
- **Variations cannot be deleted:** Mercado Livre deletes any variation missing from an update, so
  `ml_update_item` always adds the missing ones back.
- **Pages hold at most 50 results;** use `offset` to get the next ones.
- **MCP revision 2026-07-28 is not supported.**

## License

[MIT](LICENSE)
