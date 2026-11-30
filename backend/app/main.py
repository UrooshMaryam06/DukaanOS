from fastapi import FastAPI

app = FastAPI(title="DukaanOS")

@app.get("/health")
def health():
    return {"status": "ok"}
