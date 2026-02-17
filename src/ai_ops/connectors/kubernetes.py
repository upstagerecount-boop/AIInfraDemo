"""
Kubernetes Connector.

Checks pod/deployment status and performs remediation actions.
Install kubernetes if you need this: pip install kubernetes
"""

from typing import Any, Optional
import logging

logger = logging.getLogger(__name__)


class KubernetesConnector:
    """
    Kubernetes connector for pod/deployment management.

    To use:
    1. pip install kubernetes
    2. Ensure kubeconfig is available or configure in-cluster
    """

    def __init__(
        self,
        kubeconfig_path: Optional[str] = None,
        in_cluster: bool = False,
    ):
        """
        Initialize Kubernetes connector.

        Args:
            kubeconfig_path: Path to kubeconfig file (for local development)
            in_cluster: Whether running inside a K8s cluster
        """
        self._kubeconfig_path = kubeconfig_path
        self._in_cluster = in_cluster
        self._client = None
        self._apps_v1 = None

    async def connect(self) -> None:
        """Connect to Kubernetes cluster."""
        try:
            from kubernetes import client, config

            if self._in_cluster:
                config.load_incluster_config()
            elif self._kubeconfig_path:
                config.load_kube_config(config_file=self._kubeconfig_path)
            else:
                config.load_kube_config()

            self._client = client.CoreV1Api()
            self._apps_v1 = client.AppsV1Api()
            logger.info("Connected to Kubernetes")

        except ImportError:
            logger.warning("kubernetes not installed. Run: pip install kubernetes")
        except Exception as e:
            logger.error(f"Failed to connect to Kubernetes: {e}")

    async def get_deployment_status(
        self,
        deployment: str,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """
        Get deployment status.

        Args:
            deployment: Deployment name
            namespace: Kubernetes namespace

        Returns:
            Deployment status information
        """
        if not self._apps_v1:
            return {
                "status": "not_connected",
                "message": "Kubernetes not connected.",
            }

        try:
            dep = self._apps_v1.read_namespaced_deployment(deployment, namespace)

            return {
                "status": "success",
                "deployment": deployment,
                "namespace": namespace,
                "replicas": {
                    "desired": dep.spec.replicas,
                    "ready": dep.status.ready_replicas or 0,
                    "available": dep.status.available_replicas or 0,
                    "unavailable": dep.status.unavailable_replicas or 0,
                },
                "conditions": [
                    {
                        "type": c.type,
                        "status": c.status,
                        "reason": c.reason,
                        "message": c.message,
                    }
                    for c in (dep.status.conditions or [])
                ],
            }

        except Exception as e:
            return {
                "status": "error",
                "deployment": deployment,
                "namespace": namespace,
                "error": str(e),
            }

    async def get_pod_status(
        self,
        pod_name: Optional[str] = None,
        label_selector: Optional[str] = None,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """
        Get pod status by name or label selector.

        Args:
            pod_name: Specific pod name
            label_selector: Label selector (e.g., "app=myapp")
            namespace: Kubernetes namespace

        Returns:
            Pod status information
        """
        if not self._client:
            return {
                "status": "not_connected",
                "message": "Kubernetes not connected.",
            }

        try:
            if pod_name:
                pod = self._client.read_namespaced_pod(pod_name, namespace)
                pods = [pod]
            elif label_selector:
                pod_list = self._client.list_namespaced_pod(
                    namespace, label_selector=label_selector
                )
                pods = pod_list.items
            else:
                return {"status": "error", "error": "Need pod_name or label_selector"}

            pod_statuses = []
            for pod in pods:
                pod_statuses.append({
                    "name": pod.metadata.name,
                    "phase": pod.status.phase,
                    "ready": all(
                        c.ready for c in (pod.status.container_statuses or [])
                    ),
                    "restarts": sum(
                        c.restart_count for c in (pod.status.container_statuses or [])
                    ),
                    "containers": [
                        {
                            "name": c.name,
                            "ready": c.ready,
                            "restart_count": c.restart_count,
                            "state": (
                                "running" if c.state.running else
                                "waiting" if c.state.waiting else
                                "terminated" if c.state.terminated else "unknown"
                            ),
                        }
                        for c in (pod.status.container_statuses or [])
                    ],
                })

            return {
                "status": "success",
                "namespace": namespace,
                "pod_count": len(pod_statuses),
                "pods": pod_statuses,
            }

        except Exception as e:
            return {
                "status": "error",
                "error": str(e),
            }

    async def restart_deployment(
        self,
        deployment: str,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """
        Restart a deployment by updating its annotation.

        Args:
            deployment: Deployment name
            namespace: Kubernetes namespace

        Returns:
            Restart result
        """
        if not self._apps_v1:
            return {
                "status": "not_connected",
                "message": "Kubernetes not connected.",
            }

        try:
            from datetime import datetime

            # Patch the deployment to trigger a rollout restart
            patch = {
                "spec": {
                    "template": {
                        "metadata": {
                            "annotations": {
                                "aios.restart-timestamp": datetime.utcnow().isoformat()
                            }
                        }
                    }
                }
            }

            self._apps_v1.patch_namespaced_deployment(
                deployment, namespace, patch
            )

            return {
                "status": "success",
                "action": "restart",
                "deployment": deployment,
                "namespace": namespace,
                "message": f"Deployment {deployment} restart initiated",
            }

        except Exception as e:
            return {
                "status": "error",
                "action": "restart",
                "deployment": deployment,
                "namespace": namespace,
                "error": str(e),
            }

    async def scale_deployment(
        self,
        deployment: str,
        replicas: int,
        namespace: str = "default",
    ) -> dict[str, Any]:
        """
        Scale a deployment.

        Args:
            deployment: Deployment name
            replicas: Desired replica count
            namespace: Kubernetes namespace

        Returns:
            Scale result
        """
        if not self._apps_v1:
            return {
                "status": "not_connected",
                "message": "Kubernetes not connected.",
            }

        try:
            patch = {"spec": {"replicas": replicas}}

            self._apps_v1.patch_namespaced_deployment_scale(
                deployment, namespace, patch
            )

            return {
                "status": "success",
                "action": "scale",
                "deployment": deployment,
                "namespace": namespace,
                "replicas": replicas,
            }

        except Exception as e:
            return {
                "status": "error",
                "action": "scale",
                "deployment": deployment,
                "error": str(e),
            }
