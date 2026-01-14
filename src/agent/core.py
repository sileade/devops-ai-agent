"""
Core AI Agent implementation for DevOps automation.
"""

import json
from typing import Any
from dataclasses import dataclass, field
import structlog

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder

from config import get_settings
from src.skills import SKILL_REGISTRY, BaseSkill, SkillResult
from src.knowledge.knowledge_base import KnowledgeBase
from src.escalation.escalation_manager import EscalationManager

logger = structlog.get_logger()


@dataclass
class AgentContext:
    """Context for agent execution."""
    
    task_id: str
    app_branch: str
    goal: str
    metadata: dict[str, Any] = field(default_factory=dict)
    history: list[dict[str, Any]] = field(default_factory=list)
    attempt: int = 0


@dataclass
class AgentResult:
    """Result of agent execution."""
    
    success: bool
    output: Any
    actions_taken: list[dict[str, Any]]
    escalated: bool = False
    error: str | None = None


class DevOpsAgent:
    """
    Main DevOps AI Agent.
    
    Responsible for:
    - Analyzing incoming tasks
    - Planning and executing actions using skills
    - Learning from experience via knowledge base
    - Escalating to humans after max retries
    """
    
    SYSTEM_PROMPT = """You are an expert DevOps AI Agent responsible for automating infrastructure and deployment tasks.

Your capabilities include:
- Kubernetes cluster management (pods, deployments, services)
- Monitoring and alerting (Prometheus, Alertmanager)
- Git operations and CI/CD pipeline management
- Infrastructure troubleshooting and remediation

Current application context: {app_branch}

Available tools:
{tools_description}

When solving a problem:
1. First, analyze the situation and gather relevant information
2. Look for similar past solutions in the knowledge base
3. Plan your approach step by step
4. Execute actions using the available tools
5. Verify the results

If you cannot solve the problem after multiple attempts, clearly state what you tried and why it failed.

Always respond with a JSON object containing:
{{
    "thought": "Your reasoning about the current situation",
    "action": "tool_name" or "final_answer",
    "action_input": {{...}} or "Your final answer"
}}
"""
    
    def __init__(
        self,
        knowledge_base: KnowledgeBase | None = None,
        escalation_manager: EscalationManager | None = None,
    ):
        self.settings = get_settings()
        self.logger = logger.bind(component="agent")
        
        # Initialize LLM
        self.llm = self._init_llm()
        
        # Initialize skills
        self.skills: dict[str, BaseSkill] = self._init_skills()
        
        # Knowledge base for learning
        self.knowledge_base = knowledge_base
        
        # Escalation manager
        self.escalation_manager = escalation_manager
        
        self.logger.info(
            "Agent initialized",
            skills=list(self.skills.keys()),
            llm_provider=self.settings.llm.provider
        )
    
    def _init_llm(self) -> ChatOpenAI:
        """Initialize the LLM based on settings."""
        settings = self.settings.llm
        
        if settings.provider == "openai":
            return ChatOpenAI(
                model=settings.model,
                temperature=settings.temperature,
                max_tokens=settings.max_tokens,
                api_key=settings.openai_api_key or None,
                base_url=settings.openai_base_url if settings.openai_base_url != "https://api.openai.com/v1" else None,
            )
        elif settings.provider == "ollama":
            return ChatOpenAI(
                model=settings.model,
                temperature=settings.temperature,
                base_url=f"{settings.ollama_base_url}/v1",
                api_key="ollama",  # Ollama doesn't need a real key
            )
        else:
            raise ValueError(f"Unknown LLM provider: {settings.provider}")
    
    def _init_skills(self) -> dict[str, BaseSkill]:
        """Initialize all available skills."""
        skills = {}
        k8s_settings = self.settings.kubernetes
        
        for name, skill_class in SKILL_REGISTRY.items():
            try:
                # Pass Kubernetes settings to K8s skills
                if "kubernetes" in skill_class.__module__:
                    skills[name] = skill_class(
                        in_cluster=k8s_settings.in_cluster,
                        kubeconfig_path=k8s_settings.kubeconfig_path
                    )
                else:
                    skills[name] = skill_class()
            except Exception as e:
                self.logger.warning(f"Failed to initialize skill {name}: {e}")
        
        return skills
    
    def _get_tools_description(self) -> str:
        """Generate description of available tools for the LLM."""
        descriptions = []
        for name, skill in self.skills.items():
            params = json.dumps(skill.get_parameters_schema(), indent=2)
            descriptions.append(f"- {name}: {skill.description}\n  Parameters: {params}")
        return "\n".join(descriptions)
    
    async def _search_knowledge_base(self, context: AgentContext) -> list[dict[str, Any]]:
        """Search knowledge base for similar problems and solutions."""
        if not self.knowledge_base:
            return []
        
        try:
            results = await self.knowledge_base.search(
                query=context.goal,
                app_branch=context.app_branch,
                limit=3
            )
            return results
        except Exception as e:
            self.logger.warning(f"Knowledge base search failed: {e}")
            return []
    
    async def _execute_skill(self, skill_name: str, params: dict[str, Any]) -> SkillResult:
        """Execute a skill with given parameters."""
        if skill_name not in self.skills:
            return SkillResult(
                success=False,
                error=f"Unknown skill: {skill_name}"
            )
        
        skill = self.skills[skill_name]
        return await skill.validate_and_execute(**params)
    
    async def _save_to_knowledge_base(
        self,
        context: AgentContext,
        result: AgentResult,
        human_feedback: str | None = None
    ) -> None:
        """Save execution result to knowledge base for learning."""
        if not self.knowledge_base:
            return
        
        try:
            await self.knowledge_base.save(
                problem=context.goal,
                solution=result.actions_taken,
                app_branch=context.app_branch,
                success=result.success,
                human_feedback=human_feedback,
                metadata=context.metadata
            )
        except Exception as e:
            self.logger.warning(f"Failed to save to knowledge base: {e}")
    
    async def run(self, context: AgentContext) -> AgentResult:
        """
        Run the agent to solve a task.
        
        Args:
            context: Agent context with task details
            
        Returns:
            AgentResult with execution outcome
        """
        self.logger.info(
            "Starting agent run",
            task_id=context.task_id,
            goal=context.goal,
            attempt=context.attempt
        )
        
        actions_taken = []
        max_iterations = 10
        
        # Search knowledge base for similar solutions
        similar_solutions = await self._search_knowledge_base(context)
        if similar_solutions:
            self.logger.info(f"Found {len(similar_solutions)} similar solutions")
        
        # Build system prompt
        system_prompt = self.SYSTEM_PROMPT.format(
            app_branch=context.app_branch,
            tools_description=self._get_tools_description()
        )
        
        messages = [SystemMessage(content=system_prompt)]
        
        # Add similar solutions as context
        if similar_solutions:
            solutions_text = "Similar past solutions:\n"
            for sol in similar_solutions:
                solutions_text += f"- Problem: {sol['problem']}\n  Solution: {sol['solution']}\n"
            messages.append(HumanMessage(content=solutions_text))
        
        # Add the current goal
        messages.append(HumanMessage(content=f"Task: {context.goal}"))
        
        # Agent loop
        for iteration in range(max_iterations):
            try:
                response = await self.llm.ainvoke(messages)
                response_text = response.content
                
                # Parse response
                try:
                    # Try to extract JSON from response
                    json_start = response_text.find("{")
                    json_end = response_text.rfind("}") + 1
                    if json_start >= 0 and json_end > json_start:
                        response_json = json.loads(response_text[json_start:json_end])
                    else:
                        response_json = {"action": "final_answer", "action_input": response_text}
                except json.JSONDecodeError:
                    response_json = {"action": "final_answer", "action_input": response_text}
                
                thought = response_json.get("thought", "")
                action = response_json.get("action", "final_answer")
                action_input = response_json.get("action_input", {})
                
                self.logger.info(
                    "Agent iteration",
                    iteration=iteration,
                    thought=thought[:100],
                    action=action
                )
                
                # Check if agent is done
                if action == "final_answer":
                    result = AgentResult(
                        success=True,
                        output=action_input,
                        actions_taken=actions_taken
                    )
                    await self._save_to_knowledge_base(context, result)
                    return result
                
                # Execute skill
                if isinstance(action_input, str):
                    action_input = {"input": action_input}
                
                skill_result = await self._execute_skill(action, action_input)
                
                actions_taken.append({
                    "skill": action,
                    "params": action_input,
                    "result": skill_result.model_dump()
                })
                
                # Add result to messages
                messages.append(AIMessage(content=response_text))
                messages.append(HumanMessage(
                    content=f"Tool result: {json.dumps(skill_result.model_dump())}"
                ))
                
            except Exception as e:
                self.logger.error(f"Agent iteration error: {e}")
                messages.append(HumanMessage(content=f"Error occurred: {str(e)}"))
        
        # Max iterations reached without solution
        result = AgentResult(
            success=False,
            output=None,
            actions_taken=actions_taken,
            error="Max iterations reached without finding a solution"
        )
        
        # Check if we should escalate
        if self.escalation_manager:
            context.attempt += 1
            if context.attempt >= self.settings.escalation.max_retries:
                await self.escalation_manager.escalate(context, result)
                result.escalated = True
        
        await self._save_to_knowledge_base(context, result)
        return result
