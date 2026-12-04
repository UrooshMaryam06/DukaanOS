import os, time
from dotenv import load_dotenv
from google import genai
load_dotenv()
c = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
for m in ["gemini-3.6-flash", "gemini-3.8-flash", "gemini-3.7-flash", "gemini-3.5-flash",
          "gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-2.5-flash-lite"]:
    t = time.time()
    try:
        c.models.generate_content(model=m, contents="say hi")
        print(m, "OK", round(time.time() - t, 1), "s", flush=True)
    except Exception as e:
        print(m, "FAILED", type(e).__name__, str(e)[:60], flush=True)
