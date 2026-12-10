"""Start the kirana agent: python run.py, then open http://127.0.0.1:8000"""
import os
import sys
from pathlib import Path

import uvicorn

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    if not (ROOT / "data" / "kirana.db").exists():
        import init_db
        init_db.main()
    port = int(os.environ.get("PORT", "8000"))
    print(f"Customer screen: http://127.0.0.1:{port}/customer")
    print(f"Owner screen:    http://127.0.0.1:{port}/")
    uvicorn.run("agent.app:app", host="127.0.0.1", port=port)
