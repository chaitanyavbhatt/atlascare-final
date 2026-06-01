"""
Verify Connnection to GROQ
"""
from dotenv import load_dotenv
import os
import sys
import json
from openai import OpenAI

load_dotenv()

BASE_URL = os.environ.get("GROQ_BASE_URL")
MODEL = os.environ.get("LLM_REASONING_MODEL")
API_KEY = os.environ.get("GROQ_API_KEY")

if not API_KEY:
    sys.exit("GROQ_API_KEY is not set.")

client = OpenAI(api_key=API_KEY, base_url=BASE_URL)


def test_connectivity():
    print(f"Testing - Step 1 of 2: Connectivity check against '{MODEL}' ...")
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{
            "role": "user", 
            "content": "Hi Groq how are you?"}],
        temperature=0,
        max_tokens=10,
    )
    text = (resp.choices[0].message.content or "").strip()
    print(f"reply: {text!r}")
    if not text:
        sys.exit("FAIL: empty response")
    print("PASS\n")


def test_tool_calling():
    print("Testing - Step 2 of 2: Tool-calling check...")
    tools = [{
        "type": "function",
        "function": {
            "name": "get_order_status",
            "description": "Look up status and tracking detail for a customer order.",
            "parameters": {
                "type": "object",
                "properties": {
                    "order_id": {"type": "string", "description": "e.g. ORD-78321"},
                },
                "required": ["order_id"],
            },
        },
    }]
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": "Where is my order ORD-78321?"}],
        tools=tools,
        tool_choice="auto",
        temperature=0,
    )
    msg = resp.choices[0].message
    if not msg.tool_calls:
        sys.exit(f"FAIL: model returned text instead of a tool call: {msg.content!r}")
    call = msg.tool_calls[0]
    args = json.loads(call.function.arguments)
    print(f"model requested: {call.function.name}({args})")
    print("PASS - tool calling works\n")


if __name__ == "__main__":
    test_connectivity()
    test_tool_calling()
    print("All checks passed. Groq is connected.")