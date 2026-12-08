# 🐧 Module 9: Slurm on OpenShift with Slinky

> End of Day 1, after the GPU labs · Slides: Day1-3-Module-9-Slinky · Lab: about 45 minutes

Borealis users have years of Slurm batch scripts. Rewriting them all as Kubernetes jobs is not realistic. **Slinky**, a project from SchedMD (the company behind Slurm), runs Slurm itself inside Kubernetes, so the same `sbatch` scripts can run on the ARC AI Platform's nodes.

!> **Support status:** Slinky is an upstream community project. The Slurm operator in the OpenShift software catalog is published by the Red Hat HPC community, and Red Hat does not provide production support for it. ARC treats it as an evaluation, and so should this lab.

## 🖼️ Big Picture

```text
   Borealis users ──sbatch──▶  slurmctld  (Controller CR, pod slurm-controller-0)
                                   │ schedules onto Slurm "nodes"
                                   ▼
                     NodeSet CR ──▶ slurmd pods  (each pod = one Slurm node)
                                   │ run as ordinary pods on
                                   ▼
                     OpenShift worker nodes (shared with OpenShift AI workloads)

   slurm-operator (namespace slinky) reconciles Controller, NodeSet, LoginSet and Accounting CRs
```

A **NodeSet replica is a pod**, not an OpenShift node. Several `slurmd` pods can share one worker. Scaling the NodeSet scales Slurm's capacity; Slurm drains jobs from a pod before it is removed.

| | Slinky (Slurm in Kubernetes) | Kueue (Kubernetes-native) |
| --- | --- | --- |
| User interface | `sbatch`, `srun`, `squeue` | YAML, dashboard, SDKs |
| Scheduler | Slurm decides inside its NodeSets | Kubernetes scheduler, Kueue admission |
| Best for | Existing Slurm users and scripts | New AI workloads on OpenShift AI |
| Support | Community | Red Hat supported |

## 🎯 Learning Outcomes

- Install the Slurm operator and a Slurm cluster on OpenShift
- Submit and monitor Slurm batch jobs running in pods
- Scale Slurm capacity with a NodeSet
- Explain how Slurm and OpenShift AI workloads can share a cluster, and the open questions for production

## Labs

1. [🐧 Slurm on OpenShift](9-stretch-slinky/1-slurm-on-openshift.md) *(new content)*
