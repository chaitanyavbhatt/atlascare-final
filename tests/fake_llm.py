"""
Fake LLM: A tiny scripted fake LLM for deterministic agent tests.
 - Idea is to mimic OpenAI/Groq response shape and pre-scripted responses, so methods can be tested without network calls.
 - Removes non-deterministic LLM from testing to ensure smooth testing of dunctionality
"""

import json
from typing import Any
from types import SimpleNamespace as NS

def tool_call(call_id: str, name: str, arguments: dict):
    return NS(id=call_id, type="function",
              function=NS(name=name, arguments=json.dumps(arguments)))


def says_tools(*calls):
    """A model turn that requests one or more tool calls."""
    #Mimic Groq/OpenAI Response structure
    return NS(choices=[NS(message=NS(content=None, tool_calls=list(calls)))])


def says_text(text: str):
    """A model turn that returns a final text answer."""
    #Mimic Groq/OpenAI Response structure
    return NS(choices=[NS(message=NS(content=text, tool_calls=None))])


class FakeLLM:
    def __init__(self, responses: list[Any]):
        self.responses = list(responses)
        self.calls = []  # (role, had_tools, tool_choice)

    def chat(self, role, messages, tools=None, tool_choice=None, temperature=0.0):
        self.calls.append((role, tools is not None, tool_choice))
        if not self.responses:
            raise AssertionError("FakeLLM ran out of scripted responses")
        return self.responses.pop(0)
