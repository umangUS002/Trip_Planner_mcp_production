import os
from dotenv import load_dotenv

load_dotenv()

from langchain_groq import ChatGroq

GROQ_API_KEY = os.getenv("GROQ_API_KEY") or ""
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY") or ""
AVIATION_STACK_API_KEY = (
    os.getenv("AVIATION_STACK_API_KEY")
    or os.getenv("AVIATIONSTACK_API_KEY")
    or os.getenv("AVIATION_API_KEY")
    or ""
)
OPENWEATHER_API_KEY = os.getenv("OPENWEATHER_API_KEY") or ""
DATABASE_URL = os.getenv("DATABASE_URL") or ""


def get_llm():
    return ChatGroq(
        model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        api_key=os.getenv("GROQ_API_KEY"),
        temperature=0.2,
        max_tokens=800,
    )