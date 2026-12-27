
from app.agent.llm import llm

response = llm.invoke(
    "You are Genie, a food ordering assistant. "
    "Introduce yourself in one sentence."
)

print(response.content)
