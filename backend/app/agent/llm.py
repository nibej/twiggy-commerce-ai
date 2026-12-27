# import os

# from dotenv import load_dotenv
# from langchain_openai import ChatOpenAI

# load_dotenv()
from langchain_core.callbacks import BaseCallbackHandler

class TokenUsageCallback(BaseCallbackHandler):
    """Collect token usage reported by each completed Gemini model call."""

    def __init__(self):
        self.input_tokens = 0
        self.output_tokens = 0
        self.total_tokens = 0
        self.llm_calls = 0
        self.calls_with_usage = 0

    def on_llm_end(self, response, **kwargs):
        self.llm_calls += 1
        usage = None

        # ChatGoogleGenerativeAI normally exposes usage on the AIMessage.
        for generation_group in (getattr(response, "generations", None) or []):
            for generation in generation_group:
                message = getattr(generation, "message", None)
                usage = getattr(message, "usage_metadata", None)
                if usage:
                    break
            if usage:
                break

        # Fallback for provider / LangChain versions exposing token_usage
        # through llm_output instead of message.usage_metadata.
        if not usage:
            llm_output = getattr(response, "llm_output", None) or {}
            usage = (
                llm_output.get("token_usage")
                or llm_output.get("usage_metadata")
                or {}
            )

        if not usage:
            return

        input_count = usage.get("input_tokens", usage.get("prompt_tokens", 0)) or 0
        output_count = usage.get("output_tokens", usage.get("completion_tokens", 0)) or 0
        total_count = usage.get("total_tokens", input_count + output_count) or 0

        self.input_tokens += int(input_count)
        self.output_tokens += int(output_count)
        self.total_tokens += int(total_count)
        self.calls_with_usage += 1

    def as_dict(self):
        return {
            "llm_calls": self.llm_calls,
            "calls_with_usage": self.calls_with_usage,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "usage_complete": self.llm_calls > 0 and self.calls_with_usage == self.llm_calls,
        }

# OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
# OPENAI_MODEL = os.getenv(
#     "OPENAI_MODEL",
#     "gpt-4.1-mini",
# )

# if not OPENAI_API_KEY:
#     raise ValueError("OPENAI_API_KEY is missing from .env")

# llm = ChatOpenAI(
#     model=OPENAI_MODEL,
#     api_key=OPENAI_API_KEY,
#     temperature=0,
#     max_retries=2,
# )


# import os

# from dotenv import load_dotenv
# from langchain_groq import ChatGroq
# import asyncio
# from langchain_core.tools import tool
from langchain_core.callbacks import BaseCallbackHandler

# load_dotenv()

# GROQ_API_KEY = os.getenv("GROQ_API_KEY")
# GROQ_MODEL = os.getenv(
#     "GROQ_MODEL",
#     "openai/gpt-oss-120b",
# )

# if not GROQ_API_KEY:
#     raise ValueError("GROQ_API_KEY is missing from .env")


# llm = ChatGroq(
#     model=GROQ_MODEL,
#     api_key=GROQ_API_KEY,
#     temperature=0,
#     max_retries=2,
# )


# @tool
# def get_menu(restaurant_id: str, page: int = 1, page_size: int = 20):
#     """Get menu items for a restaurant."""
#     return {
#         "restaurant_id": restaurant_id,
#         "page": page,
#         "page_size": page_size,
#     }


# async def test_tool_call():
#     test_llm = llm.bind_tools([get_menu])

#     response = await test_llm.ainvoke(
#         "Get the menu for restaurant R089. Use page 1 and page size 20."
#     )

#     print("Response:", response.content)
#     print("Tool calls:", response.tool_calls)


# if __name__ == "__main__":
#     asyncio.run(test_tool_call())



import os

from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
import asyncio
from langchain_core.tools import tool
from langchain_core.callbacks import BaseCallbackHandler
load_dotenv()

GOOGLE_API_KEY = os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-2.5-flash",
)

if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY is missing from .env")

llm = ChatGoogleGenerativeAI(
    model=GEMINI_MODEL,
    google_api_key=GOOGLE_API_KEY,
    max_retries=2,
)

@tool
def get_menu(
    restaurant_id: str,
    page: int = 1,
    page_size: int = 20
):
    """Get menu items for a restaurant."""
    return {
        "restaurant_id": restaurant_id,
        "page": page,
        "page_size": page_size,
    }


async def test_tool_call():
    test_llm = llm.bind_tools([get_menu])

    response = await test_llm.ainvoke(
        "Get the menu for restaurant R089. "
        "Use page 1 and page size 20."
    )

    print("Tool calls:", response.tool_calls)

    if not response.tool_calls:
        print("FAILED: No tool call generated.")
        return

    for call in response.tool_calls:
        print("Tool name:", call["name"])
        print("Arguments:", call["args"])


if __name__ == "__main__":
    asyncio.run(test_tool_call())