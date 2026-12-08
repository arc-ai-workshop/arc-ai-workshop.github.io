# 🏋️ Module 8 (Stretch): Distributed Training

> Take-home, or Day 3 if your group finishes early · Slides: Day3-4-Module-8-Stretch-Distributed-Training · Lab: about 45 minutes

The Climate group trains emulators of physical models across several GPUs, and today they do it with Slurm on Borealis. They want to know whether the ARC AI Platform can do the same with Kubernetes-native tools, inside their fair-share GPU quota.

## 🖼️ Big Picture

| Tool | What it is | Use it for |
| --- | --- | --- |
| **Kubeflow Trainer v2** (`TrainJob`) | Declarative distributed training on top of JobSet, with pre-built `ClusterTrainingRuntime`s such as `torch-distributed` | PyTorch DDP/FSDP jobs submitted as YAML or from a pipeline |
| **KubeRay** (`RayCluster`, `RayJob`) | Ray clusters on OpenShift, created from a notebook with the CodeFlare SDK or as YAML | Python-native distributed work: Ray Train, Ray Data, hyperparameter search |
| **Kueue** | Admission control | Makes both wait for, borrow and give back GPUs fairly |

!> 2.x material often uses the **CodeFlare operator**, **AppWrapper** and the **Kubeflow Training Operator v1** (`PyTorchJob`). The first two were removed in OpenShift AI 3.0 and v1 is deprecated. Use KubeRay and Trainer v2.

## 🎯 Learning Outcomes

- Submit a multi-node PyTorch `TrainJob` through a Kueue queue
- Create a Ray cluster from a notebook with the CodeFlare SDK and run distributed work on it
- Explain how Kueue admits, borrows and preempts distributed jobs as one unit

## Labs

1. [🏋️ Ray and TrainJob](8-stretch-distributed-training/1-ray-and-trainjob.md)
