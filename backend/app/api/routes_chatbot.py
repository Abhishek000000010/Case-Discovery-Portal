from typing import List, Dict, Any, Optional
from fastapi import APIRouter, HTTPException, Body
from pydantic import BaseModel, Field

from backend.app.chatbot.chatbot_service import chatbot_service
from backend.app.chatbot.response_validator import ValidatedChatbotResponse


router = APIRouter(prefix="/api/chatbot", tags=["Case Investigation Assistant"])


class ChatbotQueryRequest(BaseModel):
    case_id: str
    question: str
    session_id: Optional[str] = None
    conversation_history: Optional[List[Dict[str, str]]] = Field(default_factory=list)
    mode: Optional[str] = None  # 'instant' | 'ollama' | 'cloud' | 'auto'


class ClearHistoryRequest(BaseModel):
    session_id: str
    case_id: Optional[str] = None


class ConfigUpdateRequest(BaseModel):
    primary_llm_enabled: Optional[bool] = None
    primary_llm_provider: Optional[str] = None
    primary_llm_api_key: Optional[str] = None
    primary_llm_model: Optional[str] = None
    ollama_enabled: Optional[bool] = None
    ollama_base_url: Optional[str] = None
    ollama_model: Optional[str] = None
    ollama_timeout: Optional[float] = None


@router.post("/ask", response_model=ValidatedChatbotResponse)
async def ask_case_assistant(payload: ChatbotQueryRequest):
    """
    Ask a natural-language question grounded strictly within the specified case dossier.
    Executes primary LLM with automatic fallback to local Ollama and local extractive analyzer.
    """
    if not payload.case_id or not payload.case_id.strip():
        raise HTTPException(status_code=400, detail="Missing required 'case_id'.")
    if not payload.question or not payload.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")

    resp = await chatbot_service.ask_question(
        case_id=payload.case_id.strip(),
        question=payload.question.strip(),
        session_id=payload.session_id,
        incoming_history=payload.conversation_history,
        preferred_mode=payload.mode,
    )
    return resp


@router.get("/suggested-questions/{case_id}", response_model=List[str])
def get_suggested_questions(case_id: str):
    """Return tailored quick-query prompts for the selected case."""
    return chatbot_service.get_suggested_questions(case_id)


@router.get("/config")
async def get_chatbot_config():
    """Retrieve current LLM and Ollama operational status and model availability."""
    return await chatbot_service.get_system_config_status()


@router.post("/config")
async def update_chatbot_config(payload: ConfigUpdateRequest):
    """Update runtime configuration for Primary LLM or Ollama."""
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    chatbot_service.update_config(updates)
    return await chatbot_service.get_system_config_status()


@router.post("/clear-history")
def clear_session_history(payload: ClearHistoryRequest):
    """Clear memory for a given case session."""
    chatbot_service.clear_history(payload.session_id, payload.case_id)
    return {"status": "success", "session_id": payload.session_id, "case_id": payload.case_id}
