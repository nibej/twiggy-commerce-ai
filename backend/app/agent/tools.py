
import os

from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient

load_dotenv()


MCP_SERVER_URL = os.getenv(
    "MCP_SERVER_URL",
    "http://127.0.0.1:8000/mcp/",
)


async def get_genie_tools(access_token: str):
    """
    Connect to the existing Twiggy MCP server
    using the authenticated user's JWT token.

    Returns the MCP tools available to the Genie agent.
    """

    if not access_token:
        raise ValueError("User access token is required")

    client = MultiServerMCPClient(
        {
            "twiggy": {
                "transport": "http",
                "url": MCP_SERVER_URL,
                "headers": {
                    "Authorization": f"Bearer {access_token}"
                },
            }
        }
    )

    tools = await client.get_tools()

    if not tools:
        raise RuntimeError("No MCP tools were discovered")

    return tools