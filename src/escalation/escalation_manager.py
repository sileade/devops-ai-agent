"""
Escalation Manager for DevOps AI Agent.
Handles escalation to humans after max retries.
"""

import json
import hashlib
from typing import Any, TYPE_CHECKING
from datetime import datetime, timedelta
from dataclasses import dataclass
import structlog

import redis.asyncio as redis
import httpx
from slack_sdk.web.async_client import AsyncWebClient
from telegram import Bot

from config import get_settings

if TYPE_CHECKING:
    from src.agent.core import AgentContext, AgentResult

logger = structlog.get_logger()


@dataclass
class EscalationContext:
    """Context for escalation."""
    
    task_id: str
    problem: str
    app_branch: str
    attempts: int
    actions_taken: list[dict[str, Any]]
    error: str | None
    metadata: dict[str, Any]


class RetryCounter:
    """
    Redis-based retry counter for tracking failed attempts.
    
    Uses Redis to persist retry counts across agent restarts.
    """
    
    def __init__(self, redis_url: str):
        self.redis = redis.from_url(redis_url)
        self.logger = logger.bind(component="retry_counter")
        self.ttl = 86400 * 7  # 7 days TTL for retry counters
    
    def _get_key(self, task_hash: str) -> str:
        """Get Redis key for a task."""
        return f"devops_agent:retry:{task_hash}"
    
    def _hash_task(self, problem: str, app_branch: str) -> str:
        """Generate hash for task deduplication."""
        content = f"{problem}:{app_branch}"
        return hashlib.sha256(content.encode()).hexdigest()[:32]
    
    async def increment(self, problem: str, app_branch: str) -> int:
        """
        Increment retry counter for a task.
        
        Returns:
            Current retry count after increment
        """
        task_hash = self._hash_task(problem, app_branch)
        key = self._get_key(task_hash)
        
        count = await self.redis.incr(key)
        await self.redis.expire(key, self.ttl)
        
        self.logger.debug(
            "Retry counter incremented",
            task_hash=task_hash,
            count=count
        )
        
        return count
    
    async def get_count(self, problem: str, app_branch: str) -> int:
        """Get current retry count for a task."""
        task_hash = self._hash_task(problem, app_branch)
        key = self._get_key(task_hash)
        
        count = await self.redis.get(key)
        return int(count) if count else 0
    
    async def reset(self, problem: str, app_branch: str) -> None:
        """Reset retry counter for a task (e.g., after successful resolution)."""
        task_hash = self._hash_task(problem, app_branch)
        key = self._get_key(task_hash)
        
        await self.redis.delete(key)
        self.logger.debug("Retry counter reset", task_hash=task_hash)
    
    async def close(self) -> None:
        """Close Redis connection."""
        await self.redis.close()


class IncidentDeduplicator:
    """
    Deduplicates incidents to prevent escalation storms.
    
    Tracks open incidents and prevents duplicate escalations
    for the same problem within a time window.
    """
    
    def __init__(self, redis_url: str):
        self.redis = redis.from_url(redis_url)
        self.logger = logger.bind(component="incident_deduplicator")
        self.dedup_window = 3600  # 1 hour deduplication window
    
    def _get_key(self, incident_hash: str) -> str:
        """Get Redis key for incident tracking."""
        return f"devops_agent:incident:{incident_hash}"
    
    def _hash_incident(self, problem: str, app_branch: str) -> str:
        """Generate hash for incident deduplication."""
        content = f"{problem}:{app_branch}"
        return hashlib.sha256(content.encode()).hexdigest()[:32]
    
    async def should_escalate(self, problem: str, app_branch: str) -> tuple[bool, str | None]:
        """
        Check if we should create a new escalation.
        
        Returns:
            Tuple of (should_escalate, existing_incident_id)
        """
        incident_hash = self._hash_incident(problem, app_branch)
        key = self._get_key(incident_hash)
        
        existing = await self.redis.get(key)
        
        if existing:
            incident_data = json.loads(existing)
            self.logger.info(
                "Duplicate incident detected",
                incident_hash=incident_hash,
                existing_id=incident_data.get("incident_id")
            )
            return False, incident_data.get("incident_id")
        
        return True, None
    
    async def record_incident(
        self,
        problem: str,
        app_branch: str,
        incident_id: str
    ) -> None:
        """Record a new incident for deduplication."""
        incident_hash = self._hash_incident(problem, app_branch)
        key = self._get_key(incident_hash)
        
        data = {
            "incident_id": incident_id,
            "created_at": datetime.utcnow().isoformat(),
            "problem": problem[:200],
            "app_branch": app_branch
        }
        
        await self.redis.setex(key, self.dedup_window, json.dumps(data))
        self.logger.info("Incident recorded", incident_hash=incident_hash, incident_id=incident_id)
    
    async def close(self) -> None:
        """Close Redis connection."""
        await self.redis.close()


