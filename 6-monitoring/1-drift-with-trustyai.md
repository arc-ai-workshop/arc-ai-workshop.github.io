# 🔭 Drift Detection with TrustyAI

In this lab you connect JobCast to TrustyAI, give it a picture of what normal looks like, and then watch a drift metric react when Borealis users change their behaviour.

> ⏱️ About 45 minutes · Adapted from AI-500 (Enable Monitoring, TrustyAI) and the OpenShift AI 3.5 documentation (Configuring TrustyAI, Monitoring data drift)

## 🛠️ Platform preparation (cluster-admin)

1. Enable monitoring for user-defined projects, so TrustyAI and model metrics land in Prometheus:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: v1
    kind: ConfigMap
    metadata:
      name: cluster-monitoring-config
      namespace: openshift-monitoring
    data:
      config.yaml: |
        enableUserWorkload: true
    EOF
    oc get pods -n openshift-user-workload-monitoring
    ```

    If `cluster-monitoring-config` already exists, edit it and add `enableUserWorkload: true` instead of replacing it.

2. Let the KServe logger trust TrustyAI's TLS certificate. The operator owns the KServe configuration and reverts manual edits, so first mark it as unmanaged, then add three fields to the JSON under the `logger` key:

    ```bash
    oc annotate configmap inferenceservice-config -n redhat-ods-applications opendatahub.io/managed=false
    oc get configmap inferenceservice-config -n redhat-ods-applications -o jsonpath='{.data.logger}' | jq .
    oc edit configmap inferenceservice-config -n redhat-ods-applications
    ```

    Edit the real `logger` key near the bottom, not the commented `_example` block at the top. Inside `logger`, add:

    ```json
    "caBundle": "kserve-logger-ca-bundle",
    "caCertFile": "service-ca.crt",
    "tlsSkipVerify": false
    ```

3. In the model's project, create the CA bundle ConfigMap the logger refers to. OpenShift injects the service CA into it:

    ```bash
    cat << 'EOF' | oc apply -n arc-ops -f-
    apiVersion: v1
    kind: ConfigMap
    metadata:
      name: kserve-logger-ca-bundle
      annotations:
        service.beta.openshift.io/inject-cabundle: "true"
    data: {}
    EOF
    ```

## 🛡️ Install TrustyAI for arc-ops

1. Create a `TrustyAIService` in the project. It stores inference data on a small PVC and computes scheduled metrics every 5 seconds. `batchSize` is how many stored rows TrustyAI considers, and TrustyAI only finds reference data inside that window, so make it large: the next lab uploads a second reference after thousands of requests. It cannot be changed after the service is created.

    ```bash
    cat << 'EOF' | oc apply -n arc-ops -f-
    apiVersion: trustyai.opendatahub.io/v1
    kind: TrustyAIService
    metadata:
      name: trustyai-service
    spec:
      storage:
        format: "PVC"
        folder: "/inputs"
        size: "1Gi"
      data:
        filename: "data.csv"
        format: "CSV"
      metrics:
        schedule: "5s"
        batchSize: 20000
    EOF
    ```

2. Wait for it, then restart the JobCast predictor so it picks up the request logger that TrustyAI configures for models in the project:

    ```bash
    oc get pods -n arc-ops -l app=trustyai-service -w
    oc rollout restart deployment/jobcast-predictor -n arc-ops
    oc get inferenceservice jobcast -n arc-ops -o jsonpath='{.spec.predictor.logger}{"\n"}'
    ```

    The last command should print a logger pointing at the TrustyAI service. In the dashboard, the JobCast deployment now has a **Model bias** tab, a quick sign that TrustyAI is connected to the model. It stays empty ("Bias metrics not configured"): the tab is for fairness metrics, which you can configure there. For simplicity this lab watches its metrics in Prometheus, where the rest of ARC's metrics are stored as well.

3. Get the TrustyAI endpoint and a token for `ops-user`. Keep this terminal open:

    ```bash
    oc login -u ops-user -p arc-workshop
    export TOKEN=$(oc whoami -t)
    export TRUSTY=https://$(oc get route trustyai-service -n arc-ops -o jsonpath='{.spec.host}')
    echo $TRUSTY
    ```

?> If there is no route, OpenShift AI 3.x may expose the service only inside the cluster. Use `oc port-forward -n arc-ops svc/trustyai-service 8443:443` and set `TRUSTY=https://localhost:8443`.

