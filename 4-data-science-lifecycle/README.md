# 🪴 Module 4: Data Science Lifecycle

> Day 2 afternoon · Slides: Day2-2-Module-4-Lifecycle · Labs: about 135 minutes

Borealis users regularly underestimate how long their jobs run. When a job hits its walltime limit, Slurm kills it and every core-hour it used is wasted. The ARC Operations team (`arc-ops`) wants **JobCast**: a model that reads a job's request at submission time and predicts whether it will overrun, so the scheduler can warn the user.

In this module you switch roles from platform engineer to ARC Operations data scientist and take JobCast from a notebook experiment to an automated, repeatable pipeline.

## 🖼️ Big Picture

```text
  Inner loop (Lab 4.1)                         Outer loop (Lab 4.2 and Module 5)
  ┌─────────────────────────────┐              ┌──────────────────────────────────────────┐
  │ Workbench (JupyterLab)      │   commit     │ AI pipeline: generate → train → evaluate │
  │ explore → train → evaluate  │ ───────────▶ │ → export ONNX → upload to S3             │
  │ → export ONNX → save to S3  │              │ scheduled, versioned, reproducible       │
  └─────────────────────────────┘              └───────────────┬──────────────────────────┘
                 │ data connection (S3: MinIO)                  │ register and deploy
                 ▼                                              ▼
          s3://jobcast-data                       Model registry → KServe (Module 5)
```

## 🎯 Learning Outcomes

- Provide shared object storage and expose it to a tenant through a connection
- Create a workbench with the right image and hardware profile, under Kueue
- Explore data, train and evaluate a model, and export it to ONNX
- Configure a pipeline server, build a KFP pipeline in Python and run it on a schedule
- Explain where MLflow experiment tracking fits in OpenShift AI 3.5

## 🧰 Tools used in this module

- MinIO (S3-compatible storage for the lab)
- OpenShift AI workbenches and connections
- scikit-learn, pandas and skl2onnx
- AI pipelines (Kubeflow Pipelines v2 SDK)

## Labs

1. [🪴 The Inner Loop](4-data-science-lifecycle/1-inner-loop.md)
2. [🪄 AI Pipelines](4-data-science-lifecycle/2-ai-pipelines.md)
