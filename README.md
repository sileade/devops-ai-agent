# DevOps AI Agent

<p align="center">
  <img src="docs/images/logo.png" alt="DevOps AI Agent Logo" width="200">
</p>

<p align="center">
  <strong>AI-powered DevOps automation agent with self-learning capabilities</strong>
</p>

<p align="center">
  <a href="#features">Features</a> •
  <a href="#quick-start">Quick Start</a> •
  <a href="#architecture">Architecture</a> •
  <a href="#configuration">Configuration</a> •
  <a href="#api">API</a> •
  <a href="#contributing">Contributing</a>
</p>

---

## Overview

DevOps AI Agent is an intelligent automation system that handles routine DevOps tasks autonomously. It learns from experience, escalates to humans when needed, and adapts to your specific infrastructure.

### Key Capabilities

- **Autonomous Problem Solving**: Diagnoses and resolves common infrastructure issues
- **Self-Learning**: Improves over time using RAG and human feedback
- **Smart Escalation**: Escalates to humans after 10 failed attempts
- **Multi-App Support**: Isolated branches for different applications
- **Extensible Skills**: Easy to add new automation capabilities

## Features

### 🤖 AI-Powered Agent

The agent uses LLMs (OpenAI GPT-4 or local Ollama models) to understand problems, plan solutions, and execute actions using a library of DevOps skills.

### 📚 Self-Learning System

Every action is recorded in a knowledge base. Successful solutions are reused for similar problems. Human feedback has the highest learning weight.

### 🚨 Smart Escalation

After 10 failed attempts, the system automatically:
- Creates an incident in PagerDuty
- Sends notifications to Slack/Telegram
- Collects all context for the human operator
- Deduplicates incidents to prevent alert storms

### 🌿 Application Branching

Each application gets:
- Isolated Git branch for configurations
- Separate Kubernetes namespace
- Dedicated knowledge base collection
- Custom skills and policies

## Quick Start

### Option 1: Docker Compose (Recommended)

```bash
# Clone the repository
git clone https://github.com/sileade/devops-ai-agent.git
cd devops-ai-agent

# Configure environment
cp deploy/docker/.env.example deploy/docker/.env
# Edit .env with your settings (especially OPENAI_API_KEY)

# Start all services
cd deploy/docker
docker-compose up -d

# Check status
docker-compose ps
```

### Option 2: Quick Install (Debian/Proxmox LXC)

```bash
# One-line install
curl -sSL https://raw.githubusercontent.com/sileade/devops-ai-agent/main/deploy/proxmox/install.sh | sudo bash

# Or with options
sudo ./deploy/proxmox/install.sh --openai-key YOUR_KEY

# For local LLM (Ollama)
sudo ./deploy/proxmox/install.sh --with-ollama
```

### Option 3: Kubernetes

```bash
# Apply manifests
kubectl apply -f deploy/kubernetes/deployment.yaml

# Or use Helm
helm install devops-agent ./deploy/kubernetes/helm \
  --set llm.openai.apiKey=YOUR_KEY
```

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        Event Sources                             │
│  ┌──────────┐  ┌──────────────────┐  ┌────────────────┐         │
│  │ GitLab   │  │ Prometheus/      │  │ Telegram Bot   │         │
│  │ CI/CD    │  │ Alertmanager     │  │                │         │
│  └────┬─────┘  └────────┬─────────┘  └───────┬────────┘         │
└───────┼─────────────────┼────────────────────┼──────────────────┘
        │                 │                    │
        └────────────────►│◄───────────────────┘
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Central Orchestrator                          │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐       │
│  │ Event Router │─►│ Task Queue   │─►│ Agent Spawner    │       │
│  │              │  │ (Redis)      │  │                  │       │
│  └──────────────┘  └──────────────┘  └────────┬─────────┘       │
└───────────────────────────────────────────────┼─────────────────┘
                                                │
        ┌───────────────────────────────────────┼───────────────┐
        ▼                   ▼                   ▼               │
