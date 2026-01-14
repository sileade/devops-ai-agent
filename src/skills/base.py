"""
Base skill class for DevOps AI Agent.
All skills inherit from this base class.
"""

from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel, Field
import structlog

logger = structlog.get_logger()


class SkillResult(BaseModel):
    """Result of skill execution."""
    
    success: bool = Field(description="Whether the skill executed successfully")
    output: Any = Field(default=None, description="Output data from the skill")
    error: str | None = Field(default=None, description="Error message if failed")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class BaseSkill(ABC):
    """
    Base class for all DevOps skills.
    
    Skills are atomic operations that the AI agent can perform.
    Each skill should be focused on a single task.
    """
    
    name: str = "base_skill"
    description: str = "Base skill description"
    
    def __init__(self) -> None:
        self.logger = logger.bind(skill=self.name)
    
    @abstractmethod
    async def execute(self, **kwargs: Any) -> SkillResult:
        """
        Execute the skill with given parameters.
        
        Args:
            **kwargs: Skill-specific parameters
            
        Returns:
            SkillResult with execution outcome
        """
        pass
    
    @abstractmethod
    def get_parameters_schema(self) -> dict[str, Any]:
        """
        Get JSON schema for skill parameters.
        
        Returns:
            JSON schema dict describing required parameters
        """
        pass
    
    def to_langchain_tool(self) -> dict[str, Any]:
        """
        Convert skill to LangChain tool format.
        
        Returns:
            Tool definition compatible with LangChain
        """
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.get_parameters_schema(),
        }
    
    async def validate_and_execute(self, **kwargs: Any) -> SkillResult:
        """
        Validate parameters and execute the skill.
        
        Args:
            **kwargs: Skill parameters
            
        Returns:
            SkillResult with execution outcome
        """
        self.logger.info("Executing skill", parameters=kwargs)
        
        try:
            result = await self.execute(**kwargs)
            
            if result.success:
                self.logger.info("Skill executed successfully", output=result.output)
            else:
                self.logger.warning("Skill execution failed", error=result.error)
            
            return result
            
        except Exception as e:
            self.logger.error("Skill execution error", error=str(e))
            return SkillResult(
                success=False,
                error=f"Unexpected error: {str(e)}"
            )
