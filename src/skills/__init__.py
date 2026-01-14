"""
Skills module for DevOps AI Agent.
Contains all available skills that the agent can use.
"""

from typing import Type
from .base import BaseSkill, SkillResult
from .kubernetes_skills import (
    GetPodLogsSkill,
    ListPodsSkill,
    RestartDeploymentSkill,
    ScaleDeploymentSkill,
)
from .prometheus_skills import (
    QueryPrometheusSkill,
    QueryPrometheusRangeSkill,
    GetActiveAlertsSkill,
)
from .git_skills import (
    GitLogSkill,
    GitDiffSkill,
    GitCheckoutSkill,
)


# Registry of all available skills
SKILL_REGISTRY: dict[str, Type[BaseSkill]] = {
    # Kubernetes skills
    "get_pod_logs": GetPodLogsSkill,
    "list_pods": ListPodsSkill,
    "restart_deployment": RestartDeploymentSkill,
    "scale_deployment": ScaleDeploymentSkill,
    
    # Prometheus skills
    "query_prometheus": QueryPrometheusSkill,
    "query_prometheus_range": QueryPrometheusRangeSkill,
    "get_active_alerts": GetActiveAlertsSkill,
    
    # Git skills
    "git_log": GitLogSkill,
    "git_diff": GitDiffSkill,
    "git_checkout": GitCheckoutSkill,
}


def get_skill(skill_name: str) -> Type[BaseSkill] | None:
    """Get a skill class by name."""
    return SKILL_REGISTRY.get(skill_name)


def list_skills() -> list[str]:
    """List all available skill names."""
    return list(SKILL_REGISTRY.keys())


__all__ = [
    "BaseSkill",
    "SkillResult",
    "SKILL_REGISTRY",
    "get_skill",
    "list_skills",
    # Kubernetes
    "GetPodLogsSkill",
    "ListPodsSkill",
    "RestartDeploymentSkill",
    "ScaleDeploymentSkill",
    # Prometheus
    "QueryPrometheusSkill",
    "QueryPrometheusRangeSkill",
    "GetActiveAlertsSkill",
    # Git
    "GitLogSkill",
    "GitDiffSkill",
    "GitCheckoutSkill",
]
