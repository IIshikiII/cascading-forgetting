"""Chat completions for the optional live demo."""

import os


class LLMClient:
    def __init__(self, provider: str):
        self.provider = provider
        if provider == "deepseek":
            self.base_url = "https://api.deepseek.com"
            self.model = os.getenv("DEEPSEEK_MODEL") or "deepseek-flash"
        elif provider == "openrouter":
            self.base_url = "https://openrouter.ai/api/v1"
            self.model = os.getenv("OPENROUTER_MODEL") or "qwen/qwen4-35b-a3b"
        else:
            raise ValueError("Unsupported provider")
        self.api_key = os.getenv(provider.upper() + "_API_KEY")
        if not self.api_key:
            raise ValueError(f"Missing key for {provider}")

    def chat(self, messages, *, tools, tool_choice, temperature, max_tokens):
        import httpx

        payload = {
            "model": self.model,
            "messages": messages,
            "tools": tools,
            "tool_choice": tool_choice,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if self.provider == "deepseek":
            payload["thinking"] = {"type": "disabled"}
        else:
            payload["reasoning"] = {"enabled": False}

        response = httpx.post(
            f"{self.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json=payload,
            timeout=45.0,
        )
        response.raise_for_status()
        data = response.json()
        msg = data["choices"][0]["message"]
        return {
            "content": msg.get("content") or "",
            "tool_calls": msg.get("tool_calls") or [],
            "model": data.get("model", self.model),
        }
