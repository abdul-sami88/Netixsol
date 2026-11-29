"""
Unified LLM Client for PayRah SOC Copilot
Loads GROQ_API_KEY and GEMINI_API_KEY from .env using python-dotenv.
Supports Groq (primary fast inference) -> Gemini (secondary) -> deterministic offline fallback.
"""

import os
from typing import Optional
from dotenv import load_dotenv

# Load .env from project root
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))


class CopilotLLMClient:
    """Resilient LLM wrapper with Groq, Gemini, and offline fallback."""

    def __init__(self, prefer_provider: str = "groq"):
        self.prefer_provider = prefer_provider
        self.groq_key = os.getenv("GROQ_API_KEY")
        self.gemini_key = os.getenv("GEMINI_API_KEY")

    def generate(self, system_prompt: str, user_prompt: str, max_tokens: int = 800) -> str:
        """Calls Groq or Gemini API if available; returns empty string if offline/unavailable."""
        providers = ["groq", "gemini"] if self.prefer_provider == "groq" else ["gemini", "groq"]

        for provider in providers:
            if provider == "groq" and self.groq_key:
                try:
                    from groq import Groq
                    client = Groq(api_key=self.groq_key)
                    resp = client.chat.completions.create(
                        model="llama-3.3-70b-versatile",
                        messages=[
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt}
                        ],
                        temperature=0.1,
                        max_tokens=max_tokens,
                    )
                    return resp.choices[0].message.content.strip()
                except Exception:
                    continue

            if provider == "gemini" and self.gemini_key:
                try:
                    from google import genai
                    client = genai.Client(api_key=self.gemini_key)
                    resp = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=f"{system_prompt}\n\n{user_prompt}",
                    )
                    if resp and resp.text:
                        return resp.text.strip()
                except Exception:
                    continue

        return ""
