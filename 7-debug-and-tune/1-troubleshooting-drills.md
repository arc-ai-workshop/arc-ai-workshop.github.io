# 🩺 Troubleshooting Drills

Five tickets just landed in ARC's queue. Each one is a real failure mode on OpenShift AI. Work through them with the troubleshooting ladder from the module introduction. Try each one before opening the hints.

> ⏱️ About 40 minutes · New content written for this workshop

## 🧨 Create the incidents

As cluster-admin, from a terminal that has this repository's `assets` folder (or paste each manifest from it):

```bash
bash assets/drills/break-all.sh
```

The script also stops Stella, so the drills have the GPU to themselves. The cleanup script at the end starts it again.

?> For drill 2, check the name of the serving runtime the dashboard created for JobCast with `oc get servingruntimes -n arc-ops`. If it is not `jobcast`, edit `runtime:` in `drill-2-jobcast-canary.yaml` before running the script.

## 🎫 Ticket 1: "Stella XL never starts"

> *From astro-user:* I deployed `stella-xl` in arc-astro an hour ago. The dashboard just says it is pending. The pod sits in `SchedulingGated`, no errors.

<details>
<summary>Hint</summary>

`SchedulingGated` means something is holding the pod back before the scheduler even sees it. Start at rung 1 of the ladder.

```bash
oc get workloads -n arc-astro
oc describe workload -n arc-astro <workload for stella-xl>
```

</details>

<details>
<summary>Solution</summary>

Kueue keeps the workload **pending** because it asks for 4 GPUs and the `arc-interactive` ClusterQueue only has a nominal quota of 2 and cannot borrow. The workload condition says it couldn't assign flavors because of insufficient quota for `nvidia.com/gpu`. Nothing is wrong with the model; it can never fit.

Fix: request what the queue can give (an 8B FP8 model fits on one GPU), or move the workload to a queue with more capacity. For this drill, just delete it:

```bash
oc delete inferenceservice stella-xl -n arc-astro
```

To see how a 4-GPU request could ever be admitted, compare `oc get clusterqueue arc-interactive -o yaml` with the batch queues: only a queue with enough nominal quota plus borrowing limit can admit it.

Lesson: when a pod sits in `SchedulingGated`, Kueue has not admitted it yet. Look at Kueue before Kubernetes.

</details>

## 🎫 Ticket 2: "The JobCast canary will not load"

> *From ops-user:* I created `jobcast-canary` to test a new model version. The pod restarts and the endpoint never becomes ready.

<details>
<summary>Hint</summary>

The pod exists, so admission and scheduling worked. Look at what happens before the model server starts.

```bash
oc get pods -n arc-ops -l serving.kserve.io/inferenceservice=jobcast-canary
oc logs -n arc-ops <pod> -c storage-initializer
```

</details>

<details>
<summary>Solution</summary>

The `storage-initializer` init container fails with `No model found in jobcast-v9`: `s3://jobcast-models/jobcast-v9` does not exist. The pipeline publishes to `jobcast/<version>`, not `jobcast-<version>`. Point the canary at a real version folder, here `jobcast/3`.

Fix the path, or better, deploy from the model registry so the path comes from a registered version:

```bash
oc patch inferenceservice jobcast-canary -n arc-ops --type merge -p \
  '{"spec":{"predictor":{"model":{"storage":{"path":"jobcast/3"}}}}}'
oc get pods -n arc-ops -l serving.kserve.io/inferenceservice=jobcast-canary -w
```

Lesson: "will not load" is usually storage: a wrong path, a missing version folder or bad credentials. The storage-initializer log says which.

</details>

## 🎫 Ticket 3: "Climate's GPU job is invisible to Kueue"

> *From the ARC operations lead:* Climate's `climate-render` job is running on a GPU, but `oc get workloads -n arc-climate` shows nothing and the Infrastructure page says Climate uses no GPU quota. Is it escaping our fair-share rules?

<details>
<summary>Hint</summary>

Is Kueue managing this job at all? Compare it with the jobs you submitted in Lab 3.2.

```bash
oc get workloads -n arc-climate
oc get job climate-render -n arc-climate -o jsonpath='{.metadata.labels}{"\n"}'
oc get pods -n arc-climate -l job-name=climate-render -o wide
```

</details>

<details>
<summary>Solution</summary>

