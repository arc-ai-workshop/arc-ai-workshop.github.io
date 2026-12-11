# 🔁 Close the Loop: Retrain and Redeploy

The `JobCastInputDrift` alert from the previous lab has fired: Borealis users now submit short jobs with much bigger inputs. In this lab you act on it. You check whether the drift actually hurts JobCast, retrain on recent history with the Day 2 pipeline, register and roll out the new version, and point TrustyAI at the new normal so the alert clears.

> ⏱️ About 30 minutes · Written for this workshop; builds on Labs 4.2, 5.1 and 6.1

## 🧭 The loop you are closing

```text
 drift alert ──▶ evaluate ──▶ retrain (pipeline) ──▶ register v3 ──▶ redeploy ──▶ new reference ──▶ alert clears
   (Lab 6.1)     (is it worse?)  (Lab 4.2)            (Lab 5.1)       (rollout)    (TrustyAI)
```

You need the `jobcast-wb` workbench, the TrustyAI terminal from Lab 6.1 (with `TOKEN` and `TRUSTY` set), and the `jobcast-training` pipeline from Lab 4.2.

## 🔍 Step 1: Is the drift hurting JobCast?

Drift means the inputs changed. It does not automatically mean the predictions got worse. Before spending compute on retraining, ARC checks the current model against recent jobs whose outcome is already known.

1. In `jobcast-wb`, open `trustyai.ipynb` and add a cell that simulates a week of finished jobs after the Borealis change (half of the jobs use the new short-job queue), then scores them with the deployed model:

    ```python
    import numpy as np, pandas as pd, requests
    from sklearn.metrics import roc_auc_score

    FEATURES = ["queue", "group", "cores", "gpus", "mem_gb", "walltime_h", "input_gb", "user_overrun_rate"]
    # Evaluation calls go straight to the model (8080), so they are not recorded as live traffic by TrustyAI.
    EVAL_URL = "http://jobcast-predictor.arc-ops.svc.cluster.local:8080/v2/models/jobcast/infer"
    # Live traffic goes through the KServe logging agent (9081), so TrustyAI records it.
    LIVE_URL = "http://jobcast-predictor.arc-ops.svc.cluster.local:9081/v2/models/jobcast/infer"

    def borealis_week(n, seed, new_queue_share):
        """Finished Borealis jobs with known outcomes; same simulator as the Day 2 pipeline."""
        rng = np.random.default_rng(seed)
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
        X = pd.DataFrame({"queue": queue, "group": group, "cores": cores, "gpus": gpus, "mem_gb": mem_gb,
                          "walltime_h": walltime_h, "input_gb": input_gb, "user_overrun_rate": user_overrun_rate})
        return X.astype("float32"), overran

    def live_check(X, y, label):
        """Score X with the deployed JobCast and compare it with what actually happened."""
        r = requests.post(EVAL_URL, json={"inputs": [{"name": "input", "shape": [len(X), 8], "datatype": "FP32",
                                                      "data": X[FEATURES].values.ravel().tolist()}],
                                          "outputs": [{"name": "probabilities"}]})
        r.raise_for_status()
        p = np.array({o["name"]: o for o in r.json()["outputs"]}["probabilities"]["data"]).reshape(-1, 2)[:, 1]
        print(f"{label}: actual overrun rate {y.mean():.2f} | predicted {p.mean():.2f} | "
              f"accuracy {((p > 0.5) == y).mean():.3f} | ROC AUC {roc_auc_score(y, p):.3f}")

    recent_X, recent_y = borealis_week(3000, seed=101, new_queue_share=0.5)
    live_check(recent_X, recent_y, "JobCast v2 on last week")
    ```

2. Read the line carefully. JobCast v2 still ranks jobs reasonably well, but it now **over-predicts** overruns: it learned that big inputs mean slow jobs, and on the new filesystem they no longer are. In the simulator, expect roughly 0.52 actual against 0.59 predicted, with accuracy around 0.71. For ARC that means false warnings to users who are submitting perfectly sensible jobs. That is worth a retrain.

?> Drift does not always mean the model is wrong. If the predicted and actual rates still matched, ARC could simply accept the new normal (Step 5) without retraining.

?> These scores use outcomes you already know. In production they come from Slurm accounting a few days after the jobs finish, which is why drift on the **inputs** is the earlier warning.

## 🏋️ Step 2: Retrain with the pipeline

The Day 2 pipeline has a `new_queue_share` parameter: the share of jobs in the training history that follow the new Borealis pattern. Production would read real accounting data instead.