class SlackNotifier:
    """Slack notification handler."""
    
    def __init__(self, bot_token: str, channel: str):
        self.client = AsyncWebClient(token=bot_token)
        self.channel = channel
        self.logger = logger.bind(component="slack_notifier")
    
    async def send_escalation(self, context: EscalationContext, incident_id: str) -> bool:
        """Send escalation notification to Slack."""
        try:
            # Build message blocks
            blocks = [
                {
                    "type": "header",
                    "text": {
                        "type": "plain_text",
                        "text": "🚨 DevOps AI Agent Escalation",
                        "emoji": True
                    }
                },
                {
                    "type": "section",
                    "fields": [
                        {"type": "mrkdwn", "text": f"*Task ID:*\n{context.task_id}"},
                        {"type": "mrkdwn", "text": f"*App Branch:*\n{context.app_branch}"},
                        {"type": "mrkdwn", "text": f"*Attempts:*\n{context.attempts}"},
                        {"type": "mrkdwn", "text": f"*Incident ID:*\n{incident_id}"}
                    ]
                },
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Problem:*\n```{context.problem[:500]}```"
                    }
                }
            ]
            
            if context.error:
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Last Error:*\n```{context.error[:300]}```"
                    }
                })
            
            # Add actions summary
            if context.actions_taken:
                actions_summary = "\n".join([
                    f"• {a['skill']}: {'✅' if a['result'].get('success') else '❌'}"
                    for a in context.actions_taken[-5:]
                ])
                blocks.append({
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": f"*Recent Actions:*\n{actions_summary}"
                    }
                })
            
            await self.client.chat_postMessage(
                channel=self.channel,
                blocks=blocks,
                text=f"DevOps AI Agent Escalation: {context.problem[:100]}"
            )
            
            self.logger.info("Slack notification sent", channel=self.channel)
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to send Slack notification: {e}")
            return False


class TelegramNotifier:
    """Telegram notification handler."""
    
    def __init__(self, bot_token: str, chat_id: str):
        self.bot = Bot(token=bot_token)
        self.chat_id = chat_id
        self.logger = logger.bind(component="telegram_notifier")
    
    async def send_escalation(self, context: EscalationContext, incident_id: str) -> bool:
        """Send escalation notification to Telegram."""
        try:
            message = f"""🚨 *DevOps AI Agent Escalation*

*Task ID:* `{context.task_id}`
*App Branch:* `{context.app_branch}`
*Attempts:* {context.attempts}
*Incident ID:* `{incident_id}`

*Problem:*
```
{context.problem[:500]}
```
"""
            
            if context.error:
                message += f"""
*Last Error:*
```
{context.error[:300]}
```
"""
            
            await self.bot.send_message(
                chat_id=self.chat_id,
                text=message,
                parse_mode="Markdown"
            )
            
            self.logger.info("Telegram notification sent", chat_id=self.chat_id)
            return True
            
        except Exception as e:
            self.logger.error(f"Failed to send Telegram notification: {e}")
            return False


class PagerDutyNotifier:
    """PagerDuty incident creation handler."""
    
    def __init__(self, api_key: str, service_id: str):
        self.api_key = api_key
        self.service_id = service_id
        self.base_url = "https://api.pagerduty.com"
        self.logger = logger.bind(component="pagerduty_notifier")
    
    async def create_incident(self, context: EscalationContext) -> str | None:
        """Create a PagerDuty incident."""
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/incidents",
                    headers={
                        "Authorization": f"Token token={self.api_key}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "incident": {
                            "type": "incident",
                            "title": f"[DevOps AI Agent] {context.problem[:100]}",
                            "service": {
                                "id": self.service_id,
                                "type": "service_reference"
                            },
                            "urgency": "high",
                            "body": {
                                "type": "incident_body",
                                "details": f"""
Task ID: {context.task_id}
App Branch: {context.app_branch}
Attempts: {context.attempts}

Problem:
{context.problem}

Error:
{context.error or 'N/A'}

Actions Taken:
{json.dumps(context.actions_taken, indent=2)}
"""
                            }
                        }
                    },
                    timeout=30.0
                )
                
                response.raise_for_status()
                data = response.json()
                incident_id = data["incident"]["id"]
                
                self.logger.info("PagerDuty incident created", incident_id=incident_id)
                return incident_id
                
        except Exception as e:
            self.logger.error(f"Failed to create PagerDuty incident: {e}")
            return None


