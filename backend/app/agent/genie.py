import asyncio

from langchain.agents import create_agent
from langchain_core.messages import HumanMessage

from app.agent.llm import llm
from app.agent.prompts import GENIE_SYSTEM_PROMPT
from app.agent.tools import get_genie_tools


# Store agents and conversation history separately per conversation.
_conversations = {}


async def get_genie_agent(
    access_token: str,
    conversation_id: str,
):
    """
    Create or retrieve a Genie agent for a conversation.

    Each conversation is bound to the JWT used to initialize
    its authenticated MCP tools.
    """

    if not access_token:
        raise ValueError("Access token is required")

    if not conversation_id:
        raise ValueError("Conversation ID is required")

    if conversation_id not in _conversations:

        tools = await get_genie_tools(access_token)

        agent = create_agent(
            model=llm,
            tools=tools,
            system_prompt=GENIE_SYSTEM_PROMPT,
        )

        _conversations[conversation_id] = {
            "agent": agent,
            "access_token": access_token,
            "messages": [],
            "lock": asyncio.Lock(),
        }

    conversation = _conversations[conversation_id]

    if conversation["access_token"] != access_token:
        raise ValueError(
            "Conversation does not belong to this user"
        )

    return conversation


async def chat_with_genie(
    message: str,
    access_token: str,
    conversation_id: str,
    usage_callback=None,
):
    """
    Send a message to Genie while preserving conversation history.
    """

    conversation = await get_genie_agent(
        access_token=access_token,
        conversation_id=conversation_id,
    )

    async with conversation["lock"]:

        agent = conversation["agent"]

        # Include previous user messages, AI responses and tool results.
        conversation_messages = (
            conversation["messages"] + [
                HumanMessage(content=message)
            ]
        )

        invoke_config = (
            {"callbacks": [usage_callback]}
            if usage_callback is not None
            else None
        )

        response = await agent.ainvoke(
            {
                "messages": conversation_messages
            },
            config=invoke_config,
        )

        new_messages = response.get("messages", [])[len(conversation_messages):]

        for message in new_messages:
            if getattr(message, "tool_calls", None):
                for tool_call in message.tool_calls:
                    print(
                        f"[GENIE TOOL CALL] "
                        f"{tool_call.get('name')} "
                        f"{tool_call.get('args')}"
                    )

        messages = response.get("messages", [])

        if not messages:
            return "Sorry, I couldn't generate a response."

        # Save the complete conversation, including tool interactions.
        conversation["messages"] = messages

        # Normalize LangChain content blocks into a plain string.
        content = messages[-1].content

        if isinstance(content, str):
            return content

        if isinstance(content, list):
            text_parts = []

            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text_parts.append(block.get("text", ""))

            return "\n".join(part for part in text_parts if part)

        return str(content)
