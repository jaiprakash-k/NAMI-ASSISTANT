# pip install requests python-dotenv

import os
import json
import uuid
import requests
import sys
from typing import Optional
from dotenv import load_dotenv

# Load env from parent directory or current
load_dotenv() 

BRIDGE_SHARED_SECRET = os.getenv("BRIDGE_SHARED_SECRET")
BRIDGE_URL = os.getenv("BRIDGE_URL", "http://127.0.0.1:3000")

def send_write_to_vscode(
    code: str, 
    filename: Optional[str] = None, 
    overwrite: bool = False, 
    cursor_insert: bool = False
) -> dict:
    """
    Sends a 'write_code' command to the Nami Bridge.
    """
    if not BRIDGE_SHARED_SECRET:
         raise ValueError("BRIDGE_SHARED_SECRET not  found in environment.")

    url = f"{BRIDGE_URL}/command"
    
    payload = {
        "action": "write_code",
        "code": code,
        "filename": filename,
        "overwrite": overwrite,
        "cursor_insert": cursor_insert,
        "id": str(uuid.uuid4())
    }
    
    headers = {
        "Content-Type": "application/json",
        "X-BRIDGE-SECRET": BRIDGE_SHARED_SECRET
    }
    
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=15)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.ConnectionError:
        raise ConnectionError(f"Could not connect to Bridge at {BRIDGE_URL}. Is bridge_server.py running?")
    except requests.exceptions.RequestException as e:
        raise RuntimeError(f"Bridge HTTP Request failed: {e}")

if __name__ == "__main__":
    # Demo CLI usage
    import argparse
    
    parser = argparse.ArgumentParser(description="Send code to Nami Bridge")
    parser.add_argument("--file", help="Read code from file")
    parser.add_argument("--stdin", action="store_true", help="Read code from stdin")
    parser.add_argument("--target", help="Target filename in VS Code")
    parser.add_argument("--overwrite", action="store_true", help="Allow overwrite")
    parser.add_argument("--cursor", action="store_true", help="Insert at cursor")
    
    args = parser.parse_args()
    
    code = ""
    if args.file:
        with open(args.file, "r") as f:
            code = f.read()
    elif args.stdin:
        code = sys.stdin.read()
    else:
        print("Error: Must specify --file or --stdin")
        sys.exit(1)
        
    try:
        print(f"Sending to {BRIDGE_URL}...")
        res = send_write_to_vscode(code, filename=args.target, overwrite=args.overwrite, cursor_insert=args.cursor)
        print("Result:", json.dumps(res, indent=2))
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)
