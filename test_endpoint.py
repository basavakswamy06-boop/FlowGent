import requests
import json
import sys

url = "http://localhost:8080/recommend"
payload = {
    "message": "I need a high performance laptop under 90000 INR for coding.",
    "session_id": "test_session_abc"
}

print("Sending recommendation request...")
try:
    response = requests.post(url, json=payload, stream=True, timeout=120)
    print("Response Status Code:", response.status_code)
    print("Streaming response:")
    for chunk in response.iter_content(chunk_size=None, decode_unicode=True):
        if chunk:
            sys.stdout.write(chunk)
            sys.stdout.flush()
except Exception as e:
    print("\nError calling endpoint:", e)
