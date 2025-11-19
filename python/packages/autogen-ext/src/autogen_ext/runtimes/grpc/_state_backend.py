"""State backend interfaces and implementations for distributed runtime state persistence."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from typing import Any

logger = logging.getLogger("autogen_core")


class StateBackend(ABC):
    """Abstract backend for persisting agent and worker state.

    State backends enable fault tolerance by allowing workers to recover
    their state after crashes or restarts.
    """

    @abstractmethod
    async def save(self, worker_id: str, state: dict[str, Any]) -> None:
        """Save state for a worker.

        Args:
            worker_id: Unique identifier for the worker
            state: Dictionary containing agent states keyed by agent ID
        """
        ...

    @abstractmethod
    async def load(self, worker_id: str) -> dict[str, Any]:
        """Load state for a worker.

        Args:
            worker_id: Unique identifier for the worker

        Returns:
            Dictionary containing agent states, empty dict if no state found
        """
        ...

    @abstractmethod
    async def delete(self, worker_id: str) -> None:
        """Delete state for a worker.

        Args:
            worker_id: Unique identifier for the worker
        """
        ...


class InMemoryStateBackend(StateBackend):
    """In-memory state backend for testing and development.

    Warning: State is lost when the process exits. Use only for
    testing or development purposes.
    """

    def __init__(self) -> None:
        self._storage: dict[str, dict[str, Any]] = {}

    async def save(self, worker_id: str, state: dict[str, Any]) -> None:
        self._storage[worker_id] = state.copy()
        logger.debug(f"Saved state for worker {worker_id}")

    async def load(self, worker_id: str) -> dict[str, Any]:
        state = self._storage.get(worker_id, {})
        logger.debug(f"Loaded state for worker {worker_id}: {len(state)} agents")
        return state.copy()

    async def delete(self, worker_id: str) -> None:
        if worker_id in self._storage:
            del self._storage[worker_id]
            logger.debug(f"Deleted state for worker {worker_id}")


class RedisStateBackend(StateBackend):
    """Redis-based state backend for production use.

    Provides persistent state storage with optional TTL for automatic
    cleanup of stale state.

    Requires the redis extra: `pip install autogen-ext[grpc,redis]`

    Example:
        ```python
        backend = RedisStateBackend("redis://localhost:6379")
        await backend.save("worker-1", {"agent-1": {"counter": 5}})
        state = await backend.load("worker-1")
        ```
    """

    def __init__(
        self,
        redis_url: str,
        *,
        key_prefix: str = "autogen:state",
        ttl_seconds: int = 3600,
    ) -> None:
        """Initialize Redis state backend.

        Args:
            redis_url: Redis connection URL (e.g., "redis://localhost:6379")
            key_prefix: Prefix for Redis keys
            ttl_seconds: Time-to-live for state entries (default: 1 hour)
        """
        self._redis_url = redis_url
        self._key_prefix = key_prefix
        self._ttl_seconds = ttl_seconds
        self._redis: Any = None

    async def _get_redis(self) -> Any:
        """Lazy initialization of Redis connection."""
        if self._redis is None:
            try:
                import redis.asyncio as aioredis
            except ImportError as e:
                raise ImportError(
                    "Redis support requires the redis package. "
                    "Install with: pip install redis"
                ) from e

            self._redis = aioredis.from_url(self._redis_url)
        return self._redis

    def _get_key(self, worker_id: str) -> str:
        """Get the Redis key for a worker."""
        return f"{self._key_prefix}:{worker_id}"

    async def save(self, worker_id: str, state: dict[str, Any]) -> None:
        redis = await self._get_redis()
        key = self._get_key(worker_id)
        await redis.set(
            key,
            json.dumps(state),
            ex=self._ttl_seconds
        )
        logger.debug(f"Saved state for worker {worker_id} to Redis")

    async def load(self, worker_id: str) -> dict[str, Any]:
        redis = await self._get_redis()
        key = self._get_key(worker_id)
        data = await redis.get(key)

        if data is None:
            logger.debug(f"No state found for worker {worker_id}")
            return {}

        state = json.loads(data)
        logger.debug(f"Loaded state for worker {worker_id}: {len(state)} agents")
        return state

    async def delete(self, worker_id: str) -> None:
        redis = await self._get_redis()
        key = self._get_key(worker_id)
        await redis.delete(key)
        logger.debug(f"Deleted state for worker {worker_id} from Redis")

    async def close(self) -> None:
        """Close the Redis connection."""
        if self._redis is not None:
            await self._redis.close()
            self._redis = None


class FileStateBackend(StateBackend):
    """File-based state backend for simple deployments.

    Stores state as JSON files in a specified directory.
    Suitable for single-machine deployments or development.

    Example:
        ```python
        backend = FileStateBackend("/var/lib/autogen/state")
        await backend.save("worker-1", {"agent-1": {"counter": 5}})
        ```
    """

    def __init__(self, directory: str) -> None:
        """Initialize file state backend.

        Args:
            directory: Directory to store state files
        """
        import os
        self._directory = directory
        os.makedirs(directory, exist_ok=True)

    def _get_path(self, worker_id: str) -> str:
        """Get the file path for a worker's state."""
        import os
        # Sanitize worker_id to prevent directory traversal
        safe_id = worker_id.replace("/", "_").replace("\\", "_")
        return os.path.join(self._directory, f"{safe_id}.json")

    async def save(self, worker_id: str, state: dict[str, Any]) -> None:
        import aiofiles
        path = self._get_path(worker_id)
        async with aiofiles.open(path, "w") as f:
            await f.write(json.dumps(state, indent=2))
        logger.debug(f"Saved state for worker {worker_id} to {path}")

    async def load(self, worker_id: str) -> dict[str, Any]:
        import os
        import aiofiles

        path = self._get_path(worker_id)
        if not os.path.exists(path):
            logger.debug(f"No state file found for worker {worker_id}")
            return {}

        async with aiofiles.open(path, "r") as f:
            content = await f.read()

        state = json.loads(content)
        logger.debug(f"Loaded state for worker {worker_id}: {len(state)} agents")
        return state

    async def delete(self, worker_id: str) -> None:
        import os
        path = self._get_path(worker_id)
        if os.path.exists(path):
            os.remove(path)
            logger.debug(f"Deleted state file for worker {worker_id}")
