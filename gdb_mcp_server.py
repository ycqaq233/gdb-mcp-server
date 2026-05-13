import sys
import time
import pexpect
from fastmcp import FastMCP

mcp = FastMCP("GDB-MCP-Server")


class GDBManager:
    def __init__(self):
        self.child = None
        self.timeout_message = "[MCP Info] Execution timed out (likely running)."

    def _drain_buffer(self, delay=0.3):
        """Drain residual output in buffer (e.g. pwndbg context arriving after prompt)"""
        time.sleep(delay)
        try:
            extra = self.child.read_nonblocking(size=65536, timeout=0.5)
            return extra if extra else ""
        except Exception:
            return ""

    def start(self, command="gdb"):
        """Launch GDB process and configure environment"""
        if self.child and self.child.isalive():
            self.child.close()

        try:
            # Spawn GDB with utf-8 encoding
            self.child = pexpect.spawn(command, encoding='utf-8', timeout=5)

            # 1. Wait for startup to complete, capture clean banner
            try:
                self.child.expect([r'\(gdb\)', r'pwndbg>', r'gef>', r'gdb-peda\$', r'\$'], timeout=5)
                startup_msg = self.child.before
            except pexpect.TIMEOUT:
                startup_msg = self.child.before if self.child.before else "GDB started (no prompt detected yet)"

            # 2. Drain post-startup pwndbg output (loaded commands, tip of the day, etc.)
            startup_msg += self._drain_buffer(delay=0.5)

            # 3. Send initialization commands and consume their echoes
            init_cmds = [
                "set pagination off",
                "set confirm off",
                "set width 0",
                "set height 0"
            ]

            for cmd in init_cmds:
                self.child.sendline(cmd)
                try:
                    self.child.expect([r'\(gdb\)', r'pwndbg>', r'gef>', r'gdb-peda\$', r'\$'], timeout=1)
                except pexpect.TIMEOUT:
                    pass

            return f"GDB Started successfully.\nCommand: {command}\n\nInitial Output:\n{startup_msg}"

        except Exception as e:
            if self.child:
                self.child.close()
                self.child = None
            return f"Failed to start GDB: {str(e)}"

    def execute(self, cmd, timeout=10):
        """Execute a command and return output"""
        if not self.child or not self.child.isalive():
            return "Error: GDB is not running. Please use start_debugging first."

        self.child.sendline(cmd)

        try:
            index = self.child.expect(
                [r'\(gdb\)', r'pwndbg>', r'gef>', r'gdb-peda\$'],
                timeout=timeout
            )
            output = self.child.before

            # Fix: drain delayed pwndbg context output
            output += self._drain_buffer(delay=0.3)

            return output

        except pexpect.TIMEOUT:
            current_output = self.child.before if self.child.before else ""
            return f"{current_output}\n\n{self.timeout_message}"

        except Exception as e:
            return f"Error executing command: {str(e)}"

    def interrupt(self):
        """Send SIGINT (Ctrl+C)"""
        if not self.child or not self.child.isalive():
            return "Error: GDB not running"

        self.child.sendintr()

        try:
            self.child.expect([r'\(gdb\)', r'pwndbg>', r'gef>', r'gdb-peda\$', r'\$'], timeout=2)
            output = self.child.before

            # Fix: drain residual output
            output += self._drain_buffer(delay=0.3)

            return f"Interrupted.\n{output}"
        except pexpect.TIMEOUT:
            return "Signal sent, but GDB prompt did not appear immediately."

    def stop(self):
        """End the debugging session"""
        if self.child:
            self.child.close()
            self.child = None
        return "GDB Session ended."


gdb = GDBManager()


@mcp.tool()
def run_shell_command(command: str, timeout: int = 10):
    """
    Execute a system shell command on the MCP server host.

    Run host commands like `ps`, `ls`, `grep`, or `apt install` to
    install missing libraries needed by a target binary.

    Args:
        command: Full shell command string (e.g. "ps aux | grep my_process").
        timeout: Timeout in seconds, default 10.

    Returns:
        Combined stdout, stderr, and exit code.
    """
    try:
        import subprocess

        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=timeout
        )

        output = f"Command: {command}\n"
        output += f"Exit Code: {result.returncode}\n\n"

        if result.stdout:
            output += f"STDOUT:\n{result.stdout}\n"

        if result.stderr:
            output += f"STDERR:\n{result.stderr}\n"

        return output.strip()

    except subprocess.TimeoutExpired as e:
        output = f"Command: {command}\n"
        output += f"Error: Execution timed out after {timeout} seconds.\n"
        if e.stdout:
            output += f"\nPartial STDOUT:\n{e.stdout.decode('utf-8', errors='ignore')}\n"
        if e.stderr:
            output += f"\nPartial STDERR:\n{e.stderr.decode('utf-8', errors='ignore')}\n"
        return output

    except Exception as e:
        return f"Error executing shell command: {str(e)}"


@mcp.tool()
def start_debugging(command: str = "gdb"):
    """
    Start a new GDB debugging session.

    First step for debugging. Launches a GDB process and establishes
    a communication pipe. Supports local, attach, and remote modes.

    Args:
        command: Full GDB launch command.
            - "gdb ./my_program" — local debugging (recommended)
            - "gdb -x script.gdb ./my_program" — auto-execute GDB script
            - "gdb -p <PID>" — attach to running process
            - "gdb" — start empty, then send `target remote <host>:<port>`
    """
    return gdb.start(command)


@mcp.tool()
def send_gdb_command(command: str, timeout: int = 10):
    """
    Send a command to the GDB session or stdin to the debugged program.

    Core bidirectional interaction tool. Supports all standard GDB/pwndbg
    commands and can forward input to the target program.

    Capabilities:
    1. GDB commands: `break main`, `stepi`, `print x`, `disas`, `bt`, etc.
    2. Program input: when the target is waiting on stdin, content sent here
       is forwarded to the program.

    Args:
        command: Command string or input data for the target.
        timeout: Timeout in seconds. Timeouts during long operations (continue)
                 are normal and return any output received so far.
    """
    return gdb.execute(command, timeout)


@mcp.tool()
def interrupt():
    """
    Send SIGINT (Ctrl+C) to the GDB process.

    Use when the target program is running (e.g. after `continue`)
    and you want to pause it to inspect state.
    """
    return gdb.interrupt()


@mcp.tool()
def stop_debugging():
    """
    Terminate the current GDB debugging session.

    Closes the GDB process and cleans up resources.
    To only pause the program, use interrupt() instead.
    """
    return gdb.stop()


if __name__ == "__main__":
    mcp.run(transport="stdio")
