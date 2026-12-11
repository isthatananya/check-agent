# Check Agent over MCP

The atlas is one Relate file, `data/atlas.rl`. Relate serves it to any MCP host,
read-only, with no server to run and no account:

```bash
relate serve --mcp stdio --database data/atlas.rl --read-only
```

It exposes two tools: `read_cypher` (one read-only Cypher statement; writes are
rejected) and `get_schema`.

## One line: add it to Claude Code

From the repo root:

```bash
claude mcp add checkagent -- relate serve --mcp stdio --database "$(pwd)/data/atlas.rl" --read-only
```

Then give the agent the skill so it knows when to call it:

```bash
mkdir -p ~/.claude/skills && cp -r skill/check-agent ~/.claude/skills/
```

`skill/check-agent/SKILL.md` tells the agent to check itself before its first
source edit, after any error, and before it finishes, and how to turn its own
steps into the action tokens that `queries/09_check_me.cypher` expects.

## Try it by hand

```bash
python -m checkagent check --actions "search view create run_repro! edit run_repro"
```

```
[GREEN]  after 6 steps: R1E1T0P1|run_repro|X0
  just ran a script; reproduced the bug, source edited; last output clean
  odds vs this task's base rate: +10.4 pts  (95% CI +8.2 pts .. +12.7 pts; 3803 runs, 191 tasks)
  what runs that got here did next (best first):
    other      -> R1E1T0P1|other|X0          +13.4 pts  ...
    submit     -> R1E1T0P1|submit|X0         +11.7 pts  ...
```

The CLI runs the same Cypher the agent sends over MCP, then checks that the
state key Cypher computed matches the Python grammar (`checkagent/grammar.py`).

## Any other MCP host

The server is plain MCP over stdio. For a JSON config (Claude Desktop, Cursor, ...):

```json
{
  "mcpServers": {
    "checkagent": {
      "command": "relate",
      "args": ["serve", "--mcp", "stdio", "--database", "/abs/path/check-agent/data/atlas.rl", "--read-only"]
    }
  }
}
```
