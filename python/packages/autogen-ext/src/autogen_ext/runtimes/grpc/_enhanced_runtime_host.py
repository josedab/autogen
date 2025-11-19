"""Enhanced runtime host with load balancing and health checking."""

from __future__ import annotations

import asyncio
import logging
import signal
from datetime import datetime
from typing import Any, Sequence

from ._constants import GRPC_IMPORT_ERROR_STR
from ._health_checker import HealthCheckManager, HealthChecker, HeartbeatHealthChecker
from ._load_balancer import LoadBalancer, RoundRobinBalancer, WorkerInfo
from ._type_helpers import ChannelArgumentType
from ._worker_runtime_host_servicer import GrpcWorkerAgentRuntimeHostServicer

try:
    import grpc
except ImportError as e:
    raise ImportError(GRPC_IMPORT_ERROR_STR) from e

from .protos import agent_worker_pb2_grpc

logger = logging.getLogger("autogen_core")


class NoHealthyWorkersError(Exception):
    """Raised when no healthy workers are available for an agent type."""

    def __init__(self, agent_type: str):
        self.agent_type = agent_type
        super().__init__(f"No healthy workers available for agent type: {agent_type}")


class EnhancedRuntimeHost:
    """Enhanced gRPC runtime host with load balancing and health checking.

    This host extends the base functionality with:
    - Load balancing across multiple workers
    - Health checking and automatic failover
    - Worker metrics and monitoring
    - Graceful handling of worker failures

    Example:
        ```python
        from autogen_ext.runtimes.grpc import (
            EnhancedRuntimeHost,
            LeastConnectionsBalancer,
            GrpcHealthChecker,
        )

        host = EnhancedRuntimeHost(
            address="0.0.0.0:50051",
            load_balancer=LeastConnectionsBalancer(),
            health_checker=GrpcHealthChecker(timeout=5.0),
            health_check_interval=10.0,
        )

        host.start()
        await host.stop_when_signal()
        ```
    """

    def __init__(
        self,
        address: str,
        *,
        load_balancer: LoadBalancer | None = None,
        health_checker: HealthChecker | None = None,
        health_check_interval: float = 10.0,
        extra_grpc_config: ChannelArgumentType | None = None,
    ) -> None:
        """Initialize enhanced runtime host.

        Args:
            address: Address to bind the gRPC server
            load_balancer: Load balancer for distributing work (default: RoundRobin)
            health_checker: Health checker for monitoring workers (default: Heartbeat)
            health_check_interval: Interval between health checks in seconds
            extra_grpc_config: Additional gRPC configuration
        """
        self._address = address
        self._load_balancer = load_balancer or RoundRobinBalancer()
        self._health_checker = health_checker or HeartbeatHealthChecker()

        # Set up gRPC server with enhanced servicer
        self._server = grpc.aio.server(options=extra_grpc_config)
        self._servicer = EnhancedHostServicer(
            load_balancer=self._load_balancer,
            health_checker=self._health_checker,
        )
        agent_worker_pb2_grpc.add_AgentRpcServicer_to_server(self._servicer, self._server)
        self._server.add_insecure_port(address)

        # Health check manager
        self._health_manager = HealthCheckManager(
            checker=self._health_checker,
            interval_seconds=health_check_interval,
            on_status_change=self._on_worker_status_change,
        )

        self._serve_task: asyncio.Task[None] | None = None

    async def _on_worker_status_change(self, worker: WorkerInfo, is_healthy: bool) -> None:
        """Handle worker status changes."""
        if is_healthy:
            logger.info(f"Worker {worker.worker_id} is now healthy")
        else:
            logger.warning(f"Worker {worker.worker_id} is now unhealthy")

    async def _serve(self) -> None:
        """Start serving and health checking."""
        await self._server.start()
        logger.info(f"Enhanced server started at {self._address}.")

        # Start health checking
        await self._health_manager.start(list(self._servicer.workers.values()))

        await self._server.wait_for_termination()

    def start(self) -> None:
        """Start the server in a background task."""
        if self._serve_task is not None:
            raise RuntimeError("Host runtime is already started.")
        self._serve_task = asyncio.create_task(self._serve())

    async def stop(self, grace: int = 5) -> None:
        """Stop the server."""
        if self._serve_task is None:
            raise RuntimeError("Host runtime is not started.")

        # Stop health checking
        await self._health_manager.stop()

        # Stop gRPC server
        await self._server.stop(grace=grace)
        self._serve_task.cancel()
        try:
            await self._serve_task
        except asyncio.CancelledError:
            pass
        logger.info("Enhanced server stopped.")
        self._serve_task = None

    async def stop_when_signal(
        self,
        grace: int = 5,
        signals: Sequence[signal.Signals] = (signal.SIGTERM, signal.SIGINT)
    ) -> None:
        """Stop the server when a signal is received."""
        if self._serve_task is None:
            raise RuntimeError("Host runtime is not started.")

        loop = asyncio.get_running_loop()
        shutdown_event = asyncio.Event()

        def signal_handler() -> None:
            logger.info("Received exit signal, shutting down gracefully...")
            shutdown_event.set()

        for sig in signals:
            loop.add_signal_handler(sig, signal_handler)

        await shutdown_event.wait()
        await self.stop(grace=grace)

    def get_workers(self) -> list[WorkerInfo]:
        """Get list of all connected workers."""
        return list(self._servicer.workers.values())

    def get_healthy_workers(self) -> list[WorkerInfo]:
        """Get list of healthy workers."""
        return [w for w in self._servicer.workers.values() if w.is_healthy]

    def get_metrics(self) -> dict[str, Any]:
        """Get host metrics."""
        workers = list(self._servicer.workers.values())
        return {
            "address": self._address,
            "total_workers": len(workers),
            "healthy_workers": len([w for w in workers if w.is_healthy]),
            "registered_types": len(self._servicer.agent_type_to_workers),
            "workers": [
                {
                    "worker_id": w.worker_id,
                    "address": w.address,
                    "is_healthy": w.is_healthy,
                    "active_connections": w.active_connections,
                    "registered_types": list(w.registered_types),
                    "last_heartbeat": w.last_heartbeat.isoformat(),
                }
                for w in workers
            ],
        }


