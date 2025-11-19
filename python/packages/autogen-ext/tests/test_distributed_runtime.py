"""Tests for enhanced distributed runtime components."""

import asyncio
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from autogen_ext.runtimes.grpc._health_checker import (
    CompositeHealthChecker,
    HealthCheckManager,
    HeartbeatHealthChecker,
    NoopHealthChecker,
)
from autogen_ext.runtimes.grpc._load_balancer import (
    ConsistentHashBalancer,
    LeastConnectionsBalancer,
    RandomBalancer,
    RoundRobinBalancer,
    WeightedRoundRobinBalancer,
    WorkerInfo,
)
from autogen_ext.runtimes.grpc._state_backend import (
    FileStateBackend,
    InMemoryStateBackend,
)


class TestWorkerInfo:
    """Tests for WorkerInfo dataclass."""

    def test_worker_info_creation(self):
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
        )
        assert worker.worker_id == "worker-1"
        assert worker.address == "localhost:50051"
        assert worker.is_healthy is True
        assert worker.active_connections == 0
        assert len(worker.registered_types) == 0

    def test_worker_info_with_metadata(self):
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            metadata={"weight": 3},
        )
        assert worker.metadata["weight"] == 3

    def test_worker_info_hash(self):
        worker1 = WorkerInfo(worker_id="worker-1", address="localhost:50051")
        worker2 = WorkerInfo(worker_id="worker-1", address="localhost:50052")
        # Same worker_id should have same hash
        assert hash(worker1) == hash(worker2)


class TestRoundRobinBalancer:
    """Tests for RoundRobinBalancer."""

    def test_select_single_worker(self):
        balancer = RoundRobinBalancer()
        worker = WorkerInfo(worker_id="worker-1", address="localhost:50051")

        selected = balancer.select([worker], None)
        assert selected == worker

    def test_select_multiple_workers(self):
        balancer = RoundRobinBalancer()
        workers = [
            WorkerInfo(worker_id=f"worker-{i}", address=f"localhost:{50051 + i}")
            for i in range(3)
        ]

        # Should cycle through workers
        selected_ids = [balancer.select(workers, None).worker_id for _ in range(6)]
        expected = ["worker-0", "worker-1", "worker-2", "worker-0", "worker-1", "worker-2"]
        assert selected_ids == expected

    def test_select_empty_workers_raises(self):
        balancer = RoundRobinBalancer()
        with pytest.raises(ValueError, match="No workers available"):
            balancer.select([], None)


class TestLeastConnectionsBalancer:
    """Tests for LeastConnectionsBalancer."""

    def test_select_least_connections(self):
        balancer = LeastConnectionsBalancer()
        workers = [
            WorkerInfo(worker_id="worker-1", address="localhost:50051", active_connections=5),
            WorkerInfo(worker_id="worker-2", address="localhost:50052", active_connections=2),
            WorkerInfo(worker_id="worker-3", address="localhost:50053", active_connections=8),
        ]

        selected = balancer.select(workers, None)
        assert selected.worker_id == "worker-2"

    def test_on_message_sent_increments(self):
        balancer = LeastConnectionsBalancer()
        worker = WorkerInfo(worker_id="worker-1", address="localhost:50051")

        assert worker.active_connections == 0
        balancer.on_message_sent(worker)
        assert worker.active_connections == 1

    def test_on_message_completed_decrements(self):
        balancer = LeastConnectionsBalancer()
        worker = WorkerInfo(worker_id="worker-1", address="localhost:50051", active_connections=3)

        balancer.on_message_completed(worker)
        assert worker.active_connections == 2

    def test_on_message_completed_no_negative(self):
        balancer = LeastConnectionsBalancer()
        worker = WorkerInfo(worker_id="worker-1", address="localhost:50051", active_connections=0)

        balancer.on_message_completed(worker)
        assert worker.active_connections == 0


