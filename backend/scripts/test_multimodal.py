import os, sys, time, json, mimetypes
from dotenv import load_dotenv
from google import genai
from google.genai import types
load_dotenv()

MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash"]
PROMPT = """You are the intake system for a wholesale shop in Pakistan.
The input is a customer's order (voice note or photo of a handwritten list, in Urdu, Roman Urdu or English).
Return ONLY JSON: {"transcript": "...", "customer": "...", "items": [{"name": "...", "quantity": 0}], "confidence": "high|medium|low"}
If a field is unclear, use null. Do not guess."""

path = sys.argv[1]
mime = {".mp3": "audio/mp3", ".wav": "audio/wav", ".m4a": "audio/mp4",
        ".ogg": "audio/ogg", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(
        os.path.splitext(path)[1].lower()) or mimetypes.guess_type(path)[0]
data = open(path, "rb").read()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"),
    http_options=types.HttpOptions(timeout=40000, retry_options=types.HttpRetryOptions(attempts=1)))
for m in MODELS:
    t = time.time()
    try:
        r = client.models.generate_content(
            model=m,
            contents=[types.Part.from_bytes(data=data, mime_type=mime), PROMPT],
            config=types.GenerateContentConfig(response_mime_type="application/json"))
        print(f"{m} OK in {time.time()-t:.1f}s")
        print(json.dumps(json.loads(r.text), indent=2, ensure_ascii=False))
        break
    except Exception as e:
        print(f"{m} FAILED: {type(e).__name__} {str(e)[:80]}")
