"""Pydantic request and response models for the API."""

from typing import Literal

from pydantic import BaseModel, Field

from remit_agent import config


class ChatMessage(BaseModel):
    """One earlier message, sent back by the browser. Only user and assistant roles are accepted."""

    role: Literal["user", "assistant"]   # never "system": the client must not be able to add instructions
    content: str = Field(..., max_length=4000)


class ChatRequest(BaseModel):
    """What a client POSTs to /chat. The server keeps no state, so the browser sends its memory each time."""

    message: str = Field(..., min_length=1, max_length=config.MAX_MESSAGE_CHARS, description="The user's message.")
    history: list[ChatMessage] = Field(
        default_factory=list,
        max_length=config.MAX_HISTORY_MESSAGES,
        description="The browser's recent messages, oldest first.",
    )
    preferences: list[str] = Field(
        default_factory=list,
        max_length=10,
        description="Preferences saved in the browser, for example 'my desk focuses on CH-IT'.",
    )


class ChatResponse(BaseModel):
    """What /chat returns."""

    answer: str = Field(..., description="The agent's final answer.")
    refused: bool = Field(default=False, description="True if the guard refused the request.")
    sensitive: bool = Field(default=False, description="True if the request concerns acting on a nomination, trade or REMIT decision.")
    sources_used: list[str] = Field(default_factory=list, description="Names of the tools the agent called.")
    elapsed_s: float = Field(..., ge=0.0, description="End-to-end request time in seconds.")
    new_preferences: list[str] = Field(default_factory=list, description="Preferences for the browser to save.")
