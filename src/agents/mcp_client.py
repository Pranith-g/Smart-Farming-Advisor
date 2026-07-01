import asyncio
import os
import sys
from typing import Dict, Any, Optional
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class MCPClientManager:
    def __init__(self):
        self.sessions: Dict[str, ClientSession] = {}
        self.exit_stack = None
        self._loop = None

    async def connect_server(self, name: str, script_path: str):
        """
        Starts an MCP server in a subprocess and establishes a ClientSession.
        """
        # Resolve script path absolute location
        abs_script_path = os.path.abspath(script_path)
        
        # Use the current python executable (guarantees venv packages are available)
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-u", abs_script_path],
            env=os.environ.copy()
        )

        try:
            # We manage stdio client life cycle
            transport = stdio_client(server_params)
            read_stream, write_stream = await transport.__aenter__()
            session = ClientSession(read_stream, write_stream)
            await session.__aenter__()
            
            # Initialize the session
            await session.initialize()
            
            self.sessions[name] = session
            print(f"Successfully connected to MCP Server '{name}' via Stdio.")
        except Exception as e:
            print(f"Failed to connect to MCP Server '{name}' at {abs_script_path}: {e}")
            raise e

    async def call_tool(self, server_name: str, tool_name: str, arguments: Dict[str, Any]) -> str:
        """
        Invokes a tool on a specific connected MCP server.
        """
        session = self.sessions.get(server_name)
        if not session:
            return f"Error: MCP Server '{server_name}' is not connected."

        try:
            result = await session.call_tool(tool_name, arguments=arguments)
            # FastMCP returns results containing content blocks
            if hasattr(result, 'content') and result.content:
                return "\n".join([block.text for block in result.content if hasattr(block, 'text')])
            return str(result)
        except Exception as e:
            return f"Error calling tool '{tool_name}' on server '{server_name}': {str(e)}"

    async def close_all(self):
        """
        Cleans up and shuts down all connected MCP server sessions.
        """
        for name, session in list(self.sessions.items()):
            try:
                await session.__aexit__(None, None, None)
                print(f"Closed session for MCP Server '{name}'.")
            except Exception as e:
                print(f"Error closing session for '{name}': {e}")
        self.sessions.clear()

# Global Client Manager helper to simplify usage and prevent duplicate registries due to import path mismatches
if not hasattr(sys, "_mcp_client_manager"):
    sys._mcp_client_manager = MCPClientManager()

def get_mcp_manager() -> MCPClientManager:
    return sys._mcp_client_manager