┌──────────────┐  ┌──────────────┐  ┌──────────────┐            │
│ CI/CD Agent  │  │ Monitoring   │  │ Security     │  AI Agents │
│              │  │ Agent        │  │ Agent        │            │
└──────┬───────┘  └──────┬───────┘  └──────┬───────┘            │
       │                 │                 │                    │
       └─────────────────┼─────────────────┘                    │
                         ▼                                      │
┌─────────────────────────────────────────────────────────────────┐
│                      Skill Library                               │
│  ┌────────┐ ┌──────────┐ ┌─────┐ ┌────────────────┐ ┌────────┐ │
│  │kubectl │ │terraform │ │ git │ │prometheus_api  │ │trivy   │ │
│  └────────┘ └──────────┘ └─────┘ └────────────────┘ └────────┘ │
└─────────────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                    Knowledge Base                                │
│  ┌──────────────────────┐  ┌──────────────────────┐             │
│  │ Vector DB (Chroma)   │  │ PostgreSQL           │             │
│  │ Semantic Search      │  │ Metadata & Stats     │             │
│  └──────────────────────┘  └──────────────────────┘             │
└─────────────────────────────────────────────────────────────────┘
                         │
                         ▼
┌─────────────────────────────────────────────────────────────────┐
│                   Escalation System                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐           │
│  │ PagerDuty    │  │ Slack        │  │ Telegram     │           │
│  └──────────────┘  └──────────────┘  └──────────────┘           │
└─────────────────────────────────────────────────────────────────┘
```

## Configuration

### Environment Variables

| Variable | Description | Default |
|----------|-------------|---------|
| `LLM_PROVIDER` | LLM provider (openai/ollama) | `openai` |
| `LLM_MODEL` | Model name | `gpt-4.1-mini` |
| `LLM_OPENAI_API_KEY` | OpenAI API key | - |
| `ESCALATION_MAX_RETRIES` | Max retries before escalation | `10` |
| `ESCALATION_SLACK_ENABLED` | Enable Slack notifications | `false` |
| `ESCALATION_TELEGRAM_ENABLED` | Enable Telegram notifications | `false` |
| `K8S_IN_CLUSTER` | Running inside Kubernetes | `false` |
| `AGENT_APP_BRANCH` | Application branch context | `main` |

See [Configuration Guide](docs/configuration.md) for full details.

## API

### Submit a Task

```bash
curl -X POST http://localhost:8080/tasks \
  -H "Content-Type: application/json" \
  -d '{
    "goal": "Check why pods in namespace production are crashing",
    "app_branch": "app/production"
  }'
```

### Get Task Result

```bash
curl http://localhost:8080/tasks/{task_id}
```

### List Available Skills

```bash
curl http://localhost:8080/skills
```

### Submit Human Feedback

```bash
curl -X POST http://localhost:8080/feedback \
  -H "Content-Type: application/json" \
  -d '{
    "entry_id": "abc123",
    "success": true,
    "feedback": "Solution worked, but could be faster"
  }'
```

## Available Skills

| Skill | Description |
|-------|-------------|
| `get_pod_logs` | Get logs from Kubernetes pods |
| `list_pods` | List pods in a namespace |
| `restart_deployment` | Restart a Kubernetes deployment |
| `scale_deployment` | Scale deployment replicas |
| `query_prometheus` | Query Prometheus metrics |
| `query_prometheus_range` | Query metrics over time range |
| `get_active_alerts` | Get active alerts from Alertmanager |
| `git_log` | Get git commit history |
| `git_diff` | Get diff between commits |
| `git_checkout` | Checkout a branch |

## Adding Custom Skills

```python
from src.skills.base import BaseSkill, SkillResult

class MyCustomSkill(BaseSkill):
    name = "my_custom_skill"
    description = "Does something useful"
    
    def get_parameters_schema(self):
        return {
            "type": "object",
            "properties": {
                "param1": {"type": "string", "description": "First parameter"}
            },
            "required": ["param1"]
        }
    
    async def execute(self, param1: str, **kwargs) -> SkillResult:
        # Your implementation here
        return SkillResult(success=True, output="Done!")
