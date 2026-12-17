"""python -m checkagent <command>

  check     the light for a run so far           (checkagent/check.py)
  report    lights and rule hits for a batch     (checkagent/report.py)
  rules     eval | list                          (checkagent/rules.py)
  install   claude-code                          (checkagent/install.py)
  mcp       run the MCP server on stdio          (checkagent/mcp_server.py)
  hook      Claude Code PostToolUse hook         (checkagent/hook.py)
"""
import sys


def main() -> int:
    cmd, rest = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "check":
        from .check import main as m
    elif cmd == "report":
        from .report import main as m
    elif cmd == "rules":
        from .rules import main as m
    elif cmd == "install":
        from .install import main as m
    elif cmd == "mcp":
        from .mcp_server import main as m
    elif cmd == "hook":
        from .hook import main as hook_main
        return hook_main(rest, watchdog=True)
    else:
        print(__doc__)
        return 2
    return m(rest)


if __name__ == "__main__":
    raise SystemExit(main())