## 📐 Give TrustyAI a reference

Drift is always measured against something. You upload a sample of JobCast's training data tagged `TRAINING`.

1. In your `jobcast-wb` workbench, create `trustyai.ipynb` and build the reference payload from the training data you generated on Day 2. It sends real model predictions as the outputs:

    ```python
    import json, requests
    import pandas as pd

    FEATURES = ["queue", "group", "cores", "gpus", "mem_gb", "walltime_h", "input_gb", "user_overrun_rate"]
    # Port 9081 is the KServe logging agent in front of the model. Calls to 8080 skip it and TrustyAI never sees them.
    URL = "http://jobcast-predictor.arc-ops.svc.cluster.local:9081/v2/models/jobcast/infer"

    ref = pd.read_csv("borealis_jobs.csv").sample(1000, random_state=1)[FEATURES].astype("float32")
    rows = ref.values.tolist()

    # Ask JobCast for its predictions on the reference rows.
    # Send only "inputs": TrustyAI rejects logged requests that also list "outputs".
    # MLServer then returns the predicted label as a single output called "predict".
    pred = requests.post(URL, json={"inputs": [{"name": "input", "shape": [len(rows), 8],
                                                "datatype": "FP32", "data": sum(rows, [])}]}).json()
    outputs = {o["name"]: o for o in pred["outputs"]}

    payload = {
        "model_name": "jobcast",
        "data_tag": "TRAINING",
        "request": {"inputs": [{"name": "input", "shape": [len(rows), 8], "datatype": "FP32", "data": rows}]},
        "response": {"outputs": [
            {"name": "predict", "shape": [len(rows), 1], "datatype": "INT64", "data": outputs["predict"]["data"]},
        ]},
    }
    with open("training_data.json", "w") as f:
        json.dump(payload, f)
    print("wrote", len(rows), "reference rows")
    ```

2. Download `training_data.json` to your terminal machine (or copy it with `oc cp` from the workbench pod), then upload it:

    ```bash
    WB_POD=$(oc get pods -n arc-ops -l app=jobcast-wb -o jsonpath='{.items[0].metadata.name}')
    oc cp arc-ops/$WB_POD:/opt/app-root/src/training_data.json ./training_data.json -c jobcast-wb
    curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/data/upload \
      -H 'Content-Type: application/json' -d @training_data.json
    ```

    Expected response: `1000 datapoints successfully added to jobcast data`.

3. Give the columns readable names so dashboards and metrics use them:

    ```bash
    curl -sk -H "Authorization: Bearer ${TOKEN}" -X POST $TRUSTY/info/names -H 'Content-Type: application/json' -d '{
      "modelId": "jobcast",
      "inputMapping": {
        "input-0": "queue", "input-1": "group", "input-2": "cores", "input-3": "gpus",
        "input-4": "mem_gb", "input-5": "walltime_h", "input-6": "input_gb", "input-7": "user_overrun_rate"
      },
      "outputMapping": {"predict-0": "overrun_predicted"}
    }'
    curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/info | jq '.["jobcast"].data.inputSchema.nameMapping'
    ```

!> TrustyAI derives raw column names from the tensor names and positions. If the mapping call reports unknown columns, run `curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/info | jq` and use the names it lists.

## 📏 Schedule the drift metric

**MeanShift** compares the mean of each live feature with the reference using a t-test. Values near **1** mean "looks like training"; values near **0** mean the feature has drifted. The request's `batchSize` sets the window: MeanShift compares the reference with the latest 3000 requests, so old traffic stops counting once enough new traffic arrives.

