#!/usr/bin/env python3
"""Call one tool of the JLCPCB MCP server:  tools/jlc.py TOOL ['{"json": "args"}']   (TOOL "list" lists them)
Uses ~/.local/bin/jlcpcb-mcp-run, which keeps ordering switched off."""
import json, os, subprocess, sys
p = subprocess.Popen([os.path.expanduser("~/.local/bin/jlcpcb-mcp-run")], stdin=subprocess.PIPE,
                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
def call(i, method, params=None):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params or {}}) + "\n"); p.stdin.flush()
    while True:
        m = json.loads(p.stdout.readline())
        if m.get("id") == i: return m
call(1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "jlc.py", "version": "0"}})
p.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n'); p.stdin.flush()
if sys.argv[1] == "list":
    for t in call(2, "tools/list")["result"]["tools"]:
        print(t["name"], "-", json.dumps(t["inputSchema"].get("properties", {}))[:int(os.environ.get("W", "160"))])
else:
    r = call(2, "tools/call", {"name": sys.argv[1], "arguments": json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}})
    for c in r.get("result", r).get("content", [r]):
        print(c.get("text", c) if isinstance(c, dict) else c)
p.terminate()
