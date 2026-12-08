# 🧱 Module 1: Platform Foundations

> Day 1 morning · Slides: Day1-0-Welcome, then Day1-1-Module-1-Architecture · Labs: about 90 minutes

ARC's leadership has signed off on the AI Platform. Your first job is to lay the foundation: install Red Hat OpenShift AI 3.5 on the cluster and understand how its pieces fit together before any researcher logs in.

## 🖼️ Big Picture

OpenShift AI is delivered by one **meta-operator**. It does not run AI workloads itself; it installs and manages a family of component operators (dashboard, workbenches, AI pipelines, KServe, TrustyAI, Ray, Kueue integration and more). Two custom resources drive everything:

- **`DSCInitialization` (DSCI)** sets the platform-wide foundation: the applications namespace, monitoring and trusted CA bundles.
- **`DataScienceCluster` (DSC)** is the switchboard. Each component is set to `Managed`, `Removed` or `Unmanaged`.

```text
            Red Hat OpenShift AI Operator (redhat-ods-operator)
                         │ reconciles
          ┌──────────────┴──────────────┐
   DSCInitialization              DataScienceCluster
   (namespaces, monitoring,       (dashboard, workbenches, aipipelines,
    trusted CA bundle)             kserve, modelregistry, trustyai,
                                   ray, trainer, kueue, ...)
                         │ deploys into
             redhat-ods-applications · redhat-ods-monitoring
```

## 🎯 Learning Outcomes

- Install the OpenShift AI 3.5 operator from the `stable-3.x` channel
- Read and verify the `DSCInitialization`
- Create a `DataScienceCluster` sized for ARC's needs
- Navigate the dashboard and find each component's pods and namespaces

## 🧰 Tools used in this module

- OpenShift web console and `oc`
- Red Hat OpenShift AI operator 3.5

## Labs

1. [🧱 Install OpenShift AI 3.5](1-platform-foundations/1-install-openshift-ai.md)
2. [🔭 Explore the Platform](1-platform-foundations/2-explore-the-platform.md)
