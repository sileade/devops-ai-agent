"""
Kubernetes skills for DevOps AI Agent.
"""

from typing import Any
from kubernetes import client, config
from kubernetes.client.rest import ApiException

from .base import BaseSkill, SkillResult


class GetPodLogsSkill(BaseSkill):
    """Skill to get logs from Kubernetes pods."""
    
    name = "get_pod_logs"
    description = "Get logs from a Kubernetes pod. Useful for debugging application issues."
    
    def __init__(self, in_cluster: bool = False, kubeconfig_path: str | None = None):
        super().__init__()
        
        if in_cluster:
            config.load_incluster_config()
        else:
            config.load_kube_config(config_file=kubeconfig_path)
        
        self.core_v1 = client.CoreV1Api()
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "pod_name": {
                    "type": "string",
                    "description": "Name of the pod to get logs from"
                },
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace",
                    "default": "default"
                },
                "container": {
                    "type": "string",
                    "description": "Container name (optional, for multi-container pods)"
                },
                "tail_lines": {
                    "type": "integer",
                    "description": "Number of lines to return from the end",
                    "default": 100
                }
            },
            "required": ["pod_name"]
        }
    
    async def execute(
        self,
        pod_name: str,
        namespace: str = "default",
        container: str | None = None,
        tail_lines: int = 100,
        **kwargs: Any
    ) -> SkillResult:
        try:
            logs = self.core_v1.read_namespaced_pod_log(
                name=pod_name,
                namespace=namespace,
                container=container,
                tail_lines=tail_lines
            )
            
            return SkillResult(
                success=True,
                output=logs,
                metadata={
                    "pod_name": pod_name,
                    "namespace": namespace,
                    "lines_returned": len(logs.split("\n"))
                }
            )
            
        except ApiException as e:
            return SkillResult(
                success=False,
                error=f"Kubernetes API error: {e.reason}",
                metadata={"status_code": e.status}
            )


class ListPodsSkill(BaseSkill):
    """Skill to list pods in a namespace."""
    
    name = "list_pods"
    description = "List all pods in a Kubernetes namespace with their status."
    
    def __init__(self, in_cluster: bool = False, kubeconfig_path: str | None = None):
        super().__init__()
        
        if in_cluster:
            config.load_incluster_config()
        else:
            config.load_kube_config(config_file=kubeconfig_path)
        
        self.core_v1 = client.CoreV1Api()
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace",
                    "default": "default"
                },
                "label_selector": {
                    "type": "string",
                    "description": "Label selector to filter pods (e.g., 'app=nginx')"
                }
            },
            "required": []
        }
    
    async def execute(
        self,
        namespace: str = "default",
        label_selector: str | None = None,
        **kwargs: Any
    ) -> SkillResult:
        try:
            pods = self.core_v1.list_namespaced_pod(
                namespace=namespace,
                label_selector=label_selector
            )
            
            pod_list = []
            for pod in pods.items:
                pod_info = {
                    "name": pod.metadata.name,
                    "namespace": pod.metadata.namespace,
                    "status": pod.status.phase,
                    "ready": all(
                        c.ready for c in (pod.status.container_statuses or [])
                    ),
                    "restarts": sum(
                        c.restart_count for c in (pod.status.container_statuses or [])
                    ),
                    "age": str(pod.metadata.creation_timestamp)
                }
                pod_list.append(pod_info)
            
            return SkillResult(
                success=True,
                output=pod_list,
                metadata={
                    "namespace": namespace,
                    "total_pods": len(pod_list)
                }
            )
            
        except ApiException as e:
            return SkillResult(
                success=False,
                error=f"Kubernetes API error: {e.reason}",
                metadata={"status_code": e.status}
            )


class RestartDeploymentSkill(BaseSkill):
    """Skill to restart a Kubernetes deployment."""
    
    name = "restart_deployment"
    description = "Restart a Kubernetes deployment by triggering a rolling update."
    
    def __init__(self, in_cluster: bool = False, kubeconfig_path: str | None = None):
        super().__init__()
        
        if in_cluster:
            config.load_incluster_config()
        else:
            config.load_kube_config(config_file=kubeconfig_path)
        
        self.apps_v1 = client.AppsV1Api()
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "deployment_name": {
                    "type": "string",
                    "description": "Name of the deployment to restart"
                },
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace",
                    "default": "default"
                }
            },
            "required": ["deployment_name"]
        }
    
    async def execute(
        self,
        deployment_name: str,
        namespace: str = "default",
        **kwargs: Any
    ) -> SkillResult:
        from datetime import datetime, timezone
        
        try:
            # Patch deployment with restart annotation
            patch = {
                "spec": {
                    "template": {
                        "metadata": {
                            "annotations": {
                                "kubectl.kubernetes.io/restartedAt": datetime.now(timezone.utc).isoformat()
                            }
                        }
                    }
                }
            }
            
            self.apps_v1.patch_namespaced_deployment(
                name=deployment_name,
                namespace=namespace,
                body=patch
            )
            
            return SkillResult(
                success=True,
                output=f"Deployment {deployment_name} restart initiated",
                metadata={
                    "deployment_name": deployment_name,
                    "namespace": namespace
                }
            )
            
        except ApiException as e:
            return SkillResult(
                success=False,
                error=f"Kubernetes API error: {e.reason}",
                metadata={"status_code": e.status}
            )


class ScaleDeploymentSkill(BaseSkill):
    """Skill to scale a Kubernetes deployment."""
    
    name = "scale_deployment"
    description = "Scale a Kubernetes deployment to a specified number of replicas."
    
    def __init__(self, in_cluster: bool = False, kubeconfig_path: str | None = None):
        super().__init__()
        
        if in_cluster:
            config.load_incluster_config()
        else:
            config.load_kube_config(config_file=kubeconfig_path)
        
        self.apps_v1 = client.AppsV1Api()
    
    def get_parameters_schema(self) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "deployment_name": {
                    "type": "string",
                    "description": "Name of the deployment to scale"
                },
                "namespace": {
                    "type": "string",
                    "description": "Kubernetes namespace",
                    "default": "default"
                },
                "replicas": {
                    "type": "integer",
                    "description": "Target number of replicas",
                    "minimum": 0
                }
            },
            "required": ["deployment_name", "replicas"]
        }
    
    async def execute(
        self,
        deployment_name: str,
        replicas: int,
        namespace: str = "default",
        **kwargs: Any
    ) -> SkillResult:
        try:
            patch = {"spec": {"replicas": replicas}}
            
            self.apps_v1.patch_namespaced_deployment(
                name=deployment_name,
                namespace=namespace,
                body=patch
            )
            
            return SkillResult(
                success=True,
                output=f"Deployment {deployment_name} scaled to {replicas} replicas",
                metadata={
                    "deployment_name": deployment_name,
                    "namespace": namespace,
                    "replicas": replicas
                }
            )
            
        except ApiException as e:
            return SkillResult(
                success=False,
                error=f"Kubernetes API error: {e.reason}",
                metadata={"status_code": e.status}
            )
