
import asyncio

from app.agent.tools import get_genie_tools


async def main():
    # Replace with a valid JWT from your existing login
    # or evaluation token endpoint.
    access_token = "acccess_token_here"

    tools = await get_genie_tools(access_token)

    print("\nDiscovered MCP tools:")

    for tool in tools:
        print(f"- {tool.name}")


if __name__ == "__main__":
    asyncio.run(main())