```bash
curl -sk -H "Authorization: Bearer ${TOKEN}" -X POST $TRUSTY/metrics/drift/meanshift/request \
  -H 'Content-Type: application/json' -d '{"modelId": "jobcast", "referenceTag": "TRAINING", "batchSize": 3000}'
```

?> Scheduled metrics live in the TrustyAI pod's memory. If the pod restarts, list them with `curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/metrics/drift/meanshift/requests` and schedule the request again if it is gone.

## 🚦 Normal traffic, then drift

1. Back in the notebook, send a stream of ordinary Borealis jobs, drawn from the same distribution as training:

    ```python
    import numpy as np, time

    def score(batch):
        r = requests.post(URL, json={"inputs": [{"name": "input", "shape": [len(batch), 8], "datatype": "FP32",
                                                 "data": batch.astype("float32").values.ravel().tolist()}]})
        r.raise_for_status()

    normal = pd.read_csv("borealis_jobs.csv").sample(2000, random_state=2)[FEATURES]
    for chunk in np.array_split(normal, 40):
        score(chunk); time.sleep(0.5)
    print("sent normal traffic")
    ```

2. In the OpenShift console, switch to the `arc-ops` project, go to **Observe** → **Metrics** and run:

    ```text
    trustyai_meanshift{model="jobcast"}
    ```

    Set the refresh to 15 seconds. Most values sit somewhere between about 0.3 and 1: they are p-values, not similarity scores, so they move around even without drift, and one feature may dip below 0.05 by chance. Drift looks very different: a value of almost exactly 0.

3. Now simulate the Borealis change: a new short-job queue and a faster filesystem. Users request 1 to 2 hour walltimes and inputs ten times larger:

    ```python
    drifted = normal.copy()
    drifted["walltime_h"] = np.random.default_rng(3).choice([1, 2], size=len(drifted))
    drifted["input_gb"] = drifted["input_gb"] * 10
    for chunk in np.array_split(drifted, 40):
        score(chunk); time.sleep(0.5)
    print("sent drifted traffic")
    ```

4. Watch the metric again. `walltime_h` and `input_gb` fall towards 0 while the untouched features stay high. The model output `overrun_predicted` drops too, because JobCast now predicts overruns far more often:

    ```text
    trustyai_meanshift{model="jobcast", subcategory=~"walltime_h|input_gb|cores"}
    ```

## 🚨 Turn drift into an alert

ARC wants a ticket, not a graph nobody watches. Add a `PrometheusRule` to the project (as admin):

```bash
oc login -u <your admin user>
cat << 'EOF' | oc apply -n arc-ops -f-
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: jobcast-drift
spec:
  groups:
    - name: jobcast.rules
      rules:
        - alert: JobCastInputDrift
          expr: min by (subcategory) (trustyai_meanshift{model="jobcast"}) < 0.001
          for: 5m
          labels:
            severity: warning
            team: arc-ops
          annotations:
            summary: "JobCast input {{ $labels.subcategory }} has drifted from training data"
            description: "Retrain JobCast with recent Borealis history (run the jobcast-training pipeline)."
EOF
```

After five minutes of drifted traffic the alert fires under **Observe** → **Alerting**.

?> Why `0.001` and not the usual `0.05`? The rule checks nine columns. Even with no drift at all, the chance that at least one of nine p-values falls below 0.05 is about one in three, so the alert would fire on noise. Real drift drives the value to almost exactly 0.

## 🧪 Check your understanding

- Drift fired on `walltime_h`. Does that mean JobCast is wrong? What would you check before retraining?
- How does the alert close the loop with the pipeline you built on Day 2?

**Congratulations!** 🎉 JobCast is watched for drift and ARC gets an alert when Borealis changes under it. Leave the alert firing: in the next lab you act on it.