1. In the dashboard, open **Pipelines** → `jobcast-training` and click **Create run**:
    - **Name:** `jobcast-v3`
    - **model_version:** `3`
    - **new_queue_share:** `0.5`
    - **seed:** `43`
    - Keep the other parameters.

> If the pipeline fails because a module is not found, make sure to add it to the KFP pipeline python file on your workbench <br>
> It should look like something like this on the step that you need: <br>
> `@dsl.component(base_image=[...],packages_to_install=["list","of","modules"])`

2. While it runs (about 5 minutes), carry on with Step 3. When it finishes, open the `train-model` node's **Metrics** and note `roc_auc` (about 0.81). The quality gate still applies: if v3 had scored below `min_auc`, nothing would have been published.

3. Confirm v3 reached S3:

    ```bash
    oc run mc -n arc-storage --rm -i --restart=Never \
      --image=cgr.dev/chainguard/minio-client:latest \
      --env=MC_HOST_arc=http://arc-minio:arc-minio-secret@minio.arc-storage.svc:9000 \
      -- ls -r arc/jobcast-models/jobcast
    ```

    You see `jobcast/3/model.onnx` next to versions 1 and 2.

?> Your pipeline was imported on Day 2, before `new_queue_share` existed? Re-import `jobcast_pipeline.yaml` from the updated pipeline code as a **new version** of `jobcast-training`, then create the run on that version.

## 📚 Step 3: Register version 3

1. In **AI Hub** → **Registry**, open **JobCast** in `arc-registry` and click **Register new version**:
    - **Version name:** `3`
    - **Version description:** Retrained after the Borealis short-job queue change
    - **Source model format:** `onnx`, version `1`
    - **Model location:** Object storage, `jobcast-s3` connection, path `jobcast/3`

2. Add properties: `roc_auc` (from the `jobcast-v3` run), `pipeline_run` = `jobcast-v3`, `reason` = `drift on walltime_h and input_gb`.

The registry now tells the full story: what changed, when, why, and which run produced it.

## 🚀 Step 4: Roll out version 3

The deployment serves exactly the folder it points at, so rolling out v3 means pointing it at `jobcast/3`. KServe starts a new pod that downloads v3 and removes the v2 pod only once the new one is ready. The URL and the TrustyAI logger stay the same.

1. Point the deployment at version 3 and wait for the rollout:

    ```bash
    oc patch inferenceservice jobcast -n arc-ops --type merge \
      -p '{"spec":{"predictor":{"model":{"storage":{"path":"jobcast/3"}}}}}'
    oc rollout status deployment/jobcast-predictor -n arc-ops
    ```

2. Confirm which version is live:

    ```bash
    oc get inferenceservice jobcast -n arc-ops -o jsonpath='{.spec.predictor.model.storage.path}{"\n"}'
    NEW_POD=$(oc get pods -n arc-ops -l serving.kserve.io/inferenceservice=jobcast --sort-by=.metadata.creationTimestamp -o name | tail -1)
    oc logs -n arc-ops $NEW_POD -c storage-initializer | grep 'Downloaded object'
    ```

    Expected: `jobcast/3` and `Downloaded object jobcast/3/model.onnx`. The command reads the newest pod, because the v2 pod can take a minute to terminate after the rollout.

?> The registry's **Deployments** view still lists the `jobcast` deployment under version 2: the registry records that link when you deploy from it, and it does not follow later changes to the deployment. The version 3 entry, with its `pipeline_run` and `reason` properties, records what you rolled out and why.

3. Back in the notebook, score the same week again:

    ```python
    live_check(recent_X, recent_y, "JobCast v3 on last week")
    ```

    The predicted overrun rate should now sit close to the actual one (about 0.52), with accuracy up to around 0.73. v2 and v3 were compared on the same week of jobs, which is the only fair comparison.

!> The rolling update avoids downtime, but every caller switches to v3 at once. In production ARC might deploy v3 as a separate deployment first and switch the submit filter over once it is healthy.

## 🎯 Step 5: Point TrustyAI at the new normal

The alert keeps firing as long as TrustyAI compares live traffic with the **old** training data. Give it a reference that matches what v3 was trained on.

1. In the notebook, build and save a new reference from the same mixed population, tagged `TRAINING_V3`:

    ```python
    import json
    ref_X, _ = borealis_week(1000, seed=7, new_queue_share=0.5)
    rows = ref_X[FEATURES].values.tolist()
    # Same rules as Lab 6.1: logged port, only "inputs", and the label comes back as "predict"
    pred = requests.post(LIVE_URL, json={"inputs": [{"name": "input", "shape": [len(rows), 8],
                                                     "datatype": "FP32", "data": sum(rows, [])}]}).json()
    labels = {o["name"]: o for o in pred["outputs"]}["predict"]["data"]
    payload = {"model_name": "jobcast", "data_tag": "TRAINING_V3",
               "request": {"inputs": [{"name": "input", "shape": [len(rows), 8], "datatype": "FP32", "data": rows}]},
               "response": {"outputs": [{"name": "predict", "shape": [len(rows), 1], "datatype": "INT64", "data": labels}]}}
    json.dump(payload, open("training_data_v3.json", "w"))
    ```

