"""Centralized RouteWise settings; environment overrides backend/.env."""
from pathlib import Path
from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND = Path(__file__).resolve().parents[3]
class RouteWiseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(BACKEND / '.env'), extra='ignore')
    routewise_v2_config_path: str | None = None
    routewise_multi_terminal_enabled: bool = False
    routewise_system_a_db: str | None = None
    routewise_research_graph_db: str | None = None
    routewise_live_rail_enabled: bool = False
    routewise_live_bus_enabled: bool = False
    routewise_live_enabled: bool = False
    routewise_dev_synthetic_demo: bool = False
    routewise_graph_db: str | None = None
    routewise_community_rail_dataset: str | None = None
    routewise_live_flight_enabled: bool = False
    routewise_enable_kiwi: bool = False
    routewise_reviewed_bus_config: str | None = None
    routewise_dynamic_bus_enabled: bool = False
    routewise_rail_api_key: SecretStr | None = None
    routewise_provider_ledger_db: str | None = None
    routewise_langgraph_enabled: bool = False
    routewise_groq_enabled: bool = False
    routewise_agent_research_graph_enabled: bool = False
    routewise_agent_session_db: str | None = None
    routewise_agent_session_ttl_seconds: int = Field(604800, ge=60, le=2592000)
    # ROUTEWISE_AGENT_CONFIG_RELIABILITY
    routewise_agent_evidence_ttl_seconds: int = Field(1800, ge=60, le=3600)
    routewise_agent_evidence_max_bytes: int = Field(65536, ge=1024, le=262144)
    routewise_agent_search_timeout_seconds: int = Field(120, ge=5, le=180)
    groq_api_key: SecretStr | None = None
    groq_model: str = 'openai/gpt-oss-120b'
    routewise_live_max_queries: int = Field(6, ge=1, le=20)
    routewise_live_max_executions: int = Field(6, ge=1, le=20)
    routewise_guard_calls_per_window: int = Field(3, ge=1, le=100)
    routewise_guard_calls_per_session: int = Field(6, ge=1, le=100)
    routewise_bus_max_quotes: int = Field(2, ge=1, le=10)
    routewise_rail_timeout_seconds: int = Field(6, ge=1, le=60)
    routewise_terminal_observations_db: str = ""  # ROUTEWISE_4F_PHASE_C_CONFIG
    routewise_inventory_cache_db: str = ""
    routewise_inventory_cache_ttl_seconds: int = Field(60, ge=1, le=3600)
    routewise_rail_cache_ttl_seconds: int = Field(30, ge=1, le=3600)
    routewise_ledger_calls_per_search: int = Field(12, ge=1, le=100)
    routewise_ledger_credits_per_search: int = Field(12, ge=1, le=100)
    routewise_ledger_calls_daily: int = Field(60, ge=1, le=10000)
    routewise_ledger_credits_daily: int = Field(60, ge=1, le=10000)
    routewise_ledger_calls_monthly: int = Field(600, ge=1, le=100000)
    routewise_ledger_credits_monthly: int = Field(600, ge=1, le=100000)
    # ROUTEWISE_AGENT_C5_1: maximum SDK calls during one HTTP agent request.
    routewise_groq_calls_per_turn: int = Field(3, ge=1, le=3)
    routewise_groq_timeout_seconds: int = Field(20, ge=1, le=120)
    routewise_groq_max_completion_tokens: int = Field(300, ge=1, le=4096)

def get_settings():
    # Re-read for compatibility with existing monkeypatch-based tests.
    return RouteWiseSettings()
