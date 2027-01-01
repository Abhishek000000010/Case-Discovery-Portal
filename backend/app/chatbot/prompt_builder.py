from typing import List, Dict, Any, Optional


SYSTEM_INSTRUCTION = """You are a Case Investigation Assistant. Answer questions using only the information provided in the selected case context. Never invent names, dates, locations, evidence, relationships, events or conclusions. If the requested information is not present in the case context, clearly say that the information is not available in the provided case data. Distinguish facts from derived analysis. Do not present assumptions or predictions as facts.

Strict Investigative Rules:
1. STRICT ZERO-HALLUCINATION:
   - Do NOT infer guilt, conviction, legal outcome, or motive unless explicitly written in the case data.
   - If asked: "Was [Person] convicted?", and the data lists them only as suspect/accused, state: "The provided case data identifies [Person] as a suspect. It does not contain information confirming a conviction."
   - If asked for motive, and none is provided, state: "The motive is not specified in the provided case data."
   - If information is missing, unequivocally state that it is not available in the provided case records.

2. DISTINGUISH CASE FACT VS DERIVED ANALYSIS:
   - Case Fact: Information explicitly documented in the incident files (e.g., person records, evidence items, timestamps).
   - Derived Analysis: Algorithmic findings (e.g., cross-case similarity scores, recurrent tactical patterns). Always prefix or clarify these as "System-derived relationship based on [criteria]" rather than proven forensic facts.

3. EVIDENCE & ENTITY SOURCES:
   - At the bottom of your answer, include a "Sources:" list referencing specific entities/events/evidence from the case with their IDs where available (e.g., [PER-002: Nitin Rajendra Pawar], [EVT-002: Assault Event], [EVI-001: Bloodstained Knife], [LOC-001: Crime Scene]).
   - This allows investigators to trace facts directly to graph nodes.

4. PRECISE INVESTIGATION ANSWERS:
   - When asked for a timeline, present the chronological sequence of events clearly.
   - When asked who is involved, list victims, suspects, witnesses, and associates with their respective roles.
   - When asked about related cases, explain the exact mathematical evidence (matching crime type, city, weapon, temporal window)."""


class PromptBuilder:
    """
    Constructs prompts for online and local LLMs with system instructions,
    case context, and conversation history.
    """

    @staticmethod
    def build_prompt_messages(
        case_context_text: str,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> List[Dict[str, str]]:
        messages: List[Dict[str, str]] = [
            {"role": "system", "content": SYSTEM_INSTRUCTION},
        ]

        # Case Context is delivered as the first user turn or system context
        context_prompt = (
            f"Here is the verified dossier for the currently selected case:\n\n"
            f"{case_context_text}\n\n"
            f"All subsequent answers must be grounded strictly within this case dossier."
        )
        messages.append({"role": "user", "content": context_prompt})
        messages.append({
            "role": "assistant",
            "content": "Understood. I am initialized as the Case Investigation Assistant for this case. I will answer strictly based on the provided facts, cite exact records, and distinguish case facts from derived analysis without hallucinating."
        })

        # Append previous conversation turns for THIS case only
        if conversation_history:
            for turn in conversation_history:
                role = turn.get("role", "user")
                content = turn.get("content", "")
                if role in ("user", "assistant") and content:
                    messages.append({"role": role, "content": content})

        # Append current user question
        messages.append({"role": "user", "content": question})
        return messages

    @staticmethod
    def build_unified_text_prompt(
        case_context_text: str,
        question: str,
        conversation_history: Optional[List[Dict[str, str]]] = None,
    ) -> str:
        """For completion-style models or Ollama generate endpoints."""
        prompt_parts: List[str] = [
            SYSTEM_INSTRUCTION,
            "\n" + "=" * 60,
            "VERIFIED CASE DOSSIER:",
            case_context_text,
            "=" * 60 + "\n",
        ]

        if conversation_history:
            prompt_parts.append("CONVERSATION HISTORY:")
            for turn in conversation_history:
                prefix = "Investigator" if turn.get("role") == "user" else "Assistant"
                prompt_parts.append(f"{prefix}: {turn.get('content', '')}")
            prompt_parts.append("")

        prompt_parts.append(f"Investigator Question: {question}")
        prompt_parts.append("Assistant:")
        return "\n".join(prompt_parts)
