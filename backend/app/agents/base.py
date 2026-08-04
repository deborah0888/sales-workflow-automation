import asyncio
import json

import httpx
from sqlalchemy.orm import Session

from app.config import settings


class BaseAgent:
    def __init__(
        self,
        name: str,
        system_instructions: str
    ):
        self.name = name
        self.system_instructions = system_instructions

    async def log(
        self,
        message: str,
        log_callback=None,
        message_type: str = "log"
    ):
        """
        Send agent logs to the orchestrator and console.
        """

        formatted_message = f"[{self.name}] {message}"
        print(formatted_message)

        if log_callback:
            await log_callback(
                self.name,
                message_type,
                message
            )

    async def query_llm(
        self,
        prompt: str,
        fallback_json: dict = None
    ) -> tuple[str, str]:
        """
        Query the local Ollama LLM.

        Returns:
            tuple[str, str]:
            - response content
            - generation source:
              "llm", "simulation", or "fallback"
        """

        if settings.SIMULATE_LLM:
            await asyncio.sleep(1.0)

            if fallback_json is not None:
                return (
                    json.dumps(fallback_json),
                    "simulation",
                )

            return (
                "Simulation completed successfully.",
                "simulation",
            )

        payload = {
            "model": settings.OLLAMA_MODEL,
            "messages": [
                {
                    "role": "system",
                    "content": self.system_instructions,
                },
                {
                    "role": "user",
                    "content": prompt,
                },
            ],
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.2,
                "num_predict": 500,
            },
        }

        try:
            async with httpx.AsyncClient(
                timeout=180.0
            ) as client:
                response = await client.post(
                    (
                        f"{settings.OLLAMA_BASE_URL}"
                        "/api/chat"
                    ),
                    json=payload,
                )

                response.raise_for_status()

                response_data = response.json()

                message = response_data.get(
                    "message",
                    {}
                )

                content = message.get("content")

                if not content:
                    raise ValueError(
                        "Ollama returned an empty response."
                    )

                return (
                    content.strip(),
                    "llm",
                )

        except httpx.ConnectError as error:
            await self.log(
                f"Could not connect to Ollama: {error}",
                message_type="error",
            )

        except httpx.TimeoutException as error:
            await self.log(
                f"Ollama request timed out: {error}",
                message_type="error",
            )

        except httpx.HTTPStatusError as error:
            await self.log(
                (
                    "Ollama HTTP error: "
                    f"{error.response.status_code}"
                ),
                message_type="error",
            )

        except Exception as error:
            await self.log(
                f"LLM error: {error}",
                message_type="error",
            )

        if fallback_json is not None:
            await self.log(
                "Using deterministic fallback response.",
                message_type="warning",
            )

            return (
                json.dumps(fallback_json),
                "fallback",
            )

        raise RuntimeError(
            f"{self.name} could not obtain an LLM response."
        )

    async def execute(
        self,
        db: Session,
        shared_state: dict,
        log_callback=None
    ) -> dict:
        """
        Execute the agent.

        Every concrete agent must implement this method.
        """

        raise NotImplementedError(
            "Each agent must implement the execute method."
        )