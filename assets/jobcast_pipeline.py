"""JobCast training pipeline for the ARC AI Platform Workshop (Lab 4.2).

Compile with:  python jobcast_pipeline.py   ->  jobcast_pipeline.yaml
"""
from kfp import compiler, dsl, kubernetes
from kfp.dsl import Dataset, Input, Metrics, Model, Output

BASE_IMAGE = "registry.access.redhat.com/ubi9/python-311:latest"
FEATURES = ["queue", "group", "cores", "gpus", "mem_gb", "walltime_h", "input_gb", "user_overrun_rate"]


@dsl.component(base_image=BASE_IMAGE, packages_to_install=["pandas", "numpy"])
def generate_history(n_jobs: int, seed: int, new_queue_share: float, history: Output[Dataset]):
    """Simulate a batch of finished Borealis jobs (stands in for the scheduler's accounting export).

    new_queue_share is the fraction of jobs submitted after the Borealis change (short-job queue,
    faster filesystem): 1 to 2 hour walltimes and ten times larger inputs that load no slower.
    0 means the old behaviour.
    """
    import numpy as np
    import pandas as pd

    rng = np.random.default_rng(seed)
    n = n_jobs
    queue = rng.choice([0, 1, 2], size=n, p=[0.6, 0.3, 0.1])
    group = rng.choice([0, 1, 2, 3], size=n, p=[0.3, 0.3, 0.2, 0.2])
    cores = rng.choice([1, 4, 8, 16, 32, 64, 128], size=n)
    gpus = np.where(queue == 1, rng.choice([1, 2, 4], size=n), 0)
    mem_gb = cores * rng.uniform(2, 8, size=n)
    walltime_h = rng.choice([1, 2, 4, 8, 12, 24, 48], size=n)
    input_gb = rng.lognormal(mean=3, sigma=1.2, size=n)
    user_overrun_rate = rng.beta(2, 8, size=n)
    changed = rng.uniform(size=n) < new_queue_share
    walltime_h = np.where(changed, rng.choice([1, 2], size=n), walltime_h)
    input_gb = np.where(changed, input_gb * 10, input_gb)
    # The faster filesystem reads the bigger inputs as quickly as the old, small ones
    read_load_gb = np.where(changed, input_gb / 10, input_gb)
    logit = (-4.0 + 2.0 * (walltime_h <= 4) + 0.4 * np.log1p(read_load_gb) + 8.0 * user_overrun_rate
             + 0.7 * (queue == 1) - 0.01 * cores + rng.normal(0, 0.3, size=n))
    overran = (rng.uniform(size=n) < 1 / (1 + np.exp(-logit))).astype(int)
    pd.DataFrame({
        "queue": queue, "group": group, "cores": cores, "gpus": gpus,
        "mem_gb": mem_gb.round(1), "walltime_h": walltime_h,
        "input_gb": input_gb.round(2), "user_overrun_rate": user_overrun_rate.round(3),
        "overran": overran,
    }).to_csv(history.path, index=False)


@dsl.component(base_image=BASE_IMAGE, packages_to_install=["pandas", "scikit-learn", "skl2onnx", "onnx"])
def train_model(history: Input[Dataset], n_estimators: int, max_depth: int,
                onnx_model: Output[Model], metrics: Output[Metrics]) -> float:
    """Train JobCast, report ROC AUC and export the model to ONNX."""
    import pandas as pd
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.metrics import roc_auc_score
    from sklearn.model_selection import train_test_split
    from skl2onnx import convert_sklearn
    from skl2onnx.common.data_types import FloatTensorType

    features = ["queue", "group", "cores", "gpus", "mem_gb", "walltime_h", "input_gb", "user_overrun_rate"]
    jobs = pd.read_csv(history.path)
    X = jobs[features].astype("float32")
    y = jobs["overran"]
    X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=7, stratify=y)

    model = GradientBoostingClassifier(n_estimators=n_estimators, max_depth=max_depth, random_state=7)
    model.fit(X_train, y_train)
    auc = float(roc_auc_score(y_test, model.predict_proba(X_test)[:, 1]))
    metrics.log_metric("roc_auc", round(auc, 4))
    metrics.log_metric("overrun_rate", round(float(y.mean()), 4))

    onx = convert_sklearn(model, initial_types=[("input", FloatTensorType([None, len(features)]))],
                          options={id(model): {"zipmap": False}}, target_opset=15)
    with open(onnx_model.path, "wb") as f:
        f.write(onx.SerializeToString())
    onnx_model.metadata["roc_auc"] = auc
    return auc


@dsl.component(base_image=BASE_IMAGE, packages_to_install=["boto3"])
def publish_model(onnx_model: Input[Model], model_version: str) -> str:
    """Upload the ONNX model to s3://<bucket>/jobcast/<version>/model.onnx using the jobcast-s3 connection."""
    import os
    import boto3

    s3 = boto3.client(
        "s3",
        endpoint_url=os.environ["AWS_S3_ENDPOINT"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        region_name=os.environ.get("AWS_DEFAULT_REGION", "us-east-1"),
    )
    bucket = os.environ["AWS_S3_BUCKET"]
    key = f"jobcast/{model_version}/model.onnx"
    s3.upload_file(onnx_model.path, bucket, key)
    uri = f"s3://{bucket}/{key}"
    print("Published", uri)
    return uri


@dsl.pipeline(name="jobcast-training", description="Generate Borealis job history, train JobCast, gate on quality, publish to S3.")
def jobcast_pipeline(n_jobs: int = 20000, seed: int = 42, n_estimators: int = 200, max_depth: int = 3,
                     min_auc: float = 0.75, model_version: str = "2",
                     new_queue_share: float = 0.0):
    history = generate_history(n_jobs=n_jobs, seed=seed, new_queue_share=new_queue_share)

    trained = train_model(history=history.outputs["history"], n_estimators=n_estimators, max_depth=max_depth)
    trained.set_cpu_request("1").set_memory_request("2Gi")

    # Quality gate: only publish models that are at least as good as min_auc.
    with dsl.If(trained.outputs["Output"] >= min_auc, name="auc-gate"):
        published = publish_model(onnx_model=trained.outputs["onnx_model"], model_version=model_version)
        kubernetes.use_secret_as_env(
            published,
            secret_name="jobcast-s3",
            secret_key_to_env={
                "AWS_ACCESS_KEY_ID": "AWS_ACCESS_KEY_ID",
                "AWS_SECRET_ACCESS_KEY": "AWS_SECRET_ACCESS_KEY",
                "AWS_S3_ENDPOINT": "AWS_S3_ENDPOINT",
                "AWS_S3_BUCKET": "AWS_S3_BUCKET",
                "AWS_DEFAULT_REGION": "AWS_DEFAULT_REGION",
            },
        )


if __name__ == "__main__":
    compiler.Compiler().compile(jobcast_pipeline, package_path="jobcast_pipeline.yaml")
    print("Wrote jobcast_pipeline.yaml")
