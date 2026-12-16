"""Run one small Gemini request using the key in backend/.env."""

import sys
from pathlib import Path

from dotenv import load_dotenv

from app.services.gemini import gemini_api_key, gemini_client, gemini_generation_config, gemini_model


def main() -> int:
    load_dotenv(Path(__file__).parent / ".env")
    key = gemini_api_key()
    if not key:
        print("GEMINI_API_KEY is empty in backend/.env")
        return 1

    try:
        with gemini_client(key, timeout_ms=20_000) as client:
            response = client.models.generate_content(
                model=gemini_model(),
                contents="Reply with exactly: Gemini connection works.",
                config=gemini_generation_config(),
            )
        print("Gemini request succeeded:")
        print(response.text.strip())
    except Exception as error:
        code = getattr(error, "code", None)
        status = f" (HTTP {code})" if isinstance(code, int) else ""
        print(f"Gemini request failed: {type(error).__name__}{status}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
