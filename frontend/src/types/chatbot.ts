export interface ChatbotEntityReference {
  id: string;
  name: string;
  type: string; // PERSON | LOCATION | WEAPON | VEHICLE | OBJECT | EVENT | EVIDENCE
  role?: string;
}

export interface ChatbotSourceReference {
  id: string;
  label: string;
  type: string;
}

export interface ValidatedChatbotResponse {
  answer: string;
  source: string; // primary_llm | local_ollama | local_analyzer
  source_label: string;
  is_fallback: boolean;
  fallback_reason?: string | null;
  case_id: string;
  is_derived_analysis: boolean;
  analysis_basis: string[];
  facts_used: string[];
  entities_mentioned: ChatbotEntityReference[];
  evidence_references: ChatbotEntityReference[];
  sources: ChatbotSourceReference[];
}

export interface ChatbotConfig {
  primary_llm_enabled: boolean;
  primary_llm_provider: string;
  primary_llm_model: string;
  has_primary_api_key: boolean;
  primary_llm_base_url?: string;
  ollama_enabled: boolean;
  ollama_base_url: string;
  ollama_model: string;
  ollama_timeout: number;
  ollama_available: boolean;
  available_ollama_models: string[];
  active_model_indicator: string;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  responseMeta?: ValidatedChatbotResponse;
}
