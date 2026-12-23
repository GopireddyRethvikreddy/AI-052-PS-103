
from fastapi import FastAPI

app = FastAPI(title="AI-052-PS-103 Tutoring Marketplace")

@app.get("/")
def home():
    return {
        "project": "Online Tutoring Marketplace",
        "status": "Live",
        "features": [
            "Tutor Registration",
            "Student Registration",
            "Session Matching",
            "Session Cancellation",
            "Tutor Payouts"
        ]
    }

@app.get("/api/status")
def status():
    return {"status": "running"}
