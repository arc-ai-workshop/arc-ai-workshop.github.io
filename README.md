# ARC AI Platform Workshop 🌌

👋 Welcome to the **ARC AI Platform Workshop**, a three-day, hands-on enablement on **Red Hat OpenShift AI 3.5**.

For three days you are part of the platform team at **Aurora Research Computing (ARC)**, a national research supercomputing centre. ARC has run a Slurm cluster called *Borealis* for years. Now its researchers want GPUs for AI, and leadership has asked your team to stand up a shared, multi-tenant **ARC AI Platform** on OpenShift AI, right next to Borealis.

You will build that platform from an empty OpenShift cluster to a working, monitored, tuned service with real tenants on it.

## 🗺️ The Big Picture

| Day | Theme | You will |
| --- | --- | --- |
| 1 | Platform foundations, GPUs and Slurm | Install OpenShift AI 3.5, enable NVIDIA GPUs, share them with time-slicing, publish hardware profiles, and run Borealis-style Slurm jobs on OpenShift with Slinky |
| 2 | Tenants and the data science lifecycle | Onboard research teams with isolation and fair-share GPU quotas, then build and automate the *JobCast* model |
| 3 | Serve, watch, tune | Register and serve *JobCast*, serve the *Stella* LLM on GPUs, monitor drift, troubleshoot, benchmark and tune |
| Stretch | HPC meets AI | Run distributed training with Kueue (take-home, or if your group finishes early) |

## 🧑‍🔬 Meet the tenants

| Tenant | Team | What they want from the platform |
| --- | --- | --- |
| `arc-ops` | ARC Operations data science | **JobCast**: a model that predicts whether a Borealis job will overrun its requested walltime, so the scheduler can warn users before they waste allocation |
| `arc-astro` | Astronomy research group | **Stella**: an LLM research assistant, served on GPUs, that answers questions about observation runs |
| `arc-climate` | Climate modelling group | Distributed GPU training and a path for their existing Slurm batch jobs |

## 🎯 Learning outcomes

By the end of the workshop you will be able to:

- Explain the OpenShift AI 3.5 architecture and install and configure it with the `DataScienceCluster` and `DSCInitialization` resources
- Enable NVIDIA GPUs with Node Feature Discovery and the GPU operator, monitor them, and share them with time-slicing or MIG
- Expose GPUs to users through hardware profiles, taints and tolerations
- Onboard multiple tenants with groups, projects, RBAC, custom workbench roles, quotas and network isolation
- Enforce fair-share GPU quotas across tenants with the Red Hat build of Kueue
- Build a model in a workbench, automate it with AI pipelines, register it and serve it with KServe
- Serve an LLM with vLLM on GPUs and understand where llm-d fits
- Monitor a model for data drift with TrustyAI
- Troubleshoot common failures and benchmark and tune LLM serving with GuideLLM
- Run distributed training and Slurm workloads on the same platform

## 🧭 How the labs work

- Each module starts with a short slide session, then hands-on labs. Roughly **70% of the time is hands-on**.
- You work in a **hands-on group** of three or four. Each group has a **dedicated OpenShift cluster with cluster-admin rights** and NVIDIA GPUs. Your instructor sends the console URL and credentials to your group's contact person.
- One person in the group drives and shares their screen while the others follow and help. Swap drivers at every module so everyone gets hands on the keyboard.
- Enter your cluster domain in the box at the top right of this page. Every `<CLUSTER_DOMAIN>` in the labs is then replaced with your value, so commands and links work as written.
- Run `oc` commands from the **OpenShift web terminal**: click the `>_` icon at the top right of the console. Your instructors install it before the workshop, so you need nothing but a browser. If you prefer, any terminal with the `oc` CLI logged in to your cluster works too.
- **No `>_` icon, or the terminal will not connect?** Once OpenShift AI is installed (after Lab 1.1), you can use a terminal inside an OpenShift AI workbench instead: create a workbench with the **Code Server | Data Science | CPU | Python 3.12** image in any project, open it, choose **Terminal** → **New Terminal**, and run `oc login -u <your-user> --server=<API URL>`. It has `oc` and `kubectl` built in. Ask your instructor for the API URL.

## 📖 Conventions

- `<CLUSTER_DOMAIN>` is your cluster's apps domain, for example `apps.cluster-abc12.example.com`.
- `<NODE_NAME>` means a node name you look up with `oc get nodes`.
- Code blocks that start with `cat << 'EOF' | oc apply -f-` can be pasted straight into a terminal.

?> **Tip:** Notes like this one give extra context or shortcuts.

!> **Warning:** Notes like this one flag steps that can break things or that differ between environments.

## 🧰 Tools used in this workshop

| Tool | Used for |
| --- | --- |
| Red Hat OpenShift AI 3.5 | The AI platform itself: dashboard, workbenches, AI pipelines, model registry, KServe, TrustyAI |
| NVIDIA GPU operator and Node Feature Discovery | GPU drivers, device plugin, time-slicing, MIG, DCGM metrics |
| Red Hat build of Kueue | Quotas, fair sharing and preemption for GPU workloads |
| vLLM (Red Hat AI Inference Server) and GuideLLM | LLM serving and benchmarking |
| MinIO | S3-compatible object storage for data and models (lab stand-in for production storage) |
| Slinky (Slurm operator) | Running Slurm on OpenShift (community project, not supported by Red Hat) |

!> These labs target **OpenShift AI 3.5** on **OpenShift 4.19.9 or later**. They were written against the 3.5 documentation and adapted from Red Hat workshops; run them once on your target cluster before delivery.
