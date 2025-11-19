"""Health checking implementations for monitoring worker status."""

from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from ._load_balancer import WorkerInfo

logger = logging.getLogger("autogen_core")


class HealthChecker(ABC):
    """Abstract base class for health checking strategies.

    Health checkers monitor worker health and update their status
    for use by load balancers.
    """

    @abstractmethod
    async def check(self, worker: WorkerInfo) -> bool:
        """Check if a worker is healthy.

        Args:
            worker: The worker to check

        Returns:
            True if the worker is healthy, False otherwise
        """
        ...

    async def check_all(self, workers: list[WorkerInfo]) -> dict[str, bool]:
        """Check health of all workers concurrently.

        Args:
            workers: List of workers to check

        Returns:
            Dictionary mapping worker IDs to health status
        """
        results = await asyncio.gather(
            *[self.check(worker) for worker in workers],
            return_exceptions=True
        )

        health_map = {}
        for worker, result in zip(workers, results):
            if isinstance(result, Exception):
                logger.warning(f"Health check failed for {worker.worker_id}: {result}")
                health_map[worker.worker_id] = False
            else:
                health_map[worker.worker_id] = result

        return health_map


class GrpcHealthChecker(HealthChecker):
    """gRPC health checker using the standard health checking protocol.

    Implements the gRPC health checking protocol as defined in:
    https://grpc.io/docs/guides/health-checking/

    Example:
        ```python
        checker = GrpcHealthChecker(timeout=5.0)
        is_healthy = await checker.check(worker)
        ```
    """

    def __init__(
        self,
        timeout: float = 5.0,
        service_name: str = "",
    ) -> None:
        """Initialize gRPC health checker.

        Args:
            timeout: Timeout for health check requests in seconds
            service_name: Service name to check (empty string for overall health)
        """
        self._timeout = timeout
        self._service_name = service_name

    async def check(self, worker: WorkerInfo) -> bool:
        try:
            import grpc.aio
            from grpc_health.v1 import health_pb2, health_pb2_grpc
        except ImportError as e:
            raise ImportError(
                "gRPC health checking requires grpcio-health-checking. "
                "Install with: pip install grpcio-health-checking"
            ) from e

        try:
            # Create channel to worker
            channel = grpc.aio.insecure_channel(worker.address)
            stub = health_pb2_grpc.HealthStub(channel)

            # Make health check request
            request = health_pb2.HealthCheckRequest(service=self._service_name)
            response = await asyncio.wait_for(
                stub.Check(request),
                timeout=self._timeout
            )

            await channel.close()

            is_healthy = response.status == health_pb2.HealthCheckResponse.SERVING
            if is_healthy:
                logger.debug(f"Worker {worker.worker_id} is healthy")
            else:
                logger.warning(f"Worker {worker.worker_id} is not serving")

            return is_healthy

        except asyncio.TimeoutError:
            logger.warning(f"Health check timed out for worker {worker.worker_id}")
            return False
        except Exception as e:
            logger.warning(f"Health check failed for worker {worker.worker_id}: {e}")
            return False


class HeartbeatHealthChecker(HealthChecker):
    """Heartbeat-based health checker.

    Considers a worker healthy if it has sent a heartbeat within
    a specified timeout period.

    Example:
        ```python
        checker = HeartbeatHealthChecker(timeout_seconds=30)
        is_healthy = await checker.check(worker)
        ```
    """

    def __init__(self, timeout_seconds: float = 30.0) -> None:
        """Initialize heartbeat health checker.

        Args:
            timeout_seconds: Maximum time since last heartbeat to consider healthy
        """
        self._timeout = timedelta(seconds=timeout_seconds)

    async def check(self, worker: WorkerInfo) -> bool:
        time_since_heartbeat = datetime.now() - worker.last_heartbeat
        is_healthy = time_since_heartbeat < self._timeout

        if not is_healthy:
            logger.warning(
                f"Worker {worker.worker_id} missed heartbeat "
                f"(last: {time_since_heartbeat.total_seconds():.1f}s ago)"
            )
        else:
            logger.debug(f"Worker {worker.worker_id} heartbeat OK")

        return is_healthy


