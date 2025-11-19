"""Load balancer implementations for distributing work across workers."""

from __future__ import annotations

import hashlib
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

logger = logging.getLogger("autogen_core")


@dataclass
class WorkerInfo:
    """Information about a connected worker."""

    worker_id: str
    address: str
    is_healthy: bool = True
    active_connections: int = 0
    registered_types: set[str] = field(default_factory=set)
    last_heartbeat: datetime = field(default_factory=datetime.now)
    metadata: dict[str, Any] = field(default_factory=dict)

    def __hash__(self) -> int:
        return hash(self.worker_id)


class LoadBalancer(ABC):
    """Abstract base class for load balancing strategies.

    Load balancers select which worker should handle a given message
    based on various criteria like round-robin, least connections,
    or consistent hashing.
    """

    @abstractmethod
    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        """Select a worker to handle the message.

        Args:
            workers: List of available workers (must not be empty)
            message: The message being routed (can be used for affinity)

        Returns:
            The selected worker

        Raises:
            ValueError: If no workers are available
        """
        ...

    def on_message_sent(self, worker: WorkerInfo) -> None:
        """Called when a message is sent to a worker.

        Can be used to update connection counts or other metrics.

        Args:
            worker: The worker that received the message
        """
        pass

    def on_message_completed(self, worker: WorkerInfo) -> None:
        """Called when a message processing is completed.

        Args:
            worker: The worker that completed processing
        """
        pass


class RoundRobinBalancer(LoadBalancer):
    """Simple round-robin load balancer.

    Distributes messages evenly across all available workers
    in a circular fashion.

    Example:
        ```python
        balancer = RoundRobinBalancer()
        worker = balancer.select(workers, message)
        ```
    """

    def __init__(self) -> None:
        self._counter = 0

    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        if not workers:
            raise ValueError("No workers available for selection")

        selected = workers[self._counter % len(workers)]
        self._counter += 1
        logger.debug(f"Round-robin selected worker {selected.worker_id}")
        return selected


class LeastConnectionsBalancer(LoadBalancer):
    """Least connections load balancer.

    Selects the worker with the fewest active connections,
    helping to balance load when messages have variable processing times.

    Example:
        ```python
        balancer = LeastConnectionsBalancer()
        worker = balancer.select(workers, message)
        balancer.on_message_sent(worker)
        # ... after processing
        balancer.on_message_completed(worker)
        ```
    """

    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        if not workers:
            raise ValueError("No workers available for selection")

        selected = min(workers, key=lambda w: w.active_connections)
        logger.debug(
            f"Least-connections selected worker {selected.worker_id} "
            f"with {selected.active_connections} connections"
        )
        return selected

    def on_message_sent(self, worker: WorkerInfo) -> None:
        worker.active_connections += 1

    def on_message_completed(self, worker: WorkerInfo) -> None:
        worker.active_connections = max(0, worker.active_connections - 1)


class ConsistentHashBalancer(LoadBalancer):
    """Consistent hash load balancer.

    Routes messages for the same recipient to the same worker,
    which is useful for maintaining agent affinity and local caching.

    Uses consistent hashing to minimize redistribution when
    workers are added or removed.

    Example:
        ```python
        balancer = ConsistentHashBalancer()
        # Messages for the same agent always go to same worker
        worker = balancer.select(workers, message)
        ```
    """

    def __init__(self, virtual_nodes: int = 100) -> None:
        """Initialize consistent hash balancer.

        Args:
            virtual_nodes: Number of virtual nodes per worker for better distribution
        """
        self._virtual_nodes = virtual_nodes

    def _hash(self, key: str) -> int:
        """Generate a hash for the given key."""
        return int(hashlib.md5(key.encode()).hexdigest(), 16)

    def _get_hash_key(self, message: Any) -> str:
        """Extract a hash key from the message.

        Tries to use recipient information for agent affinity.
        """
        # Try to extract recipient from common message patterns
        if hasattr(message, "recipient"):
            recipient = message.recipient
            if hasattr(recipient, "key"):
                return str(recipient.key)
            elif hasattr(recipient, "type"):
                return str(recipient.type)
            return str(recipient)

        # Fall back to message hash
        return str(hash(message))

    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        if not workers:
            raise ValueError("No workers available for selection")

        # For single worker, no need to hash
        if len(workers) == 1:
            return workers[0]

        # Build hash ring
        ring: list[tuple[int, WorkerInfo]] = []
        for worker in workers:
            for i in range(self._virtual_nodes):
                key = f"{worker.worker_id}:{i}"
                ring.append((self._hash(key), worker))

        ring.sort(key=lambda x: x[0])

        # Find worker for this message
        message_hash = self._hash(self._get_hash_key(message))

        # Binary search for the first node >= message_hash
        left, right = 0, len(ring)
        while left < right:
            mid = (left + right) // 2
            if ring[mid][0] < message_hash:
                left = mid + 1
            else:
                right = mid

        # Wrap around if needed
        if left == len(ring):
            left = 0

        selected = ring[left][1]
        logger.debug(f"Consistent-hash selected worker {selected.worker_id}")
        return selected


class WeightedRoundRobinBalancer(LoadBalancer):
    """Weighted round-robin load balancer.

    Distributes messages based on worker weights, allowing
    more powerful workers to receive more traffic.

    Example:
        ```python
        balancer = WeightedRoundRobinBalancer()
        # Worker with weight 3 gets 3x more traffic than weight 1
        worker = balancer.select(workers, message)
        ```
    """

    def __init__(self, default_weight: int = 1) -> None:
        """Initialize weighted round-robin balancer.

        Args:
            default_weight: Default weight for workers without metadata
        """
        self._default_weight = default_weight
        self._current_weights: dict[str, int] = {}

    def _get_weight(self, worker: WorkerInfo) -> int:
        """Get the weight for a worker."""
        return worker.metadata.get("weight", self._default_weight)

    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        if not workers:
            raise ValueError("No workers available for selection")

        # Initialize weights for new workers
        for worker in workers:
            if worker.worker_id not in self._current_weights:
                self._current_weights[worker.worker_id] = 0

        # Find max weight
        max_weight = max(self._get_weight(w) for w in workers)
        gcd_weight = self._gcd_list([self._get_weight(w) for w in workers])

        # Weighted round-robin selection
        selected = None
        while selected is None:
            for worker in workers:
                self._current_weights[worker.worker_id] += self._get_weight(worker)
                if self._current_weights[worker.worker_id] >= max_weight:
                    self._current_weights[worker.worker_id] -= max_weight
                    selected = worker
                    break

        logger.debug(
            f"Weighted round-robin selected worker {selected.worker_id} "
            f"(weight={self._get_weight(selected)})"
        )
        return selected

    @staticmethod
    def _gcd(a: int, b: int) -> int:
        """Calculate GCD of two numbers."""
        while b:
            a, b = b, a % b
        return a

    def _gcd_list(self, numbers: list[int]) -> int:
        """Calculate GCD of a list of numbers."""
        from functools import reduce
        return reduce(self._gcd, numbers)


class RandomBalancer(LoadBalancer):
    """Random load balancer.

    Selects a random worker for each message. Simple but
    may not distribute load evenly for small numbers of messages.

    Example:
        ```python
        balancer = RandomBalancer()
        worker = balancer.select(workers, message)
        ```
    """

    def select(self, workers: list[WorkerInfo], message: Any) -> WorkerInfo:
        if not workers:
            raise ValueError("No workers available for selection")

        import random
        selected = random.choice(workers)
        logger.debug(f"Random selected worker {selected.worker_id}")
        return selected
