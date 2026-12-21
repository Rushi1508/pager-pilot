"""Expose autosre.tools over MCP (stdio). Run: python -m autosre.mcp_server"""
from mcp.server.mcpserver import MCPServer
from autosre import tools

mcp = MCPServer("autosre")
for fn in tools.READ_TOOLS + tools.FIX_TOOLS:
    mcp.tool()(fn)

if __name__ == "__main__":
    mcp.run()

