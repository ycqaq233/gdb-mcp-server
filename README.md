# GDB MCP Server

A Model Context Protocol (MCP) server that wraps GDB with pwndbg, enabling AI coding agents to perform dynamic binary debugging through structured tool calls.

## Features

- **pwndbg integration** — Full register dumps, colorized disassembly, stack layout, and backtrace on every stop event
- **5 MCP tools** — `start_debugging`, `send_gdb_command`, `interrupt`, `stop_debugging`, `run_shell_command`
- **Buffer drain** — Automatically captures delayed pwndbg context output to prevent response pollution
- **Host shell access** — `run_shell_command` for installing missing libraries or inspecting the environment
- **Multi-plugin support** — Compatible with pwndbg, GEF, and peda prompts

## Installation

```bash
pip install -r requirements.txt
```

Requires GDB with pwndbg installed on the host:

```bash
# Debian/Ubuntu/Kali
apt install gdb
# Install pwndbg
git clone https://github.com/pwndbg/pwndbg ~/pwndbg
cd ~/pwndbg && ./setup.sh

# macOS
brew install gdb pwndbg/tap/pwndbg-gdb
```

## MCP Configuration

Add to your MCP client configuration (e.g., `mcp.json` or Claude Code config):

```json
{
  "mcpServers": {
    "gdb-debugger": {
      "command": "python",
      "args": ["/path/to/gdb_mcp_server.py"]
    }
  }
}
```

## Tools Reference

| Tool | Description |
|------|-------------|
| `start_debugging` | Launch GDB. Pass `"gdb ./binary"`, `"gdb -p <PID>"`, or `"gdb -x script.gdb ./binary"` |
| `send_gdb_command` | Send any GDB/pwndbg command (`break`, `run`, `stepi`, `x/32bx`, `disas`, `bt`, etc.) |
| `interrupt` | Send Ctrl+C to pause a running target |
| `stop_debugging` | End the session and clean up |
| `run_shell_command` | Run shell commands on the host (e.g., `ldd`, `apt install`) |

## Usage Example

```
1. start_debugging("gdb ./notepad")
2. send_gdb_command("break main")
3. send_gdb_command("run")
   → Returns full context: registers, disassembly, stack, backtrace
4. send_gdb_command("stepi")
   → Single-step with updated context
5. send_gdb_command("x/s 0x401000")
   → Examine string at address
6. send_gdb_command("continue")
7. interrupt()
   → Pause if stuck
8. stop_debugging()
```

## Architecture

```
AI Agent → MCP Tool Call → gdb_mcp_server.py → pexpect → GDB (pwndbg)
                                            ↓
                                     subprocess (shell commands)
```

The server uses `pexpect` to spawn a GDB process and communicates via `sendline`/`expect`. After each command, a buffer drain step captures any delayed pwndbg context output to ensure each response is self-contained.

## License

MIT
