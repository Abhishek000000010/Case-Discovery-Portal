from typing import Dict, Any, List, Optional, Tuple
import uuid

from backend.app.config import chatbot_config
from backend.app.chatbot.case_context_provider import unified_context_provider, CaseInvestigationContext
from backend.app.chatbot.context_builder import ContextBuilder
from backend.app.chatbot.prompt_builder import PromptBuilder, SYSTEM_INSTRUCTION
from backend.app.chatbot.fallback_manager import fallback_manager
from backend.app.chatbot.response_validator import ResponseValidator, ValidatedChatbotResponse
from backend.app.chatbot.ollama_client import ollama_client


class ChatbotService:
    """
    Core Case Investigation Assistant Coordinator.
    Manages per-case isolated memory, context injection, and response delivery.
    """

    def __init__(self):
        # In-memory session store: key = (session_id, case_id) -> list of turns [{"role": "user"|"assistant", "content": "..."}]
        self._conversations: Dict[Tuple[str, str], List[Dict[str, str]]] = {}

    def get_or_create_session_id(self, session_id: Optional[str]) -> str:
        return session_id.strip() if session_id and session_id.strip() else str(uuid.uuid4())

    def clear_history(self, session_id: str, case_id: Optional[str] = None):
        """Clears conversation memory for a specific case or whole session."""
        if case_id:
            self._conversations.pop((session_id, case_id), None)
        else:
            keys_to_del = [k for k in self._conversations if k[0] == session_id]
            for k in keys_to_del:
                self._conversations.pop(k, None)

    async def ask_question(
        self,
        case_id: str,
        question: str,
        session_id: Optional[str] = None,
        incoming_history: Optional[List[Dict[str, str]]] = None,
        preferred_mode: Optional[str] = None,
    ) -> ValidatedChatbotResponse:
        session = self.get_or_create_session_id(session_id)
        ctx = unified_context_provider.get_case_context(case_id)
        if not ctx:
            return ValidatedChatbotResponse(
                answer=f"Error: Case identifier '{case_id}' could not be located in the investigation dockets.",
                source="system",
                source_label="Investigation Docket Registry",
                case_id=case_id,
            )

        # Retrieve isolated conversation history for THIS case only
        history_key = (session, ctx.case_id)
        history = list(self._conversations.get(history_key, []))

        # If incoming history was provided from the client UI for this case, use it if longer
        if incoming_history and len(incoming_history) > len(history):
            history = incoming_history

        # 1. Build authoritative structured case context
        case_context_str = ContextBuilder.build_structured_context(ctx)

        # 2. Build model prompt messages with system instructions & current case memory
        messages = PromptBuilder.build_prompt_messages(case_context_str, question, history)

        # 3. Execute multi-tier fallback execution
        exec_result = await fallback_manager.execute_query(
            ctx=ctx,
            messages=messages,
            question=question,
            preferred_mode=preferred_mode,
        )

        # 4. Validate and ground response
        validated_resp = ResponseValidator.validate_and_structure(
            raw_answer=exec_result.raw_text,
            ctx=ctx,
            source=exec_result.source,
            source_label=exec_result.source_label,
            is_fallback=exec_result.is_fallback,
            fallback_reason=exec_result.fallback_reason,
        )

        # 5. Append turn to session memory for this case
        history.append({"role": "user", "content": question})
        history.append({"role": "assistant", "content": validated_resp.answer})
        # Keep last 10 turns max to avoid context explosion
        self._conversations[history_key] = history[-10:]

        return validated_resp

    def get_suggested_questions(self, case_id: str) -> List[str]:
        """Generate case-tailored quick question prompts."""
        ctx = unified_context_provider.get_case_context(case_id)
        standard_questions = [
            "Summarize this case",
            "Who is involved?",
            "Show the timeline",
            "What evidence exists?",
            "Why is this case connected to other cases?",
            "What are the strongest relationships?",
        ]

        if not ctx:
            return standard_questions

        custom: List[str] = [
            "Summarize this case",
            "Who is the victim and suspect?",
        ]

        if ctx.suspects:
            sname = ctx.suspects[0].get("name", "").split()[0]
            if sname:
                custom.append(f"How is {sname} connected to the incident?")

        if ctx.timeline:
            custom.append("Show the complete timeline")

        if ctx.evidence:
            custom.append("What physical evidence is logged?")

        if ctx.derived_relationships:
            custom.append("Why is this case connected to other cases?")
            custom.append("What are the strongest relationships?")
        else:
            custom.append("What weapon was involved?")

        return custom[:6]

    async def get_system_config_status(self) -> Dict[str, Any]:
        """Provides status of Primary LLM and local Ollama daemon."""
        ollama_active, installed_models = await ollama_client.check_availability()
        base_dict = chatbot_config.to_dict()
        base_dict["ollama_available"] = ollama_active
        base_dict["available_ollama_models"] = installed_models
        base_dict["active_model_indicator"] = (
            f"Online ({chatbot_config.primary_llm_provider})"
            if base_dict["has_primary_api_key"] and chatbot_config.primary_llm_enabled
            else (f"Local Ollama ({chatbot_config.ollama_model})" if ollama_active else "Offline Local Analyzer")
        )
        return base_dict

    def update_config(self, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update runtime config parameters (e.g., from settings modal)."""
        if "primary_llm_enabled" in updates:
            chatbot_config.primary_llm_enabled = bool(updates["primary_llm_enabled"])
        if "primary_llm_provider" in updates:
            chatbot_config.primary_llm_provider = str(updates["primary_llm_provider"]).strip()
        if "primary_llm_api_key" in updates:
            chatbot_config.primary_llm_api_key = str(updates["primary_llm_api_key"]).strip()
        if "primary_llm_model" in updates:
            chatbot_config.primary_llm_model = str(updates["primary_llm_model"]).strip()
        if "ollama_enabled" in updates:
            chatbot_config.ollama_enabled = bool(updates["ollama_enabled"])
        if "ollama_base_url" in updates:
            chatbot_config.ollama_base_url = str(updates["ollama_base_url"]).strip().rstrip("/")
        if "ollama_model" in updates:
            chatbot_config.ollama_model = str(updates["ollama_model"]).strip()
        if "ollama_timeout" in updates:
            chatbot_config.ollama_timeout = float(updates["ollama_timeout"])

        return chatbot_config.to_dict()


chatbot_service = ChatbotService()
