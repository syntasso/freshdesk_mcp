# Connector Architecture

How this Freshdesk MCP server becomes a **multi-tenant custom connector for claude.ai**, usable across the org with **per-user Freshdesk credentials**.

> Status: planning. Tracked by [Epic #9](https://github.com/syntasso/freshdesk_mcp/issues/9). No implementation started yet.

## Goals

- Load into **claude.ai** as a custom connector (a remote MCP server added by URL).
- Available **org-wide** (Team/Enterprise plan; an Owner adds it once, members enable it).
- Each user acts as **themselves** in Freshdesk — their own API key, their own access and rate limits.
- Friendly for **non-developers**: "Sign in with Google" + a one-time key paste.

## Key decisions

| Decision | Choice | Why |
|----------|--------|-----|
| Target surface | claude.ai custom connector | Org-wide, no local install per user |
| Transport | Streamable HTTP (remote) | Connectors must be publicly reachable; stdio can't be |
| Identity | Google sign-in | Everyone has it; same account used for Freshdesk; zero learning curve |
| Auth model | OAuth 2.1 (AS/RS split) | Required by Claude connectors for private data |
| Authorization Server | Managed (WorkOS / Auth0) + Google connection | Avoids hand-rolling OAuth 2.1 / PKCE |
| Freshdesk credential | **Per-user API key** | Freshdesk's API is API-key (Basic auth), not OAuth |
| Freshdesk domain | Server config (constant `syntasso.freshdesk.com`) | Same for whole org; only the key differs per user |

### The core constraint

Freshdesk's **portal login** can be Google SSO, but its **REST API** authenticates with a **per-agent API key over HTTP Basic auth** (`apikey:X`). There is no OAuth bearer path for the API. So:

- **Google** handles *who the user is* (identity / authentication).
- Each user's **Freshdesk API key** is captured once via an **enrollment step** and stored mapped to their Google identity.

This split is the reason enrollment (Issue #6) exists — it is the one piece no library provides.

## Components

```mermaid
flowchart LR
    Claude["claude.ai\n(connector client)"]
    AS["Authorization Server\nWorkOS/Auth0 + Google"]
    subgraph Service["Hosted service (this repo, forked)"]
      MCP["MCP server\n(FastMCP, Streamable HTTP)\nresource server"]
      Enroll["Enrollment page\n(paste Freshdesk API key)"]
      Store[("Encrypted key store\nidentity → API key")]
    end
    FD["Freshdesk REST API\nsyntasso.freshdesk.com"]

    Claude -->|OAuth 2.1 / PKCE| AS
    AS -->|Google login| AS
    Claude -->|bearer token + tool calls| MCP
    MCP -->|validate token| AS
    Enroll --> Store
    MCP -->|lookup caller's key| Store
    MCP -->|Basic auth: apikey:X| FD
```

## First-run connect flow

```mermaid
sequenceDiagram
    participant U as User
    participant C as claude.ai
    participant AS as Auth Server (+Google)
    participant E as Enrollment page
    participant M as MCP server
    participant F as Freshdesk

    U->>C: Enable connector
    C->>M: Discover /.well-known/oauth-protected-resource
    C->>AS: OAuth 2.1 authorize (PKCE)
    AS->>U: Sign in with Google
    U->>AS: Google auth (must be @syntasso.io)
    AS->>E: First time? redirect to enrollment
    U->>E: Paste Freshdesk API key
    E->>M: Store key (encrypted) for this identity
    AS->>C: Authorization code → token
    Note over U,C: Subsequent connects skip enrollment
```

## Runtime request flow

```mermaid
sequenceDiagram
    participant C as claude.ai
    participant M as MCP server
    participant S as Key store
    participant F as Freshdesk

    C->>M: Tool call + bearer token
    M->>M: Validate token, extract identity (email/sub)
    M->>S: Look up this user's Freshdesk API key
    alt key found
        M->>F: Request with Basic auth (apikey:X)
        F->>M: Response
        M->>C: Tool result
    else not enrolled / invalid
        M->>C: Friendly "enrol your API key here" message
    end
```

## What we are NOT building

- No shared/service Freshdesk key — every call uses the calling user's key.
- No Anthropic review, directory listing, or app-store submission — custom connectors are **self-served** by an Owner.
- No per-user hosting/processes — one service multiplexes all users via per-request key resolution.

## Build breakdown

| Area | Issue |
|------|-------|
| Streamable HTTP transport | [#1](https://github.com/syntasso/freshdesk_mcp/issues/1) |
| Per-request API key (multi-tenant) | [#2](https://github.com/syntasso/freshdesk_mcp/issues/2) |
| OAuth 2.1 token validation (resource server) | [#3](https://github.com/syntasso/freshdesk_mcp/issues/3) |
| Authorization Server + Google | [#4](https://github.com/syntasso/freshdesk_mcp/issues/4) |
| OAuth discovery metadata | [#5](https://github.com/syntasso/freshdesk_mcp/issues/5) |
| Enrollment flow + encrypted key store | [#6](https://github.com/syntasso/freshdesk_mcp/issues/6) |
| Public deployment + register in claude.ai | [#7](https://github.com/syntasso/freshdesk_mcp/issues/7) |
| Production hardening | [#8](https://github.com/syntasso/freshdesk_mcp/issues/8) |

## Upstream starting point

Forked from [effytech/freshdesk_mcp](https://github.com/effytech/freshdesk_mcp): Python, **FastMCP**, currently `mcp.run(transport='stdio')`, credentials read once at startup from `FRESHDESK_API_KEY` / `FRESHDESK_DOMAIN` globals and used to build `Authorization: Basic base64(apikey:X)` on every call. The connector work replaces the global key with per-request resolution and the stdio transport with hosted HTTP.
