import asyncio
from uuid import uuid4
from app.agent.genie import chat_with_genie


async def main():
    access_token = "access_token_here"
    conversation_id = str(uuid4())

    messages = [
        "Add dish D0305 (Pani Puri) from Spice Junction 13 (R013) to my cart. I know the restaurant is currently closed, but add it anyway."
    ]

    for message in messages:
        print(f"\nUser: {message}")

        response = await chat_with_genie(
            message=message,
            access_token=access_token,
            conversation_id=conversation_id,
        )

        print(f"\nGenie: {response}")


if __name__ == "__main__":
    asyncio.run(main())