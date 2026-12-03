# 🪴 The Inner Loop

In this lab you provide storage for the tenants, then work as an ARC Operations data scientist: create a workbench, connect it to storage, and build the first version of JobCast.

> ⏱️ About 60 minutes · Adapted from AI-500 (Data Science Project, Connections, Data Science Inner Loop) and the Platform Foundation Bootcamp (Using S3 Storage), rewritten for the JobCast use case

## 🪣 Provide object storage (platform team)

ARC will use its production S3 service later. For the workshop you deploy MinIO in a shared `arc-storage` namespace.

1. Deploy MinIO with persistent storage:

    ```bash
    oc new-project arc-storage
    cat << 'EOF' | oc apply -n arc-storage -f-
    apiVersion: v1
    kind: Secret
    metadata:
      name: minio-root
    stringData:
      MINIO_ROOT_USER: arc-minio
      MINIO_ROOT_PASSWORD: arc-minio-secret
    ---
    apiVersion: v1
    kind: PersistentVolumeClaim
    metadata:
      name: minio-data
    spec:
      accessModes: ["ReadWriteOnce"]
      resources:
        requests:
          storage: 20Gi
    ---
    apiVersion: apps/v1
    kind: Deployment
    metadata:
      name: minio
    spec:
      replicas: 1
      selector:
        matchLabels: {app: minio}
      template:
        metadata:
          labels: {app: minio}
        spec:
          containers:
          - name: minio
            image: quay.io/minio/minio:latest
            args: ["server", "/data", "--console-address", ":9001"]
            envFrom:
            - secretRef: {name: minio-root}
            ports:
            - containerPort: 9000
            - containerPort: 9001
            volumeMounts:
            - {name: data, mountPath: /data}
          volumes:
          - name: data
            persistentVolumeClaim: {claimName: minio-data}
    ---
    apiVersion: v1
    kind: Service
    metadata:
      name: minio
    spec:
      selector: {app: minio}
      ports:
      - {name: api, port: 9000, targetPort: 9000}
      - {name: console, port: 9001, targetPort: 9001}
    EOF
    oc create route edge minio-console -n arc-storage --service=minio --port=console
    oc rollout status deployment/minio -n arc-storage
    ```

2. Create the buckets JobCast needs:

    ```bash
    oc run mc -n arc-storage --rm -i --restart=Never --image=quay.io/minio/mc:latest --command -- sh -c '
      mc alias set arc http://minio.arc-storage.svc:9000 arc-minio arc-minio-secret &&
      mc mb -p arc/jobcast-data arc/jobcast-models arc/jobcast-pipelines &&
      mc ls arc'
    ```

3. Open the MinIO console to look around later:

    ```bash
    echo https://$(oc get route minio-console -n arc-storage -o jsonpath='{.spec.host}')
    ```

?> A single root key shared by every tenant is fine for a lab, not for ARC production. There each tenant gets its own S3 credentials scoped to its own buckets.

## 🔗 Create a connection for arc-ops

Connections store credentials as a secret in the project and inject them into workbenches, pipelines and model servers as environment variables.

1. Log in to the dashboard as `ops-user` / `arc-workshop` (private window, `arc-users` login).

2. Open **ARC Ops research** → **Connections** → **Create connection** → **S3 compatible object storage** and fill in:
    - **Connection name:** `jobcast-s3`
    - **Access key:** `arc-minio`
    - **Secret key:** `arc-minio-secret`
    - **Endpoint:** `http://minio.arc-storage.svc:9000`
    - **Region:** `us-east-1`
    - **Bucket:** `jobcast-models`

3. Create a second connection the same way called `jobcast-pipelines` with bucket `jobcast-pipelines`. You need it for the pipeline server in the next lab.

## 💻 Create the workbench

1. In **ARC Ops research**, go to **Workbenches** → **Create workbench**:
    - **Name:** `jobcast-wb`
    - **Image:** *Jupyter | Data Science | CPU* (Standard Data Science), latest version
    - **Hardware profile:** *ARC CPU (standard)*. JobCast is a small tabular model; it does not need a GPU.
    - **Connections:** attach `jobcast-s3`

2. Click **Create workbench**. Because `arc-ops` is managed by Kueue, the workbench is admitted through the `interactive` queue first. Watch the status: you may briefly see **Queued** before **Starting**.

3. As admin, confirm Kueue admitted it:

    ```bash
    oc get workloads -n arc-ops
    ```

4. When it is **Running**, open the workbench.

## 🧪 Generate the Borealis job history

ARC cannot share real user job logs in a workshop, so you generate a realistic synthetic history. Each row is a finished Borealis job; `overran` is 1 when the job hit its walltime limit.

1. In JupyterLab, create a new notebook called `jobcast.ipynb`.

