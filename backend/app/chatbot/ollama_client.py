import httpx
from typing import List, Dict, Any, Optional, Tuple
from backend.app.config import chatbot_config


class OllamaException(Exception):
    """Raised when Ollama is unavailable, times out, or fails to generate."""
    pass


class OllamaClient:
    """
    Local Ollama client communicating with the local Ollama daemon (default port 11434).
    Provides non-blocking health checks and model inference.
    """

    def _normalize_url(self, raw_url: str) -> str:
        """Resolve localhost to 127.0.0.1 to avoid Windows IPv6 resolution latency."""
        url = raw_url.strip().rstrip("/")
        if "localhost" in url:
            url = url.replace("localhost", "127.0.0.1")
        return url

    async def check_availability(self) -> Tuple[bool, List[str]]:
        """
        Quick probe to check if Ollama daemon is running locally and list installed models.
        Timeout is short (2.5s) so UI checks are rapid.
        """
        if not chatbot_config.ollama_enabled:
            return False, []

        base_url = self._normalize_url(chatbot_config.ollama_base_url)
        url = f"{base_url}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=2.5) as client:
                res = await client.get(url)
                if res.status_code == 200:
                    data = res.json()
                    models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                    return True, models
        except Exception:
            pass
        return False, []

    async def generate_response(
        self,
        messages: List[Dict[str, str]],
        system_instruction: str,
    ) -> str:
        if not chatbot_config.ollama_enabled:
            raise OllamaException("Ollama is disabled in configuration.")

        base_url = self._normalize_url(chatbot_config.ollama_base_url)
        model_name = chatbot_config.ollama_model
        # Limit generation timeout to avoid blocking the user indefinitely on CPU
        timeout_sec = min(chatbot_config.ollama_timeout, 20.0)

        try:
            async with httpx.AsyncClient(timeout=timeout_sec) as client:
                # Check installed models to ensure we pick an existing one if configured model is missing
                try:
                    tags_res = await client.get(f"{base_url}/api/tags", timeout=2.0)
                    if tags_res.status_code == 200:
                        installed = [m.get("name", "") for m in tags_res.json().get("models", []) if m.get("name")]
                        if installed and model_name not in installed:
                            # Match prefix or pick the first installed model
                            matched = [m for m in installed if model_name.split(":")[0] in m]
                            if matched:
                                model_name = matched[0]
                            else:
                                model_name = installed[0]
                except Exception:
                    pass

                chat_url = f"{base_url}/api/chat"
                payload_messages = [{"role": "system", "content": system_instruction}]
                for m in messages:
                    if m["role"] in ("user", "assistant"):
                        payload_messages.append({"role": m["role"], "content": m["content"]})

                payload = {
                    "model": model_name,
                    "messages": payload_messages,
                    "stream": False,
                    "options": {
                        "temperature": 0.1,
                        "num_predict": 250,
                        "num_ctx": 2048,
                    },
                }

                res = await client.post(chat_url, json=payload)
                if res.status_code == 200:
                    data = res.json()
                    return data.get("message", {}).get("content", "")
                elif res.status_code == 404:
                    # Try falling back to /api/generate
                    return await self._fallback_generate(client, base_url, model_name, messages, system_instruction)
                else:
                    err_msg = res.text[:200]
                    try:
                        err_json = res.json()
                        if "error" in err_json:
                            err_msg = err_json["error"]
                    except Exception:
                        pass
                    raise OllamaException(
                        f"Ollama returned HTTP {res.status_code}: {err_msg}"
                    )
        except httpx.ConnectError:
            raise OllamaException(
                f"Could not connect to Ollama at {base_url}. Ensure the Ollama daemon is running."
            )
        except httpx.TimeoutException:
            raise OllamaException(
                f"Ollama inference timed out after {timeout_sec}s."
            )
        except OllamaException:
            raise
        except Exception as e:
            raise OllamaException(f"Error communicating with local Ollama: {str(e)}")

    async def _fallback_generate(
        self,
        client: httpx.AsyncClient,
        base_url: str,
        model_name: str,
        messages: List[Dict[str, str]],
        system_instruction: str,
    ) -> str:
        url = f"{base_url}/api/generate"
        prompt_text = f"{system_instruction}\n\n"
        for m in messages:
            prompt_text += f"{m['role'].upper()}: {m['content']}\n"
        prompt_text += "ASSISTANT: "

        payload = {
            "model": model_name,
            "prompt": prompt_text,
            "stream": False,
        }
        res = await client.post(url, json=payload)
        if res.status_code == 200:
            return res.json().get("response", "")
        raise OllamaException(f"Ollama /api/generate failed with HTTP {res.status_code}")


ollama_client = OllamaClient()
