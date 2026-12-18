"""
CodeMedic AI - Shared Configuration & AI Client Resolver
"""

import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent


def get_ai_config(request):
    """
    Dynamically loads and returns active AI provider configuration (Groq or OpenAI).
    Hot-reloads .env on every invocation to support runtime key changes.
    """
    if os.getenv("TESTING") != "true":
        load_dotenv(ROOT / ".env", override=False)

    # A loopback-only desktop server can offer optional cloud access.
    # Public deployments require explicit server opt-in.
    host = (request.scope.get("server") or ("", 0))[0]
    default = "1" if host in ("127.0.0.1", "::1") and not os.getenv("RENDER") else "0"
    if os.getenv("CODEMEDIC_CLOUD", default) != "1":
        return None

    groq_key = (os.getenv("GROQ_API_KEY") or "").strip()
    openai_key = (os.getenv("OPENAI_API_KEY") or "").strip()

    if groq_key and groq_key != "gsk_your_groq_api_key_here":
        return {
            "provider": "Groq",
            "api_key": groq_key,
            "base_url": "https://api.groq.com/openai/v1",
            "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            "timeout": float(os.getenv("GROQ_TIMEOUT", "25")),
        }
    if openai_key.startswith("gsk_"):
        return {
            "provider": "Groq",
            "api_key": openai_key,
            "base_url": "https://api.groq.com/openai/v1",
            "model": os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            "timeout": float(os.getenv("GROQ_TIMEOUT", "25")),
        }
    if openai_key and openai_key != "replace_with_your_openai_api_key" and not openai_key.lower().startswith(("your_", "sk-your", "example", "paste_")):
        return {
            "provider": "OpenAI",
            "api_key": openai_key,
            "base_url": None,
            "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            "timeout": float(os.getenv("OPENAI_TIMEOUT", "25")),
        }
    return None
