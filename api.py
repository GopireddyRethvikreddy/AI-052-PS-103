
from fastapi import FastAPI
from fastapi.responses import HTMLResponse

app = FastAPI(title="Online Tutoring Marketplace")

@app.get("/", response_class=HTMLResponse)
def home():
    return """
    <html>
    <head>
    <title>AI-052-PS-103</title>
    <style>
    body {
        font-family: Arial;
        background: #f1f5f9;
        padding: 40px;
        color: #1e293b;
    }
    .card {
        background: white;
        padding: 25px;
        border-radius: 12px;
        margin: 15px 0;
    }
    </style>
    </head>
    <body>
    <h1>Online Tutoring Marketplace</h1>
    <p>AI-052-PS-103 Project Demonstration</p>
    <div class="card">
    <h2>Project Features</h2>
    <p>✓ Tutor Registration</p>
    <p>✓ Student Registration</p>
    <p>✓ Automated Session Matching</p>
    <p>✓ Session Cancellation</p>
    <p>✓ Tutor Reliability Tracking</p>
    <p>✓ Weekly Tutor Payouts</p>
    </div>
    <div class="card">
    <h2>Technology Stack</h2>
    <p>Python | FastAPI | SQLite | Pandas</p>
    <a href="/docs">Explore API Documentation</a>
    </div>
    </body>
    </html>
    """

@app.get("/api/status")
def status():
    return {
        "project": "AI-052-PS-103",
        "status": "running"
    }
