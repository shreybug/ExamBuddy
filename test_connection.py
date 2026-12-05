import os
from dotenv import load_dotenv
from google import genai

# 1. Load secret variables from .env
load_dotenv()
api_key = os.getenv("GEMINI_API_KEY")

# 2. Initialize Gemini Client
client = genai.Client(api_key=api_key)

print("🚀 Sending test prompt to Gemini...")

try:
    # 3. Call the active flash model
    response = client.models.generate_content(
        model="gemini-3.5-flash",
        contents="Explain in one sentence what an API is."
    )
    
    # 4. Display result
    print("\n--- AI Response ---")
    print(response.text)
    print("-------------------")
    print("✅ Everything is working perfectly!")

except Exception as e:
    print(f"❌ Error: {e}")