class EnhancedHostServicer(GrpcWorkerAgentRuntimeHostServicer):
    """Enhanced servicer with load balancing support."""

    def __init__(
        self,
        load_balancer: LoadBalancer,
        health_checker: HealthChecker,
    ) -> None:
        super().__init__()
        self._load_balancer = load_balancer
        self._health_checker = health_checker
        self._workers: dict[str, WorkerInfo] = {}
        self._agent_type_to_workers: dict[str, list[str]] = {}

    @property
    def workers(self) -> dict[str, WorkerInfo]:
        """Get all workers."""
        return self._workers

    @property
    def agent_type_to_workers(self) -> dict[str, list[str]]:
        """Get agent type to worker mapping."""
        return self._agent_type_to_workers

    async def OpenChannel(  # type: ignore
        self,
        request_iterator,
        context,
    ):
        """Enhanced OpenChannel with worker tracking."""
        from grpc import StatusCode

        # Get client metadata
        metadata = dict(context.invocation_metadata() or [])
        client_id = metadata.get("client-id")

        if not client_id:
            await context.abort(StatusCode.INVALID_ARGUMENT, "client-id metadata not found.")
            return

        # Create worker info
        peer = context.peer() or "unknown"
        worker_info = WorkerInfo(
            worker_id=client_id,
            address=peer,
            is_healthy=True,
            last_heartbeat=datetime.now(),
        )
        self._workers[client_id] = worker_info

        logger.info(f"Worker {client_id} connected from {peer}")

        try:
            # Delegate to parent implementation
            async for message in super().OpenChannel(request_iterator, context):
                # Update heartbeat on activity
                if client_id in self._workers:
                    self._workers[client_id].last_heartbeat = datetime.now()
                yield message
        finally:
            # Clean up worker on disconnect
            if client_id in self._workers:
                del self._workers[client_id]

            # Remove from agent type mappings
            for agent_type, worker_ids in list(self._agent_type_to_workers.items()):
                if client_id in worker_ids:
                    worker_ids.remove(client_id)
                    if not worker_ids:
                        del self._agent_type_to_workers[agent_type]

            logger.info(f"Worker {client_id} disconnected")

    async def RegisterAgent(self, request, context):  # type: ignore
        """Enhanced RegisterAgent with worker tracking."""
        client_id = await self._get_client_id(context)

        # Register with parent
        response = await super().RegisterAgent(request, context)

        # Track agent type to workers mapping
        agent_type = request.type
        if agent_type not in self._agent_type_to_workers:
            self._agent_type_to_workers[agent_type] = []

        if client_id not in self._agent_type_to_workers[agent_type]:
            self._agent_type_to_workers[agent_type].append(client_id)

        # Update worker info
        if client_id in self._workers:
            self._workers[client_id].registered_types.add(agent_type)

        logger.debug(f"Registered agent type {agent_type} for worker {client_id}")

        return response

    async def _get_client_id(self, context) -> str:
        """Get client ID from context metadata."""
        from grpc import StatusCode

        metadata = dict(context.invocation_metadata() or [])
        client_id = metadata.get("client-id")

        if not client_id:
            await context.abort(StatusCode.INVALID_ARGUMENT, "client-id metadata not found.")

        return client_id  # type: ignore

    def get_workers_for_type(self, agent_type: str) -> list[WorkerInfo]:
        """Get all workers that can handle the given agent type."""
        worker_ids = self._agent_type_to_workers.get(agent_type, [])
        return [self._workers[wid] for wid in worker_ids if wid in self._workers]

    def get_healthy_workers_for_type(self, agent_type: str) -> list[WorkerInfo]:
        """Get healthy workers that can handle the given agent type."""
        workers = self.get_workers_for_type(agent_type)
        return [w for w in workers if w.is_healthy]

    def select_worker_for_message(self, agent_type: str, message: Any) -> WorkerInfo:
        """Select a worker to handle a message using the load balancer.

        Args:
            agent_type: The type of agent to handle the message
            message: The message to be routed

        Returns:
            Selected worker

        Raises:
            NoHealthyWorkersError: If no healthy workers are available
        """
        healthy_workers = self.get_healthy_workers_for_type(agent_type)

        if not healthy_workers:
            raise NoHealthyWorkersError(agent_type)

        worker = self._load_balancer.select(healthy_workers, message)
        self._load_balancer.on_message_sent(worker)

        return worker

    def on_message_completed(self, worker: WorkerInfo) -> None:
        """Notify that a message has been processed by a worker."""
        self._load_balancer.on_message_completed(worker)
