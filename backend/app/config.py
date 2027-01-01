import os
import json
from pathlib import Path
from typing import Dict, Any

BASE_DIR = Path(__file__).resolve().parent.parent.parent
CONFIG_DIR = BASE_DIR / "config"
DATA_DIR = BASE_DIR / "data"

WEIGHTS_CONFIG_PATH = CONFIG_DIR / "relationship_weights.json"
REAL_DATASET_PATH = DATA_DIR / "real" / "indian_crime_cases_real_cleaned.json"
ROOT_REAL_DATASET_PATH = BASE_DIR / "indian_crime_cases_real_cleaned.json"

DERIVED_DIR = DATA_DIR / "derived"
DERIVED_RELATIONSHIPS_PATH = DERIVED_DIR / "relationships.json"
DERIVED_PATTERNS_PATH = DERIVED_DIR / "patterns.json"
DERIVED_ANOMALIES_PATH = DERIVED_DIR / "anomalies.json"
DERIVED_STATS_PATH = DERIVED_DIR / "statistics.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "weights": {
        "same_city": 0.20,
        "crime_code_match": 0.25,
        "crime_description_match": 0.15,
        "crime_domain_match": 0.08,
        "weapon_match": 0.18,
        "temporal_proximity": 0.15,
        "time_of_day_proximity": 0.10,
        "victim_profile_similarity": 0.10,
        "semantic_similarity": 0.12,
    },
    "thresholds": {
        "minimum_confidence_for_ui": 0.35,
        "very_high_confidence": 0.80,
        "high_confidence": 0.65,
        "moderate_confidence": 0.45,
        "weak_confidence": 0.35,
        "temporal_window_days": 90,
        "temporal_decay_half_life_days": 14.0,
        "hour_window": 3,
    },
    "category_definitions": {
        "VERY HIGH": "Compelling multi-attribute alignment across city, exact crime code, weapon, and temporal window",
        "HIGH": "Strong corroborating incident profile across crime type, weapon, and municipal jurisdiction",
        "MODERATE": "Notable overlapping characteristics such as matching crime domain, weapon, or temporal window",
        "WEAK": "Indicative similarities or thematic overlaps warranting exploratory review",
    },
}


SYNTHETIC_DIR = DATA_DIR / "synthetic"
SYNTHETIC_DATASET_PATH = SYNTHETIC_DIR / "indian_detailed_case_entity_dataset.json"
ROOT_SYNTHETIC_DATASET_PATH = BASE_DIR / "indian_detailed_case_entity_dataset.json"


def load_relationship_config() -> Dict[str, Any]:
    if WEIGHTS_CONFIG_PATH.exists():
        try:
            with open(WEIGHTS_CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return DEFAULT_CONFIG


def get_dataset_path() -> Path:
    if REAL_DATASET_PATH.exists():
        return REAL_DATASET_PATH
    if ROOT_REAL_DATASET_PATH.exists():
        return ROOT_REAL_DATASET_PATH
    raise FileNotFoundError(
        f"Could not find real dataset indian_crime_cases_real_cleaned.json at {REAL_DATASET_PATH} or {ROOT_REAL_DATASET_PATH}."
    )


def get_synthetic_dataset_path() -> Path:
    if SYNTHETIC_DATASET_PATH.exists():
        return SYNTHETIC_DATASET_PATH
    if ROOT_SYNTHETIC_DATASET_PATH.exists():
        return ROOT_SYNTHETIC_DATASET_PATH
    raise FileNotFoundError(
        f"Could not find synthetic dataset indian_detailed_case_entity_dataset.json at {SYNTHETIC_DATASET_PATH} or {ROOT_SYNTHETIC_DATASET_PATH}."
    )


def load_env_file():
    """Load key-value pairs from .env into os.environ if present."""
    env_path = BASE_DIR / ".env"
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    k = k.strip()
                    v = v.strip().strip("'\"")
                    if k and k not in os.environ:
                        os.environ[k] = v
        except Exception:
            pass


load_env_file()


class ChatbotConfig:
    """Runtime configuration for Primary LLM and Local Ollama Fallback."""

    def __init__(self):
        self.primary_llm_enabled: bool = (
            os.environ.get("PRIMARY_LLM_ENABLED", "true").strip().lower() in ("true", "1", "yes")
        )
        self.primary_llm_provider: str = os.environ.get("PRIMARY_LLM_PROVIDER", "gemini").strip().lower()
        self.primary_llm_api_key: str = os.environ.get(
            "PRIMARY_LLM_API_KEY",
            os.environ.get("GEMINI_API_KEY", os.environ.get("OPENAI_API_KEY", "")),
        ).strip()
        self.primary_llm_model: str = os.environ.get("PRIMARY_LLM_MODEL", "gemini-2.5-flash").strip()
        self.primary_llm_base_url: str = os.environ.get("PRIMARY_LLM_BASE_URL", "").strip()

        self.ollama_enabled: bool = (
            os.environ.get("OLLAMA_ENABLED", "true").strip().lower() in ("true", "1", "yes")
        )
        raw_ollama_url = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").strip().rstrip("/")
        if "localhost" in raw_ollama_url:
            raw_ollama_url = raw_ollama_url.replace("localhost", "127.0.0.1")
        self.ollama_base_url: str = raw_ollama_url
        self.ollama_model: str = os.environ.get("OLLAMA_MODEL", "llama3").strip()
        try:
            timeout_val = float(os.environ.get("OLLAMA_TIMEOUT", "60.0"))
            if timeout_val > 1000:
                timeout_val = timeout_val / 1000.0
            self.ollama_timeout: float = timeout_val
        except ValueError:
            self.ollama_timeout = 60.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "primary_llm_enabled": self.primary_llm_enabled,
            "primary_llm_provider": self.primary_llm_provider,
            "primary_llm_model": self.primary_llm_model,
            "has_primary_api_key": bool(self.primary_llm_api_key),
            "primary_llm_base_url": self.primary_llm_base_url,
            "ollama_enabled": self.ollama_enabled,
            "ollama_base_url": self.ollama_base_url,
            "ollama_model": self.ollama_model,
            "ollama_timeout": self.ollama_timeout,
        }


chatbot_config = ChatbotConfig()

