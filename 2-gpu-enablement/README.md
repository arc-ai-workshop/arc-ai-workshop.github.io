# 🏎️ Module 2: GPU Enablement

> Day 1 afternoon · Slides: Day 1 deck, section 3 · Labs: about 165 minutes

ARC bought GPU nodes for the AI Platform, but OpenShift does not know how to use them yet. In this module you turn bare GPU hardware into a managed, shareable, self-service resource.

## 🖼️ Big Picture

GPU enablement on OpenShift is a stack. Each layer depends on the one below it:

```text
  Users pick a hardware profile in the dashboard          ← Lab 2.3
  ─────────────────────────────────────────────────
  Sharing: time-slicing or MIG (more pods per GPU)        ← Lab 2.2
  ─────────────────────────────────────────────────
  NVIDIA GPU operator: driver, container toolkit,         ← Lab 2.1
  device plugin, GPU feature discovery, DCGM exporter
  ─────────────────────────────────────────────────
  Node Feature Discovery: labels nodes with PCI vendor    ← Lab 2.1
  ─────────────────────────────────────────────────
  GPU worker node (bare metal or cloud instance)
```

## 🎯 Learning Outcomes

- Install Node Feature Discovery and the NVIDIA GPU operator
- Verify the GPU stack and monitor GPUs with DCGM metrics and dashboards
- Share one physical GPU between several workloads with time-slicing, and know when MIG is the better choice
- Keep non-AI workloads off GPU nodes with taints and tolerations
- Publish hardware profiles so researchers can request GPUs from the dashboard

## 🧰 Tools used in this module

- Node Feature Discovery operator
- NVIDIA GPU operator (certified)
- OpenShift monitoring (Prometheus and console dashboards)
- OpenShift AI hardware profiles

## Labs

1. [🏎️ Enable NVIDIA GPUs](2-gpu-enablement/1-enable-gpus.md)
2. [⏱️ Share GPUs](2-gpu-enablement/2-share-gpus.md)
3. [🎛️ Hardware Profiles](2-gpu-enablement/3-hardware-profiles.md)