class TestConsistentHashBalancer:
    """Tests for ConsistentHashBalancer."""

    def test_select_consistent(self):
        balancer = ConsistentHashBalancer()
        workers = [
            WorkerInfo(worker_id=f"worker-{i}", address=f"localhost:{50051 + i}")
            for i in range(5)
        ]

        # Same message should always go to same worker
        message = MagicMock()
        message.recipient = MagicMock()
        message.recipient.key = "agent-1"

        first_selection = balancer.select(workers, message).worker_id
        for _ in range(10):
            assert balancer.select(workers, message).worker_id == first_selection

    def test_different_messages_may_differ(self):
        balancer = ConsistentHashBalancer()
        workers = [
            WorkerInfo(worker_id=f"worker-{i}", address=f"localhost:{50051 + i}")
            for i in range(5)
        ]

        # Different messages may go to different workers
        selections = set()
        for i in range(100):
            message = MagicMock()
            message.recipient = MagicMock()
            message.recipient.key = f"agent-{i}"
            selections.add(balancer.select(workers, message).worker_id)

        # With 100 different keys and 5 workers, we should see multiple workers selected
        assert len(selections) > 1


class TestWeightedRoundRobinBalancer:
    """Tests for WeightedRoundRobinBalancer."""

    def test_weighted_distribution(self):
        balancer = WeightedRoundRobinBalancer()
        workers = [
            WorkerInfo(worker_id="worker-1", address="localhost:50051", metadata={"weight": 3}),
            WorkerInfo(worker_id="worker-2", address="localhost:50052", metadata={"weight": 1}),
        ]

        # Run many selections and count distribution
        counts = {"worker-1": 0, "worker-2": 0}
        for _ in range(100):
            selected = balancer.select(workers, None)
            counts[selected.worker_id] += 1

        # Worker-1 should get roughly 3x the traffic of worker-2
        ratio = counts["worker-1"] / counts["worker-2"]
        assert 2.0 < ratio < 4.0  # Allow some variance


class TestRandomBalancer:
    """Tests for RandomBalancer."""

    def test_select_returns_valid_worker(self):
        balancer = RandomBalancer()
        workers = [
            WorkerInfo(worker_id=f"worker-{i}", address=f"localhost:{50051 + i}")
            for i in range(3)
        ]

        for _ in range(10):
            selected = balancer.select(workers, None)
            assert selected in workers


class TestInMemoryStateBackend:
    """Tests for InMemoryStateBackend."""

    @pytest.mark.asyncio
    async def test_save_and_load(self):
        backend = InMemoryStateBackend()
        state = {"agent-1": {"counter": 5}}

        await backend.save("worker-1", state)
        loaded = await backend.load("worker-1")

        assert loaded == state

    @pytest.mark.asyncio
    async def test_load_nonexistent(self):
        backend = InMemoryStateBackend()
        loaded = await backend.load("nonexistent")
        assert loaded == {}

    @pytest.mark.asyncio
    async def test_delete(self):
        backend = InMemoryStateBackend()
        state = {"agent-1": {"counter": 5}}

        await backend.save("worker-1", state)
        await backend.delete("worker-1")
        loaded = await backend.load("worker-1")

        assert loaded == {}

    @pytest.mark.asyncio
    async def test_isolation(self):
        backend = InMemoryStateBackend()

        # Modifying returned state shouldn't affect stored state
        await backend.save("worker-1", {"counter": 1})
        loaded = await backend.load("worker-1")
        loaded["counter"] = 100

        reloaded = await backend.load("worker-1")
        assert reloaded["counter"] == 1


