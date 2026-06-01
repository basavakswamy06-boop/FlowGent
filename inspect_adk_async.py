import os
import sys
import asyncio
from dotenv import load_dotenv
load_dotenv(r"c:\Users\shivk\shopping-agent\.env")

sys.path.append(r"c:\Users\shivk\shopping-agent\backend")

from google.adk import Agent, Runner
from google.adk.sessions import InMemorySessionService
from google.adk.memory import InMemoryMemoryService
from google.genai import types

async def main():
    session_service = InMemorySessionService()
    session_service.create_session_sync(app_name="shopping_advisor", user_id="user_123", session_id="sess_123")

    memory_service = InMemoryMemoryService()

    from agent import shopping_advisor_agent

    runner = Runner(
        app_name="shopping_advisor",
        agent=shopping_advisor_agent,
        session_service=session_service,
        memory_service=memory_service
    )

    content = types.Content(role="user", parts=[types.Part(text="I want a laptop under 80k for programming.")])

    print("Running async stream...")
    try:
        async for event in runner.run_async(user_id="user_123", session_id="sess_123", new_message=content):
            if hasattr(event, 'content') and event.content:
                for part in event.content.parts:
                    if part.text:
                        print(part.text, end="", flush=True)
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
