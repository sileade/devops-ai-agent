"""
Prometheus monitoring skills for DevOps AI Agent.
"""

from typing import Any
from datetime import datetime, timedelta
import httpx

from .base import BaseSkill, SkillResult


class QueryPrometheusSkill(BaseSkill):
    """Skill to query Prometheus metrics."""
    
    name = "query_prometheus"
    description = "Query Prometheus for current metric values using PromQL."
    
    def __init__(self, prometheus_url: str = "http://localhost:9090"):
        super().__init__()
        self.prometheus_url = prometheus_url.rstrip("/")
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "PromQL query to execute"
                }
            },
            "required": ["query"]
        }
    
    async def execute(self, query: str, **kwargs: Any) -> SkillResult:
        try:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.prometheus_url}/api/v1/query",
                    params={"query": query},
                    timeout=30.0
                )
                response.raise_for_status()
                data = response.json()
            
            if data["status"] != "success":
                return SkillResult(
                    success=False,
                    error=f"Prometheus query failed: {data.get('error', 'Unknown error')}"
                )
            
            return SkillResult(
                success=True,
                output=data["data"]["result"],
                metadata={
                    "query": query,
                    "result_type": data["data"]["resultType"]
                }
            )
            
        except httpx.HTTPError as e:
            return SkillResult(
                success=False,
                error=f"HTTP error querying Prometheus: {str(e)}"
            )


class QueryPrometheusRangeSkill(BaseSkill):
    """Skill to query Prometheus metrics over a time range."""
    
    name = "query_prometheus_range"
    description = "Query Prometheus for metric values over a time range using PromQL."
    
    def __init__(self, prometheus_url: str = "http://localhost:9090"):
        super().__init__()
        self.prometheus_url = prometheus_url.rstrip("/")
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "PromQL query to execute"
                },
                "start_minutes_ago": {
                    "type": "integer",
                    "description": "Start time in minutes ago",
                    "default": 60
                },
                "end_minutes_ago": {
                    "type": "integer",
                    "description": "End time in minutes ago (0 = now)",
                    "default": 0
                },
                "step": {
                    "type": "string",
                    "description": "Query resolution step (e.g., '1m', '5m')",
                    "default": "1m"
                }
            },
            "required": ["query"]
        }
    
    async def execute(
        self,
        query: str,
        start_minutes_ago: int = 60,
        end_minutes_ago: int = 0,
        step: str = "1m",
        **kwargs: Any
    ) -> SkillResult:
        try:
            now = datetime.now()
            start = now - timedelta(minutes=start_minutes_ago)
            end = now - timedelta(minutes=end_minutes_ago)
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.prometheus_url}/api/v1/query_range",
                    params={
                        "query": query,
                        "start": start.timestamp(),
                        "end": end.timestamp(),
                        "step": step
                    },
                    timeout=30.0
                )
                response.raise_for_status()
                data = response.json()
            
            if data["status"] != "success":
                return SkillResult(
                    success=False,
                    error=f"Prometheus query failed: {data.get('error', 'Unknown error')}"
                )
            
            return SkillResult(
                success=True,
                output=data["data"]["result"],
                metadata={
                    "query": query,
                    "start": start.isoformat(),
                    "end": end.isoformat(),
                    "step": step
                }
            )
            
        except httpx.HTTPError as e:
            return SkillResult(
                success=False,
                error=f"HTTP error querying Prometheus: {str(e)}"
            )


class GetActiveAlertsSkill(BaseSkill):
    """Skill to get active alerts from Prometheus/Alertmanager."""
    
    name = "get_active_alerts"
    description = "Get list of currently active alerts from Prometheus Alertmanager."
    
    def __init__(self, alertmanager_url: str = "http://localhost:9093"):
        super().__init__()
        self.alertmanager_url = alertmanager_url.rstrip("/")
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "filter": {
                    "type": "string",
                    "description": "Filter alerts by label (e.g., 'severity=critical')"
                }
            },
            "required": []
        }
    
    async def execute(self, filter: str | None = None, **kwargs: Any) -> SkillResult:
        try:
            params = {}
            if filter:
                params["filter"] = filter
            
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.alertmanager_url}/api/v2/alerts",
                    params=params,
                    timeout=30.0
                )
                response.raise_for_status()
                alerts = response.json()
            
            # Simplify alert data
            simplified_alerts = []
            for alert in alerts:
                simplified_alerts.append({
                    "name": alert.get("labels", {}).get("alertname", "Unknown"),
                    "severity": alert.get("labels", {}).get("severity", "unknown"),
                    "status": alert.get("status", {}).get("state", "unknown"),
                    "summary": alert.get("annotations", {}).get("summary", ""),
                    "description": alert.get("annotations", {}).get("description", ""),
                    "starts_at": alert.get("startsAt", ""),
                    "labels": alert.get("labels", {})
                })
            
            return SkillResult(
                success=True,
                output=simplified_alerts,
                metadata={
                    "total_alerts": len(simplified_alerts),
                    "filter": filter
                }
            )
            
        except httpx.HTTPError as e:
            return SkillResult(
                success=False,
                error=f"HTTP error querying Alertmanager: {str(e)}"
            )
