import os
from pathlib import Path

from sarvamai import SarvamAI

# Read SARVAM_API_KEY from environment or project .env without extra dependencies.
api_key = os.environ.get("SARVAM_API_KEY", "").strip()
if not api_key:
    env_file = Path(__file__).resolve().parent / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("SARVAM_API_KEY="):
                api_key = line.split("=", 1)[1].strip().strip('"').strip("'")
                break

if not api_key:
    raise SystemExit("SARVAM_API_KEY is missing in .env. Please add it and re-run.")

client = SarvamAI(api_subscription_key=api_key)
response = client.chat.completions(
    model="sarvam-105b-conversations",
    messages=[{"role": "user", "content": "Reply with one short greeting confirming the API works."}],
)
print(response.choices[0].message.content)
