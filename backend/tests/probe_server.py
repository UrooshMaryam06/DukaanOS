import subprocess
import time
import urllib.request
import json
import sys

def probe():
    print("Starting uvicorn server on port 8000...")
    cmd = [r"backend\venv\Scripts\python.exe", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000"]
    env = dict(**sys.path_importer_cache)
    import os
    env = os.environ.copy()
    env["PYTHONPATH"] = "backend"
    
    proc = subprocess.Popen(cmd, env=env)
    try:
        # Wait for server to start
        time.sleep(3)
        base = "http://127.0.0.1:8000"
        
        # 1. Probe GET /
        req_obj = urllib.request.Request(f"{base}/", headers={"Accept": "text/html"})
        req = urllib.request.urlopen(req_obj, timeout=5)
        html = req.read().decode("utf-8")
        assert req.status == 200, f"Expected 200, got {req.status}"
        assert "DukaanOS" in html, "DukaanOS not in HTML"
        assert "Ahmed General Store" in html, "Ahmed General Store not in HTML"
        print("✅ GET / returns 200 OK with Ahmed General Store & DukaanOS UI")

        # 2. Probe GET /api/v2/state
        req = urllib.request.urlopen(f"{base}/api/v2/state", timeout=5)
        state_data = json.loads(req.read().decode("utf-8"))
        assert req.status == 200
        assert "orders" in state_data and "products" in state_data
        cash_val = state_data.get('cash') if isinstance(state_data.get('cash'), (int, float)) else state_data.get('cash', {}).get('cash_on_hand', 0)
        print(f"✅ GET /api/v2/state returns 200 OK ({len(state_data['orders'])} orders, {len(state_data['products'])} products, Rs. {cash_val:,.0f} cash)")

        # 3. Probe POST /api/auth/demo-login
        post_req = urllib.request.Request(
            f"{base}/api/auth/demo-login",
            data=b"{}",
            headers={"Content-Type": "application/json"}
        )
        res = urllib.request.urlopen(post_req, timeout=5)
        demo_data = json.loads(res.read().decode("utf-8"))
        assert demo_data["status"] == "success"
        print(f"✅ POST /api/auth/demo-login returns 200 OK (Token: {demo_data['token'][:15]}..., Shop: {demo_data['shop']['name']})")

        # 4. Probe POST /api/copilot/chat
        chat_req = urllib.request.Request(
            f"{base}/api/copilot/chat",
            data=json.dumps({"message": "Aaj kitni sale hui?"}).encode("utf-8"),
            headers={"Content-Type": "application/json"}
        )
        chat_res = urllib.request.urlopen(chat_req, timeout=15)
        chat_data = json.loads(chat_res.read().decode("utf-8"))
        assert "reply" in chat_data
        print(f"✅ POST /api/copilot/chat returns 200 OK: \"{chat_data['reply'][:60]}...\"")

        print("\n🎉 ALL LIVE SERVER PROBES PASSED 100%!")

    finally:
        proc.terminate()
        proc.wait()
        print("Server terminated successfully.")

if __name__ == "__main__":
    probe()
