# 📚 Module 5: Model Serving

> Day 3 morning · Slides: Day3-1-Module-5-Serving · Labs: about 120 minutes

Two tenants are ready to go live. ARC Operations wants JobCast behind an API the Slurm submit filter can call. Astronomy wants Stella, an LLM assistant, running on ARC's GPUs. In this module you take both to production-style serving on OpenShift AI 3.5.

## 🖼️ Big Picture

```text
                          OpenShift AI model serving (KServe)
   ┌──────────────────────────────────────┬───────────────────────────────────────┐
   │ Predictive: JobCast (arc-ops)        │ Generative: Stella (arc-astro)        │
   │ ONNX in S3 → model registry          │ ModelCar OCI image (Llama 3.1 8B FP8) │
   │ OpenVINO Model Server, CPU           │ vLLM (Red Hat AI Inference Server),   │
   │ InferenceService, RawDeployment      │ GPU via hardware profile and Kueue    │
   │ KServe v2 REST protocol              │ OpenAI-compatible API                 │
   │                                      │ Scale out: llm-d (LLMInferenceService)│
   └──────────────────────────────────────┴───────────────────────────────────────┘
```

!> OpenShift AI 3.x serves models in **RawDeployment** mode (plain Deployments and Services). The Serverless mode is deprecated and ModelMesh multi-model serving is deprecated in favour of single-model serving. Material written for 2.x that uses either will not carry over.

## 🎯 Learning Outcomes

- Create a model registry, control access to it and register a model version
- Deploy a registered model with OpenVINO Model Server and call it over the KServe v2 protocol
- Serve an LLM with vLLM on a GPU through a hardware profile and Kueue
- Call an OpenAI-compatible endpoint and read vLLM's metrics
- Explain when to move from a single vLLM instance to llm-d distributed inference

## 🧰 Tools used in this module

- OpenShift AI model registry
- KServe with OpenVINO Model Server and vLLM runtimes
- Red Hat AI Inference Server (vLLM) and ModelCar images
- llm-d (optional)

## Labs

1. [📚 Register and Serve JobCast](5-serving/1-register-and-serve-jobcast.md)
2. [🌟 Serve Stella on GPUs](5-serving/2-serve-stella.md)
