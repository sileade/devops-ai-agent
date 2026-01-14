"""
FastAPI server for DevOps AI Agent.
Provides REST API for task submission and management.
"""

import uuid
from typing import Any
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
import structlog

from config import get_settings
from src.agent import DevOpsAgent, AgentContext, AgentResult
from src.knowledge import KnowledgeBase
from src.escalation import EscalationManager

logger = structlog.get_logger()

# Global instances
agent: DevOpsAgent | None = None
knowledge_base: KnowledgeBase | None = None
escalation_manager: EscalationManager | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    global agent, knowledge_base, escalation_manager
    
    logger.info("Starting DevOps AI Agent API...")
    
    # Initialize components
    try:
        knowledge_base = KnowledgeBase()
        escalation_manager = EscalationManager()
        agent = DevOpsAgent(
            knowledge_base=knowledge_base,
            escalation_manager=escalation_manager
        )
        logger.info("All components initialized successfully")
    except Exception as e:
        logger.warning(f"Some components failed to initialize: {e}")
        # Agent can still work without all components
        agent = DevOpsAgent()
    
    yield
    
    # Cleanup
    if escalation_manager:
        await escalation_manager.close()
    logger.info("DevOps AI Agent API stopped")


app = FastAPI(
    title="DevOps AI Agent API",
    description="AI-powered DevOps automation agent with self-learning capabilities",
    version="0.1.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Request/Response models
class TaskRequest(BaseModel):
    """Request to submit a new task."""
    
    goal: str = Field(..., description="Description of the task to perform")
    app_branch: str = Field(default="main", description="Application branch context")
    metadata: dict[str, Any] = Field(default_factory=dict, description="Additional metadata")


class TaskResponse(BaseModel):
    """Response after task submission."""
    
    task_id: str
    status: str
    message: str


class TaskResultResponse(BaseModel):
    """Response with task execution result."""
    
    task_id: str
    success: bool
    output: Any
    actions_taken: list[dict[str, Any]]
    escalated: bool
    error: str | None


class FeedbackRequest(BaseModel):
    """Request to provide feedback on a solution."""
    
    entry_id: str = Field(..., description="Knowledge base entry ID")
    success: bool = Field(..., description="Whether the solution was successful")
    feedback: str | None = Field(None, description="Human feedback text")


class HealthResponse(BaseModel):
    """Health check response."""
    
    status: str
    version: str
    components: dict[str, str]


# In-memory task storage (replace with Redis/DB in production)
tasks: dict[str, dict[str, Any]] = {}


async def run_task(task_id: str, context: AgentContext) -> None:
    """Background task runner."""
    global agent
    
    if not agent:
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["error"] = "Agent not initialized"
        return
    
    try:
        tasks[task_id]["status"] = "running"
        result = await agent.run(context)
        
        tasks[task_id]["status"] = "completed" if result.success else "failed"
        tasks[task_id]["result"] = result
        
    except Exception as e:
        logger.error(f"Task execution failed: {e}")
        tasks[task_id]["status"] = "failed"
        tasks[task_id]["error"] = str(e)


@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Health check endpoint."""
    components = {
        "agent": "healthy" if agent else "not initialized",
        "knowledge_base": "healthy" if knowledge_base else "not initialized",
        "escalation_manager": "healthy" if escalation_manager else "not initialized",
    }
    
    return HealthResponse(
        status="healthy",
        version="0.1.0",
        components=components
    )


@app.post("/tasks", response_model=TaskResponse)
async def submit_task(request: TaskRequest, background_tasks: BackgroundTasks):
    """Submit a new task for the agent to execute."""
    task_id = str(uuid.uuid4())
    
    context = AgentContext(
        task_id=task_id,
        app_branch=request.app_branch,
        goal=request.goal,
        metadata=request.metadata
    )
    
    tasks[task_id] = {
        "status": "pending",
        "context": context,
        "result": None,
        "error": None
    }
    
    background_tasks.add_task(run_task, task_id, context)
    
    return TaskResponse(
        task_id=task_id,
        status="pending",
        message="Task submitted successfully"
    )


@app.get("/tasks/{task_id}", response_model=TaskResultResponse)
async def get_task_result(task_id: str):
    """Get the result of a submitted task."""
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    
    task = tasks[task_id]
    result = task.get("result")
    
    if result is None:
        return TaskResultResponse(
            task_id=task_id,
            success=False,
            output=None,
            actions_taken=[],
            escalated=False,
            error=task.get("error") or f"Task status: {task['status']}"
        )
    
    return TaskResultResponse(
        task_id=task_id,
        success=result.success,
        output=result.output,
        actions_taken=result.actions_taken,
        escalated=result.escalated,
        error=result.error
    )


@app.get("/tasks")
async def list_tasks(status: str | None = None, limit: int = 50):
    """List all tasks with optional status filter."""
    result = []
    
    for task_id, task in list(tasks.items())[-limit:]:
        if status and task["status"] != status:
            continue
        
        result.append({
            "task_id": task_id,
            "status": task["status"],
            "goal": task["context"].goal,
            "app_branch": task["context"].app_branch
        })
    
    return {"tasks": result, "total": len(result)}


@app.post("/feedback")
async def submit_feedback(request: FeedbackRequest):
    """Submit human feedback for a knowledge base entry."""
    if not knowledge_base:
        raise HTTPException(
            status_code=503,
            detail="Knowledge base not available"
        )
    
    success = await knowledge_base.update_feedback(
        entry_id=request.entry_id,
        success=request.success,
        human_feedback=request.feedback
    )
    
    if not success:
        raise HTTPException(
            status_code=404,
            detail="Knowledge entry not found"
        )
    
    return {"status": "success", "message": "Feedback recorded"}


@app.get("/knowledge/stats")
async def get_knowledge_stats(app_branch: str | None = None):
    """Get knowledge base statistics."""
    if not knowledge_base:
        raise HTTPException(
            status_code=503,
            detail="Knowledge base not available"
        )
    
    stats = await knowledge_base.get_statistics(app_branch)
    return stats


@app.get("/skills")
async def list_skills():
    """List all available skills."""
    if not agent:
        raise HTTPException(
            status_code=503,
            detail="Agent not initialized"
        )
    
    skills = []
    for name, skill in agent.skills.items():
        skills.append({
            "name": name,
            "description": skill.description,
            "parameters": skill.get_parameters_schema()
        })
    
    return {"skills": skills, "total": len(skills)}


if __name__ == "__main__":
    import uvicorn
    
    settings = get_settings()
    uvicorn.run(
        "src.api.main:app",
        host=settings.agent.api_host,
        port=settings.agent.api_port,
        reload=True
    )
