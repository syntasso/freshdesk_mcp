"""Snapshot of the MCP tool surface — the server's real contract.

Locks the registered tool names (and their input schemas) so a refactor can't
silently drop, rename, or reshape a tool that Claude depends on (issue #12).

Regenerate intentionally with:  UPDATE_SNAPSHOTS=1 pytest tests/test_tool_schema.py
"""

import json
import os
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.freshdesk_mcp import server  # noqa: E402

GOLDEN = os.path.join(os.path.dirname(__file__), "golden", "tool_schema.json")


async def _current_surface() -> dict:
    tools = await server.mcp.list_tools()
    return {
        t.name: {
            "description": (t.description or "").strip(),
            "inputSchema": t.inputSchema,
        }
        for t in sorted(tools, key=lambda t: t.name)
    }


async def test_tool_surface_matches_snapshot():
    surface = await _current_surface()

    if os.getenv("UPDATE_SNAPSHOTS") == "1" or not os.path.exists(GOLDEN):
        os.makedirs(os.path.dirname(GOLDEN), exist_ok=True)
        with open(GOLDEN, "w") as f:
            json.dump(surface, f, indent=2, sort_keys=True)

    with open(GOLDEN) as f:
        golden = json.load(f)

    # Names first — the clearest signal if a tool is dropped/renamed.
    assert sorted(surface) == sorted(golden), (
        "Tool list changed. If intentional, regenerate with UPDATE_SNAPSHOTS=1."
    )
    # Then full schemas.
    assert surface == golden, (
        "A tool's description or input schema changed. If intentional, "
        "regenerate with UPDATE_SNAPSHOTS=1."
    )
