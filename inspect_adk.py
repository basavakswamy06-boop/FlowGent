import os
import sys
from dotenv import load_dotenv
load_dotenv(r"c:\Users\shivk\shopping-agent\.env")

sys.path.append(r"c:\Users\shivk\shopping-agent\backend")

from google.adk import Agent, Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory import InMemoryMemoryService
from google.genai import types

session_service = InMemorySessionService()
session_service.create_session_sync(app_name="shopping_advisor", user_id="user_123", session_id="sess_123")

memory_service = InMemoryMemoryService()

# Test using gemini-flash-lite-latest
test_agent = Agent(
    name="test_agent",
    model="gemini-flash-lite-latest",
    instruction="You are a helpful assistant."
)

runner = Runner(
    app_name="shopping_advisor",
    agent=test_agent,
    session_service=session_service,
    memory_service=memory_service
)

content = types.Content(role="user", parts=[types.Part(text="Hello!")])

print("Running...")
try:
    events = list(runner.run(user_id="user_123", session_id="sess_123", new_message=content))
    print("Success! Events count:", len(events))
    for e in events:
        if hasattr(e, 'content') and e.content:
            for part in e.content.parts:
                if part.text:
                    print("Response:", part.text)
except Exception as e:
    print("Error details:", e)
