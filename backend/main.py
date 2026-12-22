from fastapi import FastAPI

app = FastAPI(title="OnMyWay")


@app.get("/api/health")
def health():
    return {"status": "ok"}