class EscalationManager:
    """
    Main escalation manager.
    
    Coordinates:
    - Retry counting
    - Incident deduplication
    - Multi-channel notifications (Slack, Telegram, PagerDuty)
    """
    
    def __init__(self):
        self.settings = get_settings().escalation
        self.logger = logger.bind(component="escalation_manager")
        
        # Initialize retry counter
        self.retry_counter = RetryCounter(self.settings.redis_url)
        
        # Initialize deduplicator
        self.deduplicator = IncidentDeduplicator(self.settings.redis_url)
        
        # Initialize notifiers
        self.slack_notifier = None
        if self.settings.slack_enabled and self.settings.slack_bot_token:
            self.slack_notifier = SlackNotifier(
                self.settings.slack_bot_token,
                self.settings.slack_channel
            )
        
        self.telegram_notifier = None
        if self.settings.telegram_enabled and self.settings.telegram_bot_token:
            self.telegram_notifier = TelegramNotifier(
                self.settings.telegram_bot_token,
                self.settings.telegram_chat_id
            )
        
        self.pagerduty_notifier = None
        if self.settings.pagerduty_enabled and self.settings.pagerduty_api_key:
            self.pagerduty_notifier = PagerDutyNotifier(
                self.settings.pagerduty_api_key,
                self.settings.pagerduty_service_id
            )
        
        self.logger.info(
            "Escalation manager initialized",
            slack_enabled=self.slack_notifier is not None,
            telegram_enabled=self.telegram_notifier is not None,
            pagerduty_enabled=self.pagerduty_notifier is not None
        )
    
    async def should_escalate(self, problem: str, app_branch: str) -> bool:
        """Check if we should escalate based on retry count."""
        count = await self.retry_counter.get_count(problem, app_branch)
        return count >= self.settings.max_retries
    
    async def record_attempt(self, problem: str, app_branch: str) -> int:
        """Record a failed attempt and return current count."""
        return await self.retry_counter.increment(problem, app_branch)
    
    async def escalate(
        self,
        agent_context: "AgentContext",
        agent_result: "AgentResult"
    ) -> str | None:
        """
        Escalate a problem to human operators.
        
        Args:
            agent_context: Context from the agent
            agent_result: Result from the agent's attempts
            
        Returns:
            Incident ID if created, None otherwise
        """
        # Check for duplicate incidents
        should_create, existing_id = await self.deduplicator.should_escalate(
            agent_context.goal,
            agent_context.app_branch
        )
        
        if not should_create:
            self.logger.info(
                "Skipping duplicate escalation",
                existing_incident=existing_id
            )
            # Still notify about the duplicate occurrence
            return existing_id
        
        # Build escalation context
        context = EscalationContext(
            task_id=agent_context.task_id,
            problem=agent_context.goal,
            app_branch=agent_context.app_branch,
            attempts=agent_context.attempt,
            actions_taken=agent_result.actions_taken,
            error=agent_result.error,
            metadata=agent_context.metadata
        )
        
        # Create incident in PagerDuty
        incident_id = None
        if self.pagerduty_notifier:
            incident_id = await self.pagerduty_notifier.create_incident(context)
        
        if not incident_id:
            # Generate a local incident ID if PagerDuty is not available
            incident_id = f"local-{agent_context.task_id[:8]}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"
        
        # Record incident for deduplication
        await self.deduplicator.record_incident(
            agent_context.goal,
            agent_context.app_branch,
            incident_id
        )
        
        # Send notifications
        if self.slack_notifier:
            await self.slack_notifier.send_escalation(context, incident_id)
        
        if self.telegram_notifier:
            await self.telegram_notifier.send_escalation(context, incident_id)
        
        self.logger.info(
            "Escalation completed",
            incident_id=incident_id,
            task_id=agent_context.task_id
        )
        
        return incident_id
    
    async def resolve(self, problem: str, app_branch: str) -> None:
        """Mark a problem as resolved (resets retry counter)."""
        await self.retry_counter.reset(problem, app_branch)
        self.logger.info("Problem marked as resolved", app_branch=app_branch)
    
    async def close(self) -> None:
        """Close all connections."""
        await self.retry_counter.close()
        await self.deduplicator.close()