class CompositeHealthChecker(HealthChecker):
    """Composite health checker that combines multiple strategies.

    A worker is considered healthy only if all checkers report it as healthy.

    Example:
        ```python
        checker = CompositeHealthChecker([
            HeartbeatHealthChecker(timeout_seconds=30),
            GrpcHealthChecker(timeout=5.0),
        ])
        is_healthy = await checker.check(worker)
        ```
    """

    def __init__(
        self,
        checkers: list[HealthChecker],
        *,
        require_all: bool = True,
    ) -> None:
        """Initialize composite health checker.

        Args:
            checkers: List of health checkers to use
            require_all: If True, all checkers must pass. If False, any checker passing is sufficient.
        """
        self._checkers = checkers
        self._require_all = require_all

    async def check(self, worker: WorkerInfo) -> bool:
        results = await asyncio.gather(
            *[checker.check(worker) for checker in self._checkers],
            return_exceptions=True
        )

        # Convert exceptions to False
        bool_results = [
            r if isinstance(r, bool) else False
            for r in results
        ]

        if self._require_all:
            return all(bool_results)
        else:
            return any(bool_results)


class NoopHealthChecker(HealthChecker):
    """No-op health checker that always returns True.

    Useful for testing or when health checking is not needed.

    Example:
        ```python
        checker = NoopHealthChecker()
        is_healthy = await checker.check(worker)  # Always True
        ```
    """

    async def check(self, worker: WorkerInfo) -> bool:
        return True


class HealthCheckManager:
    """Manager for running periodic health checks on workers.

    Runs health checks in the background and updates worker status.

    Example:
        ```python
        manager = HealthCheckManager(
            checker=GrpcHealthChecker(),
            interval_seconds=10.0,
        )
        await manager.start(workers)
        # ... later
        await manager.stop()
        ```
    """

    def __init__(
        self,
        checker: HealthChecker,
        interval_seconds: float = 10.0,
        *,
        on_status_change: Any | None = None,
    ) -> None:
        """Initialize health check manager.

        Args:
            checker: Health checker to use
            interval_seconds: Interval between health check rounds
            on_status_change: Callback when worker status changes (worker, is_healthy)
        """
        self._checker = checker
        self._interval = interval_seconds
        self._on_status_change = on_status_change
        self._workers: list[WorkerInfo] = []
        self._task: asyncio.Task[None] | None = None
        self._running = False

    async def start(self, workers: list[WorkerInfo]) -> None:
        """Start periodic health checking.

        Args:
            workers: List of workers to monitor
        """
        self._workers = workers
        self._running = True
        self._task = asyncio.create_task(self._health_check_loop())
        logger.info(f"Started health check manager for {len(workers)} workers")

    async def stop(self) -> None:
        """Stop health checking."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Stopped health check manager")

    def add_worker(self, worker: WorkerInfo) -> None:
        """Add a worker to be monitored.

        Args:
            worker: Worker to add
        """
        if worker not in self._workers:
            self._workers.append(worker)
            logger.debug(f"Added worker {worker.worker_id} to health monitoring")

    def remove_worker(self, worker_id: str) -> None:
        """Remove a worker from monitoring.

        Args:
            worker_id: ID of worker to remove
        """
        self._workers = [w for w in self._workers if w.worker_id != worker_id]
        logger.debug(f"Removed worker {worker_id} from health monitoring")

    async def _health_check_loop(self) -> None:
        """Background task for periodic health checks."""
        while self._running:
            try:
                await self._run_health_checks()
            except Exception as e:
                logger.error(f"Error in health check loop: {e}")

            await asyncio.sleep(self._interval)

    async def _run_health_checks(self) -> None:
        """Run a single round of health checks."""
        if not self._workers:
            return

        health_results = await self._checker.check_all(self._workers)

        for worker in self._workers:
            new_status = health_results.get(worker.worker_id, False)
            old_status = worker.is_healthy

            if new_status != old_status:
                worker.is_healthy = new_status
                logger.info(
                    f"Worker {worker.worker_id} status changed: "
                    f"{'healthy' if new_status else 'unhealthy'}"
                )

                if self._on_status_change:
                    try:
                        await self._on_status_change(worker, new_status)
                    except Exception as e:
                        logger.error(f"Error in status change callback: {e}")
            else:
                worker.is_healthy = new_status
