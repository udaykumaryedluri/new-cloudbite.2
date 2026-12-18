"""Local development runner for CloudBite India (in-memory DynamoDB/SNS simulation)."""

from __future__ import annotations

import os

os.environ.setdefault("FLASK_ENV", "development")
os.environ.setdefault("STORAGE_BACKEND", "memory")
os.environ.setdefault("SNS_BACKEND", "memory")

from app import create_app  # noqa: E402

app = create_app("development")

if __name__ == "__main__":
    print("CloudBite India running at http://127.0.0.1:5000/login")
    app.run(host="127.0.0.1", port=5000, debug=True, use_reloader=False, threaded=True)
