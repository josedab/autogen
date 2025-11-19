# AutoGen Distributed Runtime Kubernetes Deployment

This directory contains Kubernetes manifests for deploying the AutoGen enhanced distributed runtime.

## Components

- **autogen-host**: Central message routing and load balancing
- **autogen-worker**: Agent execution workers with auto-scaling
- **redis**: State persistence backend

## Quick Start

1. Deploy Redis for state persistence:
   ```bash
   kubectl apply -f redis-deployment.yaml
   ```

2. Deploy the AutoGen host:
   ```bash
   kubectl apply -f host-deployment.yaml
   ```

3. Deploy AutoGen workers:
   ```bash
   kubectl apply -f worker-deployment.yaml
   ```

## Configuration

### Environment Variables

**Worker Configuration:**
- `HOST_ADDRESS`: Address of the AutoGen host (default: `autogen-host:50050`)
- `REDIS_URL`: Redis connection URL (default: `redis://redis:6379`)
- `WORKER_ID`: Unique worker identifier (auto-set from pod name)
- `HEARTBEAT_INTERVAL`: Heartbeat interval in seconds (default: `5`)
- `RECONNECT_ATTEMPTS`: Number of reconnection attempts (default: `3`)
- `MAX_CONCURRENT`: Maximum concurrent messages (default: `100`)

**Host Configuration:**
- `HOST_ADDRESS`: Address to bind (default: `0.0.0.0:50050`)
- `HEALTH_CHECK_INTERVAL`: Health check interval in seconds (default: `10`)
- `LOAD_BALANCER`: Load balancer type (`round_robin`, `least_connections`, `consistent_hash`)

### Auto-Scaling

The worker HPA is configured to:
- Maintain 2-10 replicas
- Scale up when CPU > 70% or Memory > 80%
- Scale down with 5-minute stabilization window

Adjust these values in `worker-deployment.yaml` based on your workload.

## Production Considerations

### Redis
- Use a managed Redis service (AWS ElastiCache, Azure Cache, etc.)
- Or deploy Redis in cluster mode with persistence
- Configure appropriate memory limits

### Networking
- Enable gRPC load balancing at the ingress level
- Consider using Linkerd or Istio for advanced traffic management

### Security
- Enable TLS for gRPC connections
- Use Kubernetes NetworkPolicies
- Configure RBAC appropriately

### Monitoring
- Export metrics to Prometheus
- Set up dashboards for worker health
- Configure alerts for unhealthy workers

## Custom Images

Build and push your own images with your agent implementations:

```dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
CMD ["python", "worker.py"]
```

Update the image references in the deployment manifests accordingly.