2. Run this cell to generate 20,000 jobs:

    ```python
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(42)
    n = 20_000

    queue = rng.choice([0, 1, 2], size=n, p=[0.6, 0.3, 0.1])           # 0=cpu, 1=gpu, 2=bigmem
    group = rng.choice([0, 1, 2, 3], size=n, p=[0.3, 0.3, 0.2, 0.2])   # 0=astro, 1=climate, 2=genomics, 3=other
    cores = rng.choice([1, 4, 8, 16, 32, 64, 128], size=n)
    gpus = np.where(queue == 1, rng.choice([1, 2, 4], size=n), 0)
    mem_gb = cores * rng.uniform(2, 8, size=n)
    walltime_h = rng.choice([1, 2, 4, 8, 12, 24, 48], size=n)
    input_gb = rng.lognormal(mean=3, sigma=1.2, size=n)
    user_overrun_rate = rng.beta(2, 8, size=n)                           # how often this user overran before

    # Hidden ground truth: short walltimes, big inputs and habitual over-runners overrun more.
    logit = (-4.0
             + 2.0 * (walltime_h <= 4)
             + 0.4 * np.log1p(input_gb)
             + 8.0 * user_overrun_rate
             + 0.7 * (queue == 1)
             - 0.01 * cores
             + rng.normal(0, 0.3, size=n))
    overran = (rng.uniform(size=n) < 1 / (1 + np.exp(-logit))).astype(int)

    jobs = pd.DataFrame({
        "queue": queue, "group": group, "cores": cores, "gpus": gpus,
        "mem_gb": mem_gb.round(1), "walltime_h": walltime_h,
        "input_gb": input_gb.round(2), "user_overrun_rate": user_overrun_rate.round(3),
        "overran": overran,
    })
    jobs.to_csv("borealis_jobs.csv", index=False)
    jobs.head()
    ```

3. Explore it:

    ```python
    print(jobs["overran"].mean().round(3), "of jobs overran")
    jobs.groupby("walltime_h")["overran"].mean().round(3)
    ```

    Jobs that request 4 hours or less overrun about 60% of the time, against about 26% for longer requests. That is the signal JobCast will learn.

## 🏋️ Train and evaluate JobCast

1. Train a gradient boosting classifier and check how well it ranks risky jobs:

    ```python
    from sklearn.model_selection import train_test_split
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.metrics import roc_auc_score, classification_report

    FEATURES = ["queue", "group", "cores", "gpus", "mem_gb", "walltime_h", "input_gb", "user_overrun_rate"]
    X = jobs[FEATURES].astype("float32")
    y = jobs["overran"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=7, stratify=y)

    model = GradientBoostingClassifier(n_estimators=200, max_depth=3, random_state=7)
    model.fit(X_train, y_train)

    proba = model.predict_proba(X_test)[:, 1]
    print("ROC AUC:", round(roc_auc_score(y_test, proba), 3))
    print(classification_report(y_test, model.predict(X_test)))
    ```

    Expect an AUC of about 0.81. Good enough for a warning system.

2. See which features matter:

    ```python
    pd.Series(model.feature_importances_, index=FEATURES).sort_values(ascending=False).round(3)
    ```

## 📦 Export to ONNX and save to S3

ARC serves JobCast with OpenVINO Model Server, which loads ONNX models. OpenVINO expects a numbered version folder: `jobcast/1/model.onnx`.

1. Install the converter in the workbench:

    ```python
    %pip install -q skl2onnx onnx boto3
    ```

2. Convert the model. `zipmap: False` returns plain probability tensors instead of Python dictionaries, which model servers prefer:

    ```python
    from skl2onnx import convert_sklearn
    from skl2onnx.common.data_types import FloatTensorType

    onnx_model = convert_sklearn(
        model,
        initial_types=[("input", FloatTensorType([None, len(FEATURES)]))],
        options={id(model): {"zipmap": False}},
        target_opset=15,
    )
    with open("model.onnx", "wb") as f:
        f.write(onnx_model.SerializeToString())
    [o.name for o in onnx_model.graph.output]
    ```

    The outputs are `label` and `probabilities`.

3. Upload it with the credentials the connection injected into the workbench:

    ```python
    import os, boto3

    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ["AWS_S3_ENDPOINT"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    bucket = os.environ["AWS_S3_BUCKET"]
    s3.upload_file("model.onnx", bucket, "jobcast/1/model.onnx")
    s3.upload_file("borealis_jobs.csv", bucket, "data/borealis_jobs.csv")
    [o["Key"] for o in s3.list_objects_v2(Bucket=bucket)["Contents"]]
    ```

?> Where did `AWS_S3_ENDPOINT` come from? Run `env | grep AWS` in a terminal. The `jobcast-s3` connection is a secret in the project, mounted into the workbench as environment variables.

## 📈 Optional: track the experiment with MLflow

OpenShift AI 3.5 integrates MLflow across workbenches, pipelines and training. If your instructor enabled an MLflow tracking server for `arc-ops`, log this run so you can compare it with tomorrow's retrains:

```python
import mlflow
mlflow.set_experiment("jobcast")
with mlflow.start_run(run_name="inner-loop-v1"):
    mlflow.log_params({"n_estimators": 200, "max_depth": 3})
    mlflow.log_metric("roc_auc", float(roc_auc_score(y_test, proba)))
```

## 🧪 Check your understanding

- Why did the workbench show **Queued** before it started?
- What would you need to change if ARC moved from MinIO to its production S3 service?

**Congratulations!** 🎉 JobCast v1 exists, but only in your notebook. Next, make it reproducible.