class TestFileStateBackend:
    """Tests for FileStateBackend."""

    @pytest.mark.asyncio
    async def test_save_and_load(self, tmp_path):
        backend = FileStateBackend(str(tmp_path))
        state = {"agent-1": {"counter": 5}}

        await backend.save("worker-1", state)
        loaded = await backend.load("worker-1")

        assert loaded == state

    @pytest.mark.asyncio
    async def test_load_nonexistent(self, tmp_path):
        backend = FileStateBackend(str(tmp_path))
        loaded = await backend.load("nonexistent")
        assert loaded == {}

    @pytest.mark.asyncio
    async def test_delete(self, tmp_path):
        backend = FileStateBackend(str(tmp_path))
        state = {"agent-1": {"counter": 5}}

        await backend.save("worker-1", state)
        await backend.delete("worker-1")
        loaded = await backend.load("worker-1")

        assert loaded == {}

    @pytest.mark.asyncio
    async def test_sanitizes_worker_id(self, tmp_path):
        backend = FileStateBackend(str(tmp_path))
        # Worker ID with path separators should be sanitized
        await backend.save("worker/with/slashes", {"test": 1})
        loaded = await backend.load("worker/with/slashes")
        assert loaded == {"test": 1}


class TestHeartbeatHealthChecker:
    """Tests for HeartbeatHealthChecker."""

    @pytest.mark.asyncio
    async def test_healthy_worker(self):
        checker = HeartbeatHealthChecker(timeout_seconds=30)
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            last_heartbeat=datetime.now(),
        )

        result = await checker.check(worker)
        assert result is True

    @pytest.mark.asyncio
    async def test_unhealthy_worker(self):
        checker = HeartbeatHealthChecker(timeout_seconds=30)
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            last_heartbeat=datetime.now() - timedelta(seconds=60),
        )

        result = await checker.check(worker)
        assert result is False


class TestNoopHealthChecker:
    """Tests for NoopHealthChecker."""

    @pytest.mark.asyncio
    async def test_always_healthy(self):
        checker = NoopHealthChecker()
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            is_healthy=False,
        )

        result = await checker.check(worker)
        assert result is True


class TestCompositeHealthChecker:
    """Tests for CompositeHealthChecker."""

    @pytest.mark.asyncio
    async def test_require_all_pass(self):
        checker1 = NoopHealthChecker()
        checker2 = NoopHealthChecker()
        composite = CompositeHealthChecker([checker1, checker2], require_all=True)

        worker = WorkerInfo(worker_id="worker-1", address="localhost:50051")
        result = await composite.check(worker)
        assert result is True

    @pytest.mark.asyncio
    async def test_require_all_one_fails(self):
        checker1 = NoopHealthChecker()
        checker2 = HeartbeatHealthChecker(timeout_seconds=1)
        composite = CompositeHealthChecker([checker1, checker2], require_all=True)

        # Worker with old heartbeat
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            last_heartbeat=datetime.now() - timedelta(seconds=60),
        )
        result = await composite.check(worker)
        assert result is False

    @pytest.mark.asyncio
    async def test_require_any(self):
        checker1 = HeartbeatHealthChecker(timeout_seconds=1)  # Will fail
        checker2 = NoopHealthChecker()  # Will pass
        composite = CompositeHealthChecker([checker1, checker2], require_all=False)

        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            last_heartbeat=datetime.now() - timedelta(seconds=60),
        )
        result = await composite.check(worker)
        assert result is True


