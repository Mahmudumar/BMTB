"""Small tool-calling harness for the Thought Book local API.

This file deliberately does not call Ollama. It provides the API tools and a
dispatch function that can later be connected to an Ollama tool-call response.

Setup:
  1. Create a scoped API token in Thought Book Settings.
  2. Set BMTB_API_TOKEN in your environment.
  3. Run: python ai_tool_demo.py

The API server must be running and the vault unlocked for note tools to work.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


API_BASE = "http://127.0.0.1:21320/v1"
TIMEOUT_SECONDS = 5

# Function declarations use the OpenAI-style tools format commonly used by
# model APIs. Ollama can consume a similar `tools` array when added later.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_note_titles",
            "description": "List note IDs and titles without reading note bodies.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_notes",
            "description": "Search note titles and bodies and return short previews.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "Text to search for."}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_note",
            "description": "Read one note by its numeric ID.",
            "parameters": {
                "type": "object",
                "properties": {"note_id": {"type": "integer"}},
                "required": ["note_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_note",
            "description": "Create a note. Use only when the user asks to save something.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "content": {"type": "string"},
                },
                "required": ["title", "content"],
            },
        },
    },
]


def api_request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Make one authenticated request and return the contract's data field."""
    token = os.environ.get("BMTB_API_TOKEN", "").strip()
    if not token:
        raise RuntimeError("Set BMTB_API_TOKEN to a token created in Thought Book Settings.")

    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        API_BASE + path,
        data=data,
        method=method,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if data is not None else {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except urllib.error.HTTPError as error:
        # Do not print request headers or token. The server error is safe to show.
        try:
            payload = json.load(error)
            detail = payload.get("error", str(error))
        except (ValueError, AttributeError):
            detail = str(error)
        raise RuntimeError(f"Thought Book API returned HTTP {error.code}: {detail}") from None
    except urllib.error.URLError as error:
        raise RuntimeError(f"Could not reach Thought Book at {API_BASE}: {error.reason}") from None

    if payload.get("status") != "success":
        raise RuntimeError(payload.get("error", "The API returned an unknown error."))
    return payload.get("data")


def list_note_titles() -> Any:
    return api_request("GET", "/notes/titles")


def search_notes(query: str) -> Any:
    if not query.strip():
        raise ValueError("query must not be empty")
    return api_request("GET", "/notes/search?" + urllib.parse.urlencode({"q": query}))


def read_note(note_id: int) -> Any:
    return api_request("GET", f"/notes/{int(note_id)}")


def create_note(title: str, content: str) -> Any:
    return api_request("POST", "/notes", {"title": title, "content": content})


TOOL_HANDLERS = {
    "list_note_titles": lambda args: list_note_titles(),
    "search_notes": lambda args: search_notes(str(args["query"])),
    "read_note": lambda args: read_note(int(args["note_id"])),
    "create_note": lambda args: create_note(str(args["title"]), str(args["content"])),
}


def dispatch_tool_call(tool_call: dict[str, Any]) -> Any:
    """Run a model-shaped tool call: {name: ..., arguments: {...}}."""
    name = tool_call.get("name")
    arguments = tool_call.get("arguments", {})
    if isinstance(arguments, str):
        arguments = json.loads(arguments)
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be a JSON object")
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        raise ValueError(f"Unknown tool: {name}")
    return handler(arguments)


def main() -> None:
    print("Thought Book API tool demo (no Ollama/model call is made).")
    print("Available tools:")
    for tool in TOOLS:
        print(f"  - {tool['function']['name']}: {tool['function']['description']}")
    print("\nEnter one tool call as JSON, for example:")
    print('  {"name":"search_notes","arguments":{"query":"meeting"}}')
    print("  {\"name\":\"list_note_titles\",\"arguments\":{}}")
    try:
        tool_call = json.loads(input("\nTool call> "))
        result = dispatch_tool_call(tool_call)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (json.JSONDecodeError, KeyError, TypeError, ValueError, RuntimeError) as error:
        print(f"Error: {error}")


if __name__ == "__main__":
    main()
