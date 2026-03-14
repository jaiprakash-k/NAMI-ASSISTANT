
import json
import ast
import re

raw_text = r"""{"mcp_list": [{"tool": "filesystem", "action": "create_folder", "args": {"path": "/Users/jaiprakash/react_project"}}, {"tool": "filesystem", "action": "write_file", "args": {"path": "/Users/jaiprakash/react_project/index.js", "content": "import React from 'react'; import ReactDOM from 'react-dom'; function App() { return <div>Hello, Student!</div>; } export default App;\n"}}, {"tool": "filesystem", "action": "write_file", "args": {"path": "/Users/jaiprakash/react_project/index.html", "content": "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"UTF-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1.0\"><title>Student\'s React Webpage</title></head><body><div id=\"root\"></div><script src=\"/Users/jaiprakash/react_project/index.js\"></script></body></html>\n"}}, "reply": "Created react project and generated index files."}"""

print(f"--- Raw Text ({len(raw_text)} chars) ---")
print(raw_text)

def test_json_loads(text):
    print("\n--- Testing json.loads ---")
    try:
        cleaned = text.replace("```json", "").replace("```", "").strip()
        res = json.loads(cleaned)
        print("SUCCESS")
        return res
    except Exception as e:
        print(f"FAILED: {e}")

def test_ast_eval(text):
    print("\n--- Testing ast.literal_eval ---")
    try:
        cleaned = text.replace("null", "None").replace("true", "True").replace("false", "False")
        # Ensure we don't mess up content logic too much, but for parsing check:
        match = re.search(r'(\{.*\})', cleaned.replace('\n', ' '), re.DOTALL)
        if match:
            candidate = match.group(1)
            print(f"Candidate for ast: {candidate[:100]}...")
            res = ast.literal_eval(candidate)
            print("SUCCESS")
            return res
        else:
            print("No regex match")
    except Exception as e:
        print(f"FAILED: {e}")


def test_json_loads_sanitized(text):
    print("\n--- Testing json.loads with Sanitization ---")
    try:
        # Simulate the fix: Replace \' with '
        sanitized = text.replace(r"\'", "'")
        cleaned = sanitized.replace("```json", "").replace("```", "").strip()
        res = json.loads(cleaned)
        print("SUCCESS (Sanitized)")
        return res
    except Exception as e:
        cleaned = text.replace(r"\'", "'").replace("```json", "").replace("```", "").strip()
        # Print context around failure if possible
        if hasattr(e, 'pos'):
            print(f"ERROR: {e}")
            start = max(0, e.pos - 50)
            end = min(len(cleaned), e.pos + 50)
            print(f"FAILED at {e.pos}: ...{cleaned[start:end]}...")
        else:
            print(f"FAILED: {e}")

test_json_loads_sanitized(raw_text)
