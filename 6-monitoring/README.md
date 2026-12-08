# 🔭 Module 6: Model Monitoring

> Day 3 early afternoon · Slides: Day3-2-Module-6-Monitoring · Labs: about 75 minutes

A model that was accurate at training time can quietly go wrong in production when the world changes. Borealis is about to change: ARC is introducing a new short-job queue and a faster parallel filesystem, so users will submit shorter jobs with much bigger inputs. JobCast never saw jobs like that. In this module you watch for exactly that kind of **data drift**.

## 🖼️ Big Picture

```text
  Slurm submit filter ──▶ JobCast (MLServer, RawDeployment) ──▶ prediction
                                │ KServe logger (every request and response)
                                ▼
                        TrustyAI service (arc-ops)
                        compares live inputs with the TRAINING reference
                                │ trustyai_meanshift, trustyai_spd, ...
                                ▼
                 OpenShift user workload monitoring (Prometheus) → alerts, dashboards
```

Model monitoring has two halves, and ARC needs both:

| Operational | Model quality |
| --- | --- |
| Is it up? How fast? How many errors? | Is the input still like the training data? Is the model fair? |
| Request rate, latency, error rate, CPU and GPU usage | Data drift (MeanShift, KS test), bias (SPD, DIR) |
| Prometheus metrics from the runtime | TrustyAI metrics in the same Prometheus |

## 🎯 Learning Outcomes

- Enable TrustyAI for a project and connect it to a KServe RawDeployment model
- Upload a training reference and map feature names
- Schedule a drift metric and query it in Prometheus
- Recognise drift when the input distribution changes, and decide what to do about it
- Close the loop: evaluate, retrain with the pipeline, register and roll out a new version, and reset the drift baseline

## 🧰 Tools used in this module

- TrustyAI service and operator
- OpenShift user workload monitoring

## Labs

1. [🔭 Drift Detection with TrustyAI](6-monitoring/1-drift-with-trustyai.md)
2. [🔁 Close the Loop: Retrain and Redeploy](6-monitoring/2-close-the-loop.md)
