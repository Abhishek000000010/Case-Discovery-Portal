import logging
from typing import Dict, Any, List, Optional, Tuple
from backend.app.config import chatbot_config
from backend.app.chatbot.case_context_provider import CaseInvestigationContext
from backend.app.chatbot.primary_llm_client import primary_llm_client, PrimaryLLMException
from backend.app.chatbot.ollama_client import ollama_client, OllamaException
from backend.app.chatbot.local_extractive_client import local_investigator
from backend.app.chatbot.prompt_builder import SYSTEM_INSTRUCTION

logger = logging.getLogger("CaseChatbot.FallbackManager")


class FallbackResult:
    def __init__(
        self,
        raw_text: str,
        source: str,  # 'primary_llm' | 'local_ollama' | 'local_analyzer'
        source_label: str,
        is_fallback: bool = False,
        fallback_reason: Optional[str] = None,
    ):
        self.raw_text = raw_text
        self.source = source
        self.source_label = source_label
        self.is_fallback = is_fallback
        self.fallback_reason = fallback_reason


class FallbackManager:
    """
    Orchestrates the multi-tier execution strategy:
    1. Primary Online LLM (Gemini / OpenAI / Groq)
    2. Local Ollama Fallback (Local model on http://localhost:11434)
    3. Offline Local Extractive Investigator (Deterministic zero-hallucination engine)
    """

    async def execute_query(
        self,
        ctx: CaseInvestigationContext,
        messages: List[Dict[str, str]],
        question: str,
        preferred_mode: Optional[str] = None,
    ) -> FallbackResult:
        primary_err_msg = None
        q_clean = question.lower().strip()

        # Instant path for greetings or explicit 'instant' mode
        greetings = {"hi", "hello", "hey", "hola", "namaste", "help", "who are you", "what can you do"}
        is_greeting = q_clean in greetings or any(q_clean.startswith(g + " ") for g in greetings)

        if preferred_mode == "instant" or is_greeting:
            logger.info(f"Answering immediately via Local Extractive Investigator for {ctx.case_id}")
            raw_text = local_investigator.answer_question(ctx, question)
            return FallbackResult(
                raw_text=raw_text,
                source="local_analyzer",
                source_label="Fast Grounded Analyzer",
                is_fallback=False if preferred_mode == "instant" else False,
                fallback_reason=None if is_greeting else "Direct fast mode requested",
            )

        # -------------------------------------------------------------
        # 1. ATTEMPT PRIMARY ONLINE LLM (Unless mode is forced to ollama/instant)
        # -------------------------------------------------------------
        if preferred_mode != "ollama" and chatbot_config.primary_llm_enabled and primary_llm_client.is_configured():
            try:
                logger.info(f"Dispatching question to Primary LLM ({chatbot_config.primary_llm_provider}:{chatbot_config.primary_llm_model})")
                raw_text = await primary_llm_client.generate_response(messages, SYSTEM_INSTRUCTION)
                return FallbackResult(
                    raw_text=raw_text,
                    source="primary_llm",
                    source_label=f"Online Model ({chatbot_config.primary_llm_provider.title()} {chatbot_config.primary_llm_model})",
                    is_fallback=False,
                    fallback_reason=None,
                )
            except PrimaryLLMException as e:
                primary_err_msg = str(e)
                logger.warning(f"Primary LLM failed: {primary_err_msg}. Initiating Ollama fallback.")
            except Exception as e:
                primary_err_msg = f"Unexpected Primary LLM failure: {str(e)}"
                logger.warning(f"{primary_err_msg}. Initiating Ollama fallback.")
        else:
            primary_err_msg = "Primary online LLM not configured or disabled in settings."

        # -------------------------------------------------------------
        # 2. ATTEMPT LOCAL OLLAMA FALLBACK
        # -------------------------------------------------------------
        ollama_available, installed_models = await ollama_client.check_availability()
        if ollama_available:
            try:
                active_model = chatbot_config.ollama_model
                logger.info(f"Dispatching question to Local Ollama ({active_model})")
                raw_text = await ollama_client.generate_response(messages, SYSTEM_INSTRUCTION)
                return FallbackResult(
                    raw_text=raw_text,
                    source="local_ollama",
                    source_label=f"Local Ollama ({active_model})",
                    is_fallback=True,
                    fallback_reason=f"Offline / Fallback mode — Primary LLM unavailable: {primary_err_msg}",
                )
            except OllamaException as e:
                ollama_err = str(e)
                logger.warning(f"Ollama generation failed: {ollama_err}. Falling back to Local Extractive Investigator.")
            except Exception as e:
                ollama_err = f"Unexpected Ollama failure: {str(e)}"
                logger.warning(f"{ollama_err}. Falling back to Local Extractive Investigator.")
        else:
            ollama_err = f"Ollama daemon unreachable at {chatbot_config.ollama_base_url}"

        # -------------------------------------------------------------
        # 3. DETERMINISTIC OFFLINE LOCAL EXTRACTIVE INVESTIGATOR
        # -------------------------------------------------------------
        logger.info(f"Answering query via Local Extractive Investigator for case {ctx.case_id}")
        raw_text = local_investigator.answer_question(ctx, question)
        combined_reason = f"Primary API: {primary_err_msg} | Local Ollama: {ollama_err}"
        return FallbackResult(
            raw_text=raw_text,
            source="local_analyzer",
            source_label="Offline Local Analyzer (Grounding Active)",
            is_fallback=True,
            fallback_reason=combined_reason,
        )


fallback_manager = FallbackManager()