```

## Self-Learning Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│ New Problem │────►│ Search KB   │────►│ Found?      │
└─────────────┘     └─────────────┘     └──────┬──────┘
                                               │
                    ┌──────────────────────────┼──────────────────────┐
                    │ Yes                      │                  No  │
                    ▼                          │                      ▼
            ┌───────────────┐                  │              ┌───────────────┐
            │ Adapt & Apply │                  │              │ LLM Generates │
            │ Solution      │                  │              │ New Plan      │
            └───────┬───────┘                  │              └───────┬───────┘
                    │                          │                      │
                    └──────────────────────────┼──────────────────────┘
                                               ▼
                                       ┌───────────────┐
                                       │ Execute       │
                                       │ Actions       │
                                       └───────┬───────┘
                                               │
                                       ┌───────┴───────┐
                                       │ Success?      │
                                       └───────┬───────┘
                                               │
                    ┌──────────────────────────┼──────────────────────┐
                    │ Yes                      │                  No  │
                    ▼                          │                      ▼
            ┌───────────────┐                  │              ┌───────────────┐
            │ Save to KB    │                  │              │ Retry < 10?   │
            │ (+weight)     │                  │              └───────┬───────┘
            └───────────────┘                  │                      │
                                               │         ┌────────────┼────────────┐
                                               │         │ Yes        │        No  │
                                               │         ▼            │            ▼
                                               │ ┌───────────────┐    │    ┌───────────────┐
                                               │ │ Try Different │    │    │ Escalate to   │
                                               │ │ Approach      │    │    │ Human         │
                                               │ └───────────────┘    │    └───────────────┘
                                               │                      │            │
                                               └──────────────────────┘            │
                                                                                   ▼
                                                                           ┌───────────────┐
                                                                           │ Human Solves  │
                                                                           │ + Feedback    │
                                                                           └───────┬───────┘
                                                                                   │
                                                                                   ▼
                                                                           ┌───────────────┐
                                                                           │ Save to KB    │
                                                                           │ (high weight) │
                                                                           └───────────────┘
```

## Project Structure

```
devops-ai-agent/
├── src/
│   ├── agent/           # AI Agent core
│   │   ├── core.py      # Main agent implementation
│   │   └── __init__.py
│   ├── skills/          # Skill library
│   │   ├── base.py      # Base skill class
│   │   ├── kubernetes_skills.py
│   │   ├── prometheus_skills.py
│   │   ├── git_skills.py
│   │   └── __init__.py
│   ├── knowledge/       # Knowledge base
│   │   ├── knowledge_base.py
│   │   └── __init__.py
│   ├── escalation/      # Escalation system
│   │   ├── escalation_manager.py
│   │   └── __init__.py
│   └── api/             # REST API
│       ├── main.py
│       └── __init__.py
├── config/              # Configuration
│   ├── settings.py
│   └── __init__.py
├── deploy/
│   ├── docker/          # Docker deployment
│   │   ├── Dockerfile
│   │   └── docker-compose.yml
│   ├── kubernetes/      # Kubernetes deployment
│   │   ├── deployment.yaml
│   │   └── helm/
│   └── proxmox/         # Proxmox LXC quick install
│       └── install.sh
├── docs/                # Documentation
├── tests/               # Tests
├── examples/            # Usage examples
├── pyproject.toml       # Python project config
└── README.md
```

## Quick Update

After pulling updates from the repository:

```bash
cd /opt/devops-ai-agent
git pull
cd deploy/docker
docker-compose down
docker-compose build
docker-compose up -d
```

## Contributing

Contributions are welcome! Please read our [Contributing Guide](CONTRIBUTING.md) for details.

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Acknowledgments

- [LangChain](https://langchain.com/) - LLM framework
- [ChromaDB](https://www.trychroma.com/) - Vector database
- [kagent](https://kagent.dev/) - Inspiration for Kubernetes AI agents
