import uvicorn
import sys
import os

if __name__ == "__main__":
    print("=" * 60)
    print("  FloodOps — AI Command Intelligence for Disaster Rescue")
    print("  Smart India Hackathon | Team 6 | PSIT Kanpur")
    print("=" * 60)
    print("\n[+] Starting FastAPI Application Server...")
    print("[+] Dashboard URL: http://localhost:8000")
    print("[+] API Docs URL:  http://localhost:8000/docs")
    print("[+] Press Ctrl+C to stop server.\n")

    uvicorn.run("backend.main:app", host="0.0.0.0", port=8000, reload=True)
