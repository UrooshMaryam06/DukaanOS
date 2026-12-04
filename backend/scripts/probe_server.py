import subprocess
import time
import urllib.request
import sys
import os

python_exe = sys.executable
backend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

print(f"Starting uvicorn using {python_exe} in {backend_dir}...")
proc = subprocess.Popen(
    [python_exe, "-m", "uvicorn", "app.main:app", "--port", "8008"],
    cwd=backend_dir,
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE
)

try:
    time.sleep(2.5)
    print("Probing GET http://127.0.0.1:8008/api/state...")
    with urllib.request.urlopen("http://127.0.0.1:8008/api/state", timeout=3) as res:
        print(" -> Status:", res.status)
        data = res.read().decode("utf-8")
        print(" -> Data length:", len(data))

    print("Probing GET http://127.0.0.1:8008/app...")
    with urllib.request.urlopen("http://127.0.0.1:8008/app", timeout=3) as res:
        print(" -> Status:", res.status)
        html = res.read().decode("utf-8")
        print(" -> HTML title in page:", "<title>DukaanOS" in html)
        print(" -> HTML size:", len(html), "bytes")

    print("\n✅ LIVE SERVER PROBE SUCCEEDED PERFECTLY!")
finally:
    proc.terminate()
    proc.wait()
