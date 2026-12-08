# 🩺 Module 7: Debug and Tune

> Day 3 afternoon · Slides: Day3-3-Module-7-Debug-and-Performance · Labs: about 85 minutes

The ARC AI Platform is live, which means tickets. In this module you work the support queue: a set of realistic failures across Kueue, serving, scheduling, networking and vLLM. Then you put Stella under load, measure it properly and tune it.

## 🖼️ Big Picture

ARC's platform team uses one troubleshooting ladder for every AI workload. Start at the top and stop at the first rung that explains the symptom:

```text
 1. Admission     Did Kueue admit it?            oc get workloads · oc describe workload
 2. Object        Is the CR healthy?             oc get isvc / notebook / job · status conditions
 3. Scheduling    Did the pod get a node?        oc describe pod · events (taints, quota, capacity)
 4. Start-up      Did the containers start?      init containers, storage-initializer logs
 5. Runtime       Is the server healthy?         kserve-container logs · /metrics · readiness
 6. Network       Can callers reach it?          services, NetworkPolicy, gateway, auth
 7. Platform      Is the component healthy?      DSC conditions · operator logs
```

For performance, ARC measures before changing anything, changes one knob at a time, and measures again under the same load.

## 🎯 Learning Outcomes

- Diagnose admission, scheduling, start-up, runtime and network failures on OpenShift AI
- Read Kueue workload conditions and vLLM start-up logs
- Benchmark an LLM endpoint with GuideLLM and interpret TTFT, inter-token latency and throughput
- Tune vLLM batch and memory settings and explain the trade-offs on a shared GPU

## 🧰 Tools used in this module

- `oc`, events and logs
- Kueue workload status
- vLLM metrics, DCGM metrics
- GuideLLM

## Labs

1. [🩺 Troubleshooting Drills](7-debug-and-tune/1-troubleshooting-drills.md) *(new content)*
2. [🥇 Benchmark and Tune](7-debug-and-tune/2-benchmark-and-tune.md)
