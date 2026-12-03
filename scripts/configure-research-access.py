"""Provision a private local research token; never print or rotate its value."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"backend"))
from app.security.operator_access import provision_operator_token

if __name__ == "__main__":
    result = provision_operator_token()
    print("Owner research access:", "created" if result["created"] else "existing token preserved")
    print("Private file:", result["path"])
    print("Restart the local server to load it. Read the file locally for the operator field; never commit or share it.")
