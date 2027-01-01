import httpx
from typing import List, Dict, Any, Optional
from backend.app.config import chatbot_config


class PrimaryLLMException(Exception):
    """Raised when the primary online LLM fails or is unconfigured."""
    pass


class PrimaryLLMClient:
    """
    Client for online Primary LLM (Google Gemini, OpenAI, Groq, or OpenRouter).
    Uses standard HTTP calls via httpx with strict timeout handling.
    """

    def __init__(self):
        self.timeout = 15.0  # seconds

    def is_configured(self) -> bool:
        return bool(chatbot_config.primary_llm_enabled and chatbot_config.primary_llm_api_key)

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_instruction: str,
    ) -> str:
        if not chatbot_config.primary_llm_enabled:
            raise PrimaryLLMException("Primary LLM is disabled by configuration.")

        api_key = chatbot_config.primary_llm_api_key
        if not api_key:
            raise PrimaryLLMException("Primary LLM API key not configured.")

        provider = chatbot_config.primary_llm_provider.lower()
        model = chatbot_config.primary_llm_model

        if provider == "gemini":
            return await self._call_gemini(api_key, model, messages, system_instruction)
        elif provider in ("openai", "groq", "openrouter") or chatbot_config.primary_llm_base_url:
            return await self._call_openai_compatible(api_key, model, messages, system_instruction)
        else:
            # Default to gemini format
            return await self._call_gemini(api_key, model, messages, system_instruction)

    async def _call_gemini(
        self,
        api_key: str,
        model: str,
        messages: List[Dict[str, str]],
        system_instruction: str,
    ) -> str:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"

        # Convert chat messages to Gemini contents format
        contents = []
        for m in messages:
            if m["role"] == "system":
                continue
            gemini_role = "user" if m["role"] == "user" else "model"
            contents.append({
                "role": gemini_role,
                "parts": [{"text": m["content"]}],
            })

        payload = {
            "systemInstruction": {
                "parts": [{"text": system_instruction}]
            },
            "contents": contents,
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1024,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload)
                if res.status_code == 429:
                    raise PrimaryLLMException("Primary LLM API quota exceeded (HTTP 429).")
                if res.status_code != 200:
                    raise PrimaryLLMException(f"Primary LLM API error (HTTP {res.status_code}): {res.text[:200]}")

                data = res.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    raise PrimaryLLMException("Primary LLM returned empty candidate list.")

                parts = candidates[0].get("content", {}).get("parts", [])
                if not parts:
                    raise PrimaryLLMException("Primary LLM returned empty response part.")

                return parts[0].get("text", "")
        except httpx.TimeoutException:
            raise PrimaryLLMException(f"Primary LLM request timed out after {self.timeout}s.")
        except httpx.RequestError as e:
            raise PrimaryLLMException(f"Network error connecting to Primary LLM: {str(e)}")
        except PrimaryLLMException:
            raise
        except Exception as e:
            raise PrimaryLLMException(f"Unexpected error in Primary LLM client: {str(e)}")

    async def _call_openai_compatible(
        self,
        api_key: str,
        model: str,
        messages: List[Dict[str, str]],
        system_instruction: str,
    ) -> str:
        base_url = chatbot_config.primary_llm_base_url or "https://api.openai.com/v1"
        url = f"{base_url.rstrip('/')}/chat/completions"

        full_messages = [{"role": "system", "content": system_instruction}] + [
            m for m in messages if m["role"] != "system"
        ]

        payload = {
            "model": model,
            "messages": full_messages,
            "temperature": 0.1,
            "max_tokens": 1024,
        }

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                res = await client.post(url, json=payload, headers=headers)
                if res.status_code == 429:
                    raise PrimaryLLMException("Primary LLM rate limit or quota exceeded (HTTP 429).")
                if res.status_code != 200:
                    raise PrimaryLLMException(f"Primary LLM returned HTTP {res.status_code}: {res.text[:200]}")

                data = res.json()
                choices = data.get("choices", [])
                if not choices:
                    raise PrimaryLLMException("Primary LLM returned empty choices list.")

                return choices[0].get("message", {}).get("content", "")
        except httpx.TimeoutException:
            raise PrimaryLLMException(f"Primary LLM request timed out after {self.timeout}s.")
        except httpx.RequestError as e:
            raise PrimaryLLMException(f"Network error connecting to Primary LLM: {str(e)}")
        except PrimaryLLMException:
            raise
        except Exception as e:
            raise PrimaryLLMException(f"Unexpected error connecting to OpenAI compatible endpoint: {str(e)}")


primary_llm_client = PrimaryLLMClient()
