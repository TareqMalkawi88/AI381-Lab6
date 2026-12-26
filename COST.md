# COST.md · AI381 churn API

Approximate list prices in USD for West Europe, rounded for teaching. Re-check the Azure pricing
calculator before you quote a number: prices and free grants change.

## Lab 3 and 4: Azure Container Apps (consumption plan, scale to zero)

| Item | Usage in a teaching week | Cost |
|---|---|---|
| churn-api, 0.5 vCPU / 1 GiB, about 5 active hours per week | about 9,000 vCPU-seconds and 18,000 GiB-seconds | inside the monthly free grant (180,000 vCPU-s, 360,000 GiB-s, 2M requests) |
| Log Analytics, 30-day retention | under 0.5 GB per month | about $1 |
| Storage account for Terraform state | a few KB | under $0.10 |
| **Total per month** | | **about $1** |

## Lab 5: the same deployment on AKS (estimate only: students do not create AKS)

| Item | Choice | Approximate monthly cost |
|---|---|---|
| Control plane | AKS Free tier (no uptime SLA) | $0 |
| Nodes | 2 × Standard_B2s (2 vCPU, 4 GiB), always on, 730 h | about $60–70 |
| Managed disks | 2 × 32 GB Standard SSD (OS) | about $5 |
| Load balancer + public IP | Standard | about $20 |
| Monitoring | Managed Prometheus + Grafana, small | about $10–20 |
| **Total per month** | | **about $95–115** |

## What this tells us

- A small, spiky API costs about 100 times less on Container Apps with scale to zero than on an always-on AKS cluster.
- AKS starts to pay off with many services, steady traffic, or needs that Container Apps cannot meet (custom operators, GPUs, service mesh).
- The biggest saving on AKS would be the cluster autoscaler plus spot nodes for non-critical work.


## Lab 6: LLM Serving and Cost Analysis

### Laptop Benchmark — vLLM CPU

- Model: Qwen/Qwen3-0.6B
- Runtime: vLLM 0.31.0
- Hardware: Intel Core i5-13420H, CPU

| Where | Concurrency | TTFT median (s) | TTFT worst (s) | Total tokens/s | Cost while running | $ per 1M tokens |
|---|---:|---:|---:|---:|---|---:|
| Laptop (CPU) | 1 | 0.48 | 0.52 | 19.6 | Electricity only | N/A |
| Laptop (CPU) | 4 | 1.86 | 1.88 | 29.0 | Electricity only | N/A |

### Local Cloud-Size Simulation — Ollama CPU

- Model: qwen2.5:3b
- Runtime: Ollama 0.40.21
- Docker limits: 2 vCPU / 4 GiB RAM
- Benchmark requests: 8 per concurrency level
- Estimated hourly cost: $0.216

| Where | Concurrency | TTFT median (s) | TTFT worst (s) | Total tokens/s | Cost while running | $ per 1M tokens |
|---|---:|---:|---:|---:|---|---:|
| Laptop Docker (2 vCPU / 4 GiB) | 1 | 0.21 | 0.31 | 5.0 | $0.216/hour (estimated) | $12.05 |
| Laptop Docker (2 vCPU / 4 GiB) | 4 | 28.25 | 34.41 | 6.3 | $0.216/hour (estimated) | $9.57 |

### Cloud Cost Formula

Cost per million tokens:

`0.216 / (tokens per second × 3600) × 1,000,000`

Note: The cloud-size benchmark was simulated locally using Docker resource limits. No Azure Container Apps deployment was performed, so these are estimated cloud-equivalent costs, not actual Azure measurements.

### Observations

- Increasing concurrency improved aggregate throughput but significantly increased TTFT.
- Qwen2.5:3b under 2 vCPU / 4 GiB resource limits showed limited throughput.
- The local vLLM Qwen3-0.6B benchmark achieved higher throughput than the constrained Ollama Qwen2.5:3b benchmark.
- Scale-to-zero can reduce cloud costs while idle, but cold starts may increase initial response latency.
