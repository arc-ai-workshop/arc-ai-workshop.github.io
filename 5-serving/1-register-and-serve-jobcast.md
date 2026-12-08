# 📚 Register and Serve JobCast

The pipeline publishes JobCast to S3 every week, but an S3 path is not a catalogue. In this lab you create ARC's model registry, register JobCast with its metrics, and deploy it as an API.

> ⏱️ About 60 minutes · Adapted from AI-500 (Model Registry, Model Deployment) and the Platform Foundation Bootcamp (Deploy Model), rewritten for OpenShift AI 3.5 single-model serving

## 🗄️ Create ARC's model registry (platform team)

A model registry stores model metadata (names, versions, artifact locations, properties) in a relational database. Registries live in the `rhoai-model-registries` namespace.

1. As your cluster-admin, open the dashboard and go to **Settings** → **Model registry settings** (it may be labelled **AI registry settings**).

2. Click **Create model registry**:
    - **Name:** `arc-registry`
    - **Database:** if the form offers a **default database** option, choose it for this lab. Otherwise deploy the lab MySQL database below and enter its details.

<details>
<summary>Lab MySQL database (only if no default database option is offered)</summary>

```bash
cat << 'EOF' | oc apply -n rhoai-model-registries -f-
apiVersion: v1
kind: Secret
metadata:
  name: registry-db
stringData:
  database-name: registry
  database-user: registry
  database-password: arc-registry-db
---
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: registry-db
spec:
  accessModes: ["ReadWriteOnce"]
  resources: {requests: {storage: 5Gi}}
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: registry-db
spec:
  replicas: 1
  selector: {matchLabels: {app: registry-db}}
  template:
    metadata: {labels: {app: registry-db}}
    spec:
      containers:
      - name: mysql
        image: registry.redhat.io/rhel9/mysql-80:latest
        env:
        - {name: MYSQL_DATABASE, valueFrom: {secretKeyRef: {name: registry-db, key: database-name}}}
        - {name: MYSQL_USER, valueFrom: {secretKeyRef: {name: registry-db, key: database-user}}}
        - {name: MYSQL_PASSWORD, valueFrom: {secretKeyRef: {name: registry-db, key: database-password}}}
        ports: [{containerPort: 3306}]
        volumeMounts: [{name: data, mountPath: /var/lib/mysql/data}]
      volumes:
      - {name: data, persistentVolumeClaim: {claimName: registry-db}}
---
apiVersion: v1
kind: Service
metadata:
  name: registry-db
spec:
  selector: {app: registry-db}
  ports: [{port: 3306, targetPort: 3306}]
EOF
```

In the form use host `registry-db.rhoai-model-registries.svc.cluster.local`, port `3306`, user `registry`, password `arc-registry-db`, database `registry`.

</details>

3. Wait for the registry to show **Available**:

    ```bash
    oc get modelregistries.modelregistry.opendatahub.io -n rhoai-model-registries
    oc get pods -n rhoai-model-registries
    ```

    ?> Use the full resource name. A plain `oc get modelregistries` returns the cluster-wide platform component (`default-modelregistry`), not your registry.

4. Grant access: open the registry's **Manage permissions** and add the group `arc-users` (or only `team-ops`, if ARC wants per-team registries). Users outside the listed groups cannot see the registry.

## 📝 Register JobCast

1. As `ops-user`, go to **AI Hub** → **Registry** (or **Model registry**), select `arc-registry` and click **Register model**:
    - **Model name:** `JobCast`
    - **Description:** Predicts whether a Borealis job will overrun its requested walltime
    - **Version name:** `2`
    - **Version description:** Trained by the `jobcast-v2` pipeline run
    - **Source model format:** `onnx`, **version** `1`
    - **Model location:** **Object storage**, autofill from the `jobcast-s3` connection, **Path:** `jobcast/2`

?> The path is the version folder (`jobcast/2`), not the `.onnx` file. The serving runtime loads the model file it finds in that folder.

2. Open the registered version and add properties ARC wants to track: `roc_auc` with the value from the pipeline run's metrics, `pipeline_run` = `jobcast-v2`, `owner` = `arc-ops`.

## 🚀 Deploy JobCast

1. On the registered version, click **Deploy** and choose the project **ARC Ops research**. Fill in:
    - **Model deployment name:** `jobcast`
    - **Serving runtime:** *MLServer ServingRuntime for KServe*
    - **Model framework:** `onnx - 1`
    - **Number of replicas:** `1`
    - **Hardware profile:** *ARC CPU (standard)*
    - **Model access** (external route) and **Token authentication:** leave unchecked. They are greyed out for `ops-user`, because the dashboard only enables them for project admins and `team-ops` has `edit` on `arc-ops`.