The job has no `kueue.x-k8s.io/queue-name` label, so Kueue ignores it and it goes straight to the scheduler. The scheduler puts it on the GPU node, the only node with free GPUs: the `arc.ai/gpu` taint is `PreferNoSchedule`, so it steers pods away but does not block them. The job holds a GPU that no queue counts, and Kueue can never preempt it to give a borrowed GPU back.

The right fix is not to add a toleration by hand. Send the job through Kueue, whose `gpu-shared` flavor adds the toleration and counts the GPU against Climate's quota:

```bash
oc delete job climate-render -n arc-climate
sed 's/^  namespace: arc-climate$/  namespace: arc-climate\n  labels:\n    kueue.x-k8s.io\/queue-name: batch/' \
  assets/drills/drill-3-climate-render.yaml | oc apply -f-
oc get workloads -n arc-climate
```

Lesson: GPU work that bypasses Kueue also bypasses fair sharing. ARC could set `manageJobsWithoutQueueName` in the Kueue configuration so unlabelled jobs in managed projects are queued too.

</details>

## 🎫 Ticket 4: "Astronomy cannot call JobCast"

> *From astro-user:* We want to use JobCast to warn our users too. Calling `http://jobcast-predictor.arc-ops.svc.cluster.local:8080` from our workbench just times out.

Reproduce it from `arc-astro`:

```bash
oc run curl-test -n arc-astro --rm -i --restart=Never --image=registry.access.redhat.com/ubi9/ubi-minimal -- \
  curl -s --max-time 5 http://jobcast-predictor.arc-ops.svc.cluster.local:8080/v2/models/jobcast || echo "timed out"
```

<details>
<summary>Hint</summary>

The service works from inside `arc-ops`. What did you build on Day 2 to separate tenants?

</details>

<details>
<summary>Solution</summary>

This is the tenant isolation from Lab 3.1 working as designed: `arc-ops` only accepts traffic from its own namespace and from platform namespaces. It is a **policy decision**, not a bug. If ARC Operations agrees to share JobCast, open exactly that path: only `arc-astro`, only the JobCast pods, only the model port.

```bash
cat << 'EOF' | oc apply -f-
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: allow-astro-to-jobcast
  namespace: arc-ops
spec:
  podSelector:
    matchLabels:
      serving.kserve.io/inferenceservice: jobcast
  policyTypes: ["Ingress"]
  ingress:
    - from:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: arc-astro
      ports:
        - port: 8080
          protocol: TCP
EOF
```

Run the test again; it now returns the model metadata. In production ARC would also turn on token authentication on JobCast and give Astronomy a service-account token.

</details>

## 🎫 Ticket 5: "Stella Long crashes on start"

> *From astro-user:* We need 128k context for whole observation logs, so I deployed `stella-long` with a bigger context window. It crash-loops.

<details>
<summary>Hint</summary>

The pod schedules and the model downloads. Read the runtime log right before the crash.

```bash
oc logs -n arc-astro -l serving.kserve.io/inferenceservice=stella-long -c kserve-container --tail=40
```

</details>

<details>
<summary>Solution</summary>

vLLM refuses to start: with `--gpu-memory-utilization=0.50` there is not enough GPU memory left after the weights for a KV cache that can hold even one 131,072-token sequence. The log states the KV cache it needs (16 GiB) and the amount available (about 1.2 GiB), estimates the longest context that fits (about 9,900 tokens), and suggests lowering `max_model_len` or raising `gpu_memory_utilization`.

On a time-sliced GPU that Stella normally shares, raising memory is not an option. Choose a context length the memory can hold:

```bash
oc patch inferenceservice stella-long -n arc-astro --type json -p \
  '[{"op":"replace","path":"/spec/predictor/model/args","value":["--max-model-len=8192","--gpu-memory-utilization=0.50"]}]'
```

Lesson: context length costs GPU memory. Long-context serving needs dedicated GPUs (or MIG slices big enough), not a corner of a shared one.

</details>

## 🧹 Clean up

```bash
bash assets/drills/cleanup-all.sh
```

Keep the `allow-astro-to-jobcast` policy if your group decided to share JobCast; the cleanup script removes it.

## 🧪 Check your understanding

- Which rung of the ladder did each ticket stop at?
- Two of the five tickets were not bugs in the platform. Which, and how would you answer the user?

**Congratulations!** 🎉 The ticket queue is empty. Time to make Stella faster.