2. In the terminal from Lab 6.1, copy it out of the workbench and upload it:

    ```bash
    WB_POD=$(oc get pods -n arc-ops -l app=jobcast-wb -o jsonpath='{.items[0].metadata.name}')
    oc cp arc-ops/$WB_POD:/opt/app-root/src/training_data_v3.json ./training_data_v3.json -c jobcast-wb
    curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/data/upload \
      -H 'Content-Type: application/json' -d @training_data_v3.json
    ```

3. Replace the scheduled MeanShift metric: list the current request, delete it, restart TrustyAI, and schedule a new one against `TRAINING_V3`:

    ```bash
    curl -sk -H "Authorization: Bearer ${TOKEN}" $TRUSTY/metrics/drift/meanshift/requests | jq '.requests[] | {id, ref: .request.referenceTag}'
    OLD_ID=<id from the output>
    curl -sk -H "Authorization: Bearer ${TOKEN}" -X DELETE $TRUSTY/metrics/drift/meanshift/request \
      -H 'Content-Type: application/json' -d "{\"requestId\": \"${OLD_ID}\"}"
    oc rollout restart deployment/trustyai-service -n arc-ops
    oc rollout status deployment/trustyai-service -n arc-ops
    curl -sk -H "Authorization: Bearer ${TOKEN}" -X POST $TRUSTY/metrics/drift/meanshift/request \
      -H 'Content-Type: application/json' -d '{"modelId": "jobcast", "referenceTag": "TRAINING_V3", "batchSize": 3000}'
    ```

    ?> Why the restart? Deleting a request stops the calculation, but TrustyAI keeps exporting the last value of the old metric, which is still 0 for the drifted features. The alert would never clear. The restart drops the stale metric; the stored data stays on the PVC. After a restart TrustyAI only calculates again once new inference data arrives, which the next step sends.

4. Send a stream of "new normal" traffic from the notebook:

    ```python
    import time
    new_normal, _ = borealis_week(2000, seed=202, new_queue_share=0.5)
    for chunk in np.array_split(new_normal, 40):
        requests.post(LIVE_URL, json={"inputs": [{"name": "input", "shape": [len(chunk), 8], "datatype": "FP32",
                                                  "data": chunk[FEATURES].values.ravel().tolist()}]}).raise_for_status()
        time.sleep(0.5)
    print("sent new-normal traffic")
    ```

5. In **Observe** → **Metrics**, query `trustyai_meanshift{model="jobcast"}` again. The values for `walltime_h` and `input_gb` climb back up (anything from about 0.3 to 1 is normal), and within a few minutes `JobCastInputDrift` disappears from **Observe** → **Alerting**.

?> If the alert stays, the 3000-request window may still include drifted requests from Lab 6.1. Send another batch of new-normal traffic and wait a few minutes. If MeanShift reports no data at all, check that the scheduled request still exists (see the note in Lab 6.1).

## 🤖 Should this be automatic?

You just did by hand what ARC could automate: Alertmanager can call a webhook that starts a `jobcast-training` run through the pipelines API. ARC deliberately keeps a person in the loop for Step 1, because drift sometimes means "the world changed, the model is fine" and sometimes means "the data feed is broken". Retraining on broken data is worse than doing nothing.

## 🧪 Check your understanding

- Why did you compare v2 and v3 on the same week of jobs, rather than comparing their pipeline `roc_auc` values?
- After the rollout, why did the drift alert keep firing until you changed TrustyAI's reference?
- What would go wrong if you pointed the deployment at `jobcast/weekly`, the folder the weekly schedule overwrites?

<details>
<summary>Answer to the last question</summary>

The model is downloaded every time a predictor pod starts. With `jobcast/weekly`, any pod restart (a node drain, a crash, a scale-up) would silently pick up whatever the schedule published last, without a review, a registry entry or a rollout. Numbered folders never change once written, so the deployment only changes when someone points it at a new version. That is why ARC publishes production versions as numbers and uses the registry to record which run produced each one.

</details>

**Congratulations!** 🎉 You have closed the loop: an alert led to an evaluation, a gated retrain, a registered version, a rollout and a new baseline. Next, break things on purpose.
