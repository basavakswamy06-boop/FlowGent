import os
import sys
from dotenv import load_dotenv
load_dotenv(r"c:\Users\shivk\shopping-agent\.env")

from google import genai

client = genai.Client(api_key=os.getenv("GOOGLE_API_KEY"))

print("Listing models...")
try:
    models = list(client.models.list())
    print(f"Found {len(models)} models:")
    for m in models:
        print(f"- {m.name}")
except Exception as e:
    print("Error listing models:", e)
