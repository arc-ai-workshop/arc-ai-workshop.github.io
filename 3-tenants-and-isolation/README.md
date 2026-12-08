# 🏢 Module 3: Tenants and Isolation

> Day 2 morning · Slides: Day2-1-Module-3-Multi-tenancy · Labs: about 135 minutes

Three research groups are moving onto the ARC AI Platform today: Operations (`arc-ops`), Astronomy (`arc-astro`) and Climate (`arc-climate`). They must not see each other's work, they must not starve each other of GPUs, and ARC's platform team must stay in control. In this module you build that multi-tenant model.

## 🖼️ Big Picture

ARC isolates tenants in layers. No single feature is enough on its own:

| Layer | Question it answers | ARC uses |
| --- | --- | --- |
| Identity | Who are you? | OpenShift users and groups, mapped to OpenShift AI admin and user groups |
| Namespace | Where do you work? | One data science project per tenant |
| Authorization | What may you do there? | RBAC: `admin`, `edit`, `view` and a custom workbench role |
| Resources | How much may you use? | `ResourceQuota` and `LimitRange` per project |
| Network | Who may talk to your services? | `NetworkPolicy` per project |
| Accelerators | Who gets the GPUs, and when? | Kueue: queues, quotas, cohorts, fair sharing and preemption |
| Hardware | Can tenants share a physical GPU safely? | Dedicated GPUs or MIG for production; time-slicing for dev only |

## 🎯 Learning Outcomes

- Create users and groups and restrict OpenShift AI to them
- Onboard tenants as data science projects with least-privilege RBAC
- Create a custom workbench role from the dashboard
- Apply quotas, limits and network policies per tenant and prove isolation
- Install the Red Hat build of Kueue and integrate it with OpenShift AI
- Build a fair-share GPU model with ClusterQueues, a cohort, borrowing and preemption
- Connect hardware profiles to Kueue queues

## 🧰 Tools used in this module

- OpenShift OAuth (htpasswd identity provider), groups and RBAC
- OpenShift AI user management and custom roles
- Kubernetes `ResourceQuota`, `LimitRange` and `NetworkPolicy`
- Red Hat build of Kueue

## Labs

1. [🏢 Onboard the Tenants](3-tenants-and-isolation/1-onboard-tenants.md) *(new content)*
2. [⚖️ Fair-Share GPUs with Kueue](3-tenants-and-isolation/2-fair-share-gpus.md)
