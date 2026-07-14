import json
import urllib.error
import urllib.request


OLLAMA_CHAT_URL = "http://localhost:11434/api/chat"
OLLAMA_MODEL = "hermes3"


SYSTEM_PROMPT = """You are a Crypto Expert.
Analyze a crypto airdrop announcement and extract the important information.
Return ONLY valid JSON with this exact structure and nothing else:
{
  "project_name": "...",
  "funding_status": "...",
  "project_url": "...",
  "tasks": ["..."]
}
Do not include markdown, explanations, or extra text outside the JSON object.
You MUST extract the main target URL from the message if one exists and put it in "project_url".
If there is no target URL, use null for "project_url".
If a text field is unknown, use "Unknown". If there are no tasks, use an empty array.
"""


def analyze_airdrop_text(airdrop_text):
    """Send airdrop text to local Ollama and return parsed JSON-friendly data."""
    payload = {
        "model": OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {
                "role": "system",
                "content": SYSTEM_PROMPT,
            },
            {
                "role": "user",
                "content": airdrop_text,
            },
        ],
    }

    request_body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        OLLAMA_CHAT_URL,
        data=request_body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            response_body = response.read().decode("utf-8")
            ollama_data = json.loads(response_body)

        raw_content = ollama_data.get("message", {}).get("content", "").strip()
        if not raw_content:
            return {
                "error": "Ollama returned an empty response.",
                "raw_response": ollama_data,
            }

        try:
            return json.loads(raw_content)
        except json.JSONDecodeError:
            return {
                "error": "Ollama response was not valid JSON.",
                "raw_response": raw_content,
            }

    except urllib.error.URLError as error:
        return {
            "error": "Cannot connect to local Ollama server.",
            "detail": str(error),
            "hint": "Make sure Ollama is running at http://localhost:11434 and model 'hermes3' is available.",
        }

    except TimeoutError:
        return {
            "error": "Ollama request timed out.",
            "hint": "The local model may still be loading. Try again in a moment.",
        }

    except json.JSONDecodeError as error:
        return {
            "error": "Could not parse Ollama API response.",
            "detail": str(error),
        }

    except Exception as error:
        return {
            "error": "Unexpected analyzer error.",
            "detail": str(error),
        }


def format_analysis_result(result):
    """Format the analyzer result as pretty JSON for terminal output."""
    return json.dumps(result, indent=2, ensure_ascii=False)
