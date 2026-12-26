"""The investigation tools for any MCP client, such as Claude Desktop: python -m mcp_server.cases"""
from engine.tools import create_server
from web.data import folder, load

if __name__ == "__main__":
    create_server(load(folder())[0]).run()
