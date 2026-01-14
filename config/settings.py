"""
Configuration settings for DevOps AI Agent.
Uses pydantic-settings for environment variable management.
"""

from typing import Literal
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class LLMSettings(BaseSettings):
    """LLM provider settings."""
    
    model_config = SettingsConfigDict(env_prefix="LLM_")
    
    provider: Literal["openai", "ollama"] = Field(
        default="openai",
        description="LLM provider to use"
    )
    model: str = Field(
        default="gpt-4.1-mini",
        description="Model name to use"
    )
    temperature: float = Field(
        default=0.1,
        description="Temperature for LLM responses"
    )
    max_tokens: int = Field(
        default=4096,
        description="Maximum tokens in response"
    )
    
    # OpenAI specific
    openai_api_key: str = Field(
        default="",
        description="OpenAI API key"
    )
    openai_base_url: str = Field(
        default="https://api.openai.com/v1",
        description="OpenAI API base URL"
    )
    
    # Ollama specific
    ollama_base_url: str = Field(
        default="http://localhost:11434",
        description="Ollama API base URL"
    )


class KnowledgeBaseSettings(BaseSettings):
    """Knowledge base settings."""
    
    model_config = SettingsConfigDict(env_prefix="KB_")
    
    # Vector DB (Chroma)
    chroma_host: str = Field(default="localhost")
    chroma_port: int = Field(default=8000)
    chroma_collection: str = Field(default="devops_knowledge")
    
    # PostgreSQL for metadata
    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5432)
    postgres_user: str = Field(default="devops_agent")
    postgres_password: str = Field(default="")
    postgres_db: str = Field(default="devops_knowledge")
    
    @property
    def postgres_url(self) -> str:
        return f"postgresql://{self.postgres_user}:{self.postgres_password}@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"


class EscalationSettings(BaseSettings):
    """Escalation settings."""
    
    model_config = SettingsConfigDict(env_prefix="ESCALATION_")
    
    max_retries: int = Field(
        default=10,
        description="Maximum retry attempts before escalation"
    )
    
    # Redis for retry counter
    redis_host: str = Field(default="localhost")
    redis_port: int = Field(default=6379)
    redis_db: int = Field(default=0)
    redis_password: str = Field(default="")
    
    # PagerDuty
    pagerduty_enabled: bool = Field(default=False)
    pagerduty_api_key: str = Field(default="")
    pagerduty_service_id: str = Field(default="")
    
    # Slack
    slack_enabled: bool = Field(default=False)
    slack_bot_token: str = Field(default="")
    slack_channel: str = Field(default="#devops-alerts")
    
    # Telegram
    telegram_enabled: bool = Field(default=False)
    telegram_bot_token: str = Field(default="")
    telegram_chat_id: str = Field(default="")
    
    @property
    def redis_url(self) -> str:
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}/{self.redis_db}"
        return f"redis://{self.redis_host}:{self.redis_port}/{self.redis_db}"


class KubernetesSettings(BaseSettings):
    """Kubernetes settings."""
    
    model_config = SettingsConfigDict(env_prefix="K8S_")
    
    in_cluster: bool = Field(
        default=False,
        description="Whether running inside Kubernetes cluster"
    )
    kubeconfig_path: str = Field(
        default="~/.kube/config",
        description="Path to kubeconfig file"
    )
    default_namespace: str = Field(
        default="default",
        description="Default namespace for operations"
    )


class AgentSettings(BaseSettings):
    """Main agent settings."""
    
    model_config = SettingsConfigDict(env_prefix="AGENT_")
    
    name: str = Field(
        default="devops-ai-agent",
        description="Agent name"
    )
    app_branch: str = Field(
        default="main",
        description="Application branch this agent is responsible for"
    )
    log_level: str = Field(
        default="INFO",
        description="Logging level"
    )
    
    # API settings
    api_host: str = Field(default="0.0.0.0")
    api_port: int = Field(default=8080)


class Settings(BaseSettings):
    """Main settings container."""
    
    llm: LLMSettings = Field(default_factory=LLMSettings)
    knowledge_base: KnowledgeBaseSettings = Field(default_factory=KnowledgeBaseSettings)
    escalation: EscalationSettings = Field(default_factory=EscalationSettings)
    kubernetes: KubernetesSettings = Field(default_factory=KubernetesSettings)
    agent: AgentSettings = Field(default_factory=AgentSettings)


def get_settings() -> Settings:
    """Get application settings."""
    return Settings()