?> Why not *OpenVINO Model Server*? JobCast is a scikit-learn gradient-boosting model, and its ONNX export uses tree-ensemble operators (`ai.onnx.ml.TreeEnsembleClassifier`) that OpenVINO cannot load. MLServer runs ONNX models with ONNX Runtime, which supports them.

!> In production ARC would turn on **token authentication**, so only callers with a service-account token for the project (such as the Slurm submit filter) can reach JobCast.

2. Watch it come up. The dashboard queues it through Kueue, pulls the model from S3 and starts MLServer:

    ```bash
    oc get inferenceservice jobcast -n arc-ops -w
    oc get pods -n arc-ops -l serving.kserve.io/inferenceservice=jobcast
    ```

3. As admin (platform team), expose JobCast outside the cluster. KServe creates an OpenShift route for it:

    ```bash
    oc label inferenceservice jobcast -n arc-ops networking.kserve.io/visibility=exposed
    ```

4. Look at what KServe created. In RawDeployment mode it is a plain `Deployment`, `Service` and `Route`:

    ```bash
    oc get deployment,service -n arc-ops -l serving.kserve.io/inferenceservice=jobcast
    oc get route jobcast -n arc-ops
    oc get inferenceservice jobcast -n arc-ops -o jsonpath='{.status.url}{"\n"}{.status.address.url}{"\n"}'
    ```

    The first URL is external, the second is the in-cluster address.

## 📞 Call JobCast

1. In your `jobcast-wb` workbench, open a new notebook and score two planned jobs: a risky one (short walltime, big input, habitual over-runner) and a safe one:

    ```python
    import requests

    # In-cluster address of the predictor, from the InferenceService status
    url = "http://jobcast-predictor.arc-ops.svc.cluster.local:8080/v2/models/jobcast/infer"

    # queue, group, cores, gpus, mem_gb, walltime_h, input_gb, user_overrun_rate
    risky = [1, 0, 8, 2, 48.0, 2, 400.0, 0.45]
    safe  = [0, 1, 64, 0, 256.0, 24, 10.0, 0.05]

    payload = {
        "inputs": [{"name": "input", "shape": [2, 8], "datatype": "FP32", "data": risky + safe}],
        # Ask for both model outputs; without this MLServer only returns the label
        "outputs": [{"name": "label"}, {"name": "probabilities"}],
    }
    r = requests.post(url, json=payload, timeout=10)
    r.raise_for_status()
    for out in r.json()["outputs"]:
        print(out["name"], out["data"])
    ```

    `label` is `[1, 0]` and `probabilities` shows a high overrun risk for the first job and a low one for the second.

?> If the URL does not answer, compare it with `oc get inferenceservice jobcast -n arc-ops -o jsonpath='{.status.address.url}'`. The port and path can differ by runtime version; the `/v2/models/<name>/infer` part is the KServe v2 protocol and stays the same.

2. Call it from outside the cluster, the way the Slurm submit filter on Borealis would:

    ```bash
    JOBCAST_URL=$(oc get inferenceservice jobcast -n arc-ops -o jsonpath='{.status.url}')
    curl -sk $JOBCAST_URL/v2/models/jobcast/infer -H 'Content-Type: application/json' \
      -d '{"inputs":[{"name":"input","shape":[1,8],"datatype":"FP32","data":[1,0,8,2,48.0,2,400.0,0.45]}],
           "outputs":[{"name":"label"},{"name":"probabilities"}]}' | jq .outputs
    ```

3. Check the model metadata endpoint, useful for debugging input names and shapes:

    ```bash
    curl -sk $JOBCAST_URL/v2/models/jobcast | jq .
    ```

## 🔁 Roll out a new version

When next week's pipeline publishes `jobcast/weekly/model.onnx`, ARC registers it as a new version pointing at its folder and redeploys from that version. The deployment serves exactly the folder it points at, so a new version never goes live by accident. ARC's convention is to publish production versions as numbers (`3`, `4`, ...) so registry versions and S3 folders line up. For now, see the versions you have:

```bash
oc run mc -n arc-storage --rm -i --restart=Never \
  --image=cgr.dev/chainguard/minio-client:latest \
  --env=MC_HOST_arc=http://arc-minio:arc-minio-secret@minio.arc-storage.svc:9000 \
  -- ls arc/jobcast-models/jobcast/
```

## 🧪 Check your understanding

- What does the model registry give ARC that the S3 bucket alone does not?
- JobCast runs on CPU. What would you change in the deployment to run it on a GPU?

**Congratulations!** 🎉 JobCast is registered, served and callable. Next, light up a GPU with Stella.
