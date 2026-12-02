"""Read tools must advertise read-only annotations; write tools must not (run: python -m pytest tests or python tests/test_tool_annotations.py).

Clients such as Gemini group tools by these hints and ask before every call to a tool that is not marked
read-only and non-destructive, which stalls unattended read-only checks.
"""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fastmcp import Client
from app.mcp_server import mcp

READ_TOOLS = {"get_cluster_status", "get_guest_inventory", "get_storage_health", "get_backup_tasks"}


def listed():
    async def go():
        async with Client(mcp) as c:
            return {t.name: t.annotations for t in await c.list_tools()}
    return asyncio.run(go())


def hints(a):
    return a.model_dump(by_alias=True, exclude_none=True) if a else {}


def test_twelve_tools():
    assert len(listed()) == 12


def test_read_tools_are_read_only_and_non_destructive():
    tools = listed()
    for name in READ_TOOLS:
        h = hints(tools[name])
        assert h.get("readOnlyHint") is True, name
        assert h.get("destructiveHint") is False, name


def test_write_tools_keep_cautious_defaults():
    tools = listed()
    for name, a in tools.items():
        if name in READ_TOOLS:
            continue
        h = hints(a)
        assert h.get("readOnlyHint") is not True, name
        assert h.get("destructiveHint") is not False, name


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