class TestHealthCheckManager:
    """Tests for HealthCheckManager."""

    @pytest.mark.asyncio
    async def test_start_and_stop(self):
        checker = NoopHealthChecker()
        manager = HealthCheckManager(checker, interval_seconds=0.1)

        workers = [
            WorkerInfo(worker_id="worker-1", address="localhost:50051"),
        ]

        await manager.start(workers)
        assert manager._running is True

        # Let it run a bit
        await asyncio.sleep(0.2)

        await manager.stop()
        assert manager._running is False

    @pytest.mark.asyncio
    async def test_add_remove_worker(self):
        checker = NoopHealthChecker()
        manager = HealthCheckManager(checker, interval_seconds=1.0)

        workers = [
            WorkerInfo(worker_id="worker-1", address="localhost:50051"),
        ]

        await manager.start(workers)

        # Add worker
        new_worker = WorkerInfo(worker_id="worker-2", address="localhost:50052")
        manager.add_worker(new_worker)
        assert len(manager._workers) == 2

        # Remove worker
        manager.remove_worker("worker-1")
        assert len(manager._workers) == 1
        assert manager._workers[0].worker_id == "worker-2"

        await manager.stop()

    @pytest.mark.asyncio
    async def test_status_change_callback(self):
        callback_calls = []

        async def on_change(worker, is_healthy):
            callback_calls.append((worker.worker_id, is_healthy))

        checker = HeartbeatHealthChecker(timeout_seconds=1)
        manager = HealthCheckManager(
            checker,
            interval_seconds=0.1,
            on_status_change=on_change,
        )

        # Create worker that will fail health check
        worker = WorkerInfo(
            worker_id="worker-1",
            address="localhost:50051",
            is_healthy=True,
            last_heartbeat=datetime.now() - timedelta(seconds=60),
        )

        await manager.start([worker])
        await asyncio.sleep(0.2)
        await manager.stop()

        # Should have detected status change
        assert len(callback_calls) > 0
        assert callback_calls[0] == ("worker-1", False)


class TestEnhancedWorkerRuntime:
    """Tests for EnhancedWorkerRuntime."""

    def test_initialization(self):
        from autogen_ext.runtimes.grpc._enhanced_worker_runtime import EnhancedWorkerRuntime

        runtime = EnhancedWorkerRuntime(
            host_address="localhost:50051",
            worker_id="test-worker",
            heartbeat_interval=5.0,
            reconnect_attempts=3,
        )

        assert runtime.worker_id == "test-worker"
        assert runtime._heartbeat_interval == 5.0
        assert runtime._reconnect_attempts == 3

    def test_auto_generated_worker_id(self):
        from autogen_ext.runtimes.grpc._enhanced_worker_runtime import EnhancedWorkerRuntime

        runtime = EnhancedWorkerRuntime(host_address="localhost:50051")

        # Should have auto-generated UUID
        assert runtime.worker_id is not None
        assert len(runtime.worker_id) > 0

    def test_get_metrics(self):
        from autogen_ext.runtimes.grpc._enhanced_worker_runtime import EnhancedWorkerRuntime

        runtime = EnhancedWorkerRuntime(
            host_address="localhost:50051",
            worker_id="test-worker",
        )

        metrics = runtime.get_metrics()

        assert metrics["worker_id"] == "test-worker"
        assert metrics["is_connected"] is False
        assert "reconnect_count" in metrics


class TestEnhancedRuntimeHost:
    """Tests for EnhancedRuntimeHost."""

    def test_initialization(self):
        from autogen_ext.runtimes.grpc._enhanced_runtime_host import EnhancedRuntimeHost

        host = EnhancedRuntimeHost(
            address="0.0.0.0:50051",
            load_balancer=RoundRobinBalancer(),
        )

        assert host._address == "0.0.0.0:50051"
        assert isinstance(host._load_balancer, RoundRobinBalancer)

    def test_get_metrics_empty(self):
        from autogen_ext.runtimes.grpc._enhanced_runtime_host import EnhancedRuntimeHost

        host = EnhancedRuntimeHost(address="0.0.0.0:50051")
        metrics = host.get_metrics()

        assert metrics["address"] == "0.0.0.0:50051"
        assert metrics["total_workers"] == 0
        assert metrics["healthy_workers"] == 0


class TestNoHealthyWorkersError:
    """Tests for NoHealthyWorkersError."""

    def test_error_message(self):
        from autogen_ext.runtimes.grpc._enhanced_runtime_host import NoHealthyWorkersError

        error = NoHealthyWorkersError("test_agent")
        assert error.agent_type == "test_agent"
        assert "test_agent" in str(error)
