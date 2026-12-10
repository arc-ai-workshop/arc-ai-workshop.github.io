# ⚖️ Fair-Share GPUs with Kueue

ARC's cluster has 4 logical GPUs after time-slicing and three hungry tenants. Static quotas waste GPUs when a team is idle; no quotas lets one team take everything. In this lab you use the **Red Hat build of Kueue** to give each tenant a guaranteed share, let idle GPUs be borrowed, and take them back by preemption when the owner needs them.

> ⏱️ About 60 minutes · Adapted from the Platform Foundation Bootcamp (Kueue setup, GPU pricing tiers, fair sharing and preemption) and the OpenShift AI Infrastructure Workshop, updated for OpenShift AI 3.5

## 🧠 How ARC's queues fit together

```text
   arc-ops / arc-astro / arc-climate projects (kueue.openshift.io/managed=true)
        │ LocalQueue "interactive"            │ LocalQueue "batch"
        ▼                                     ▼
   ClusterQueue arc-interactive        ClusterQueues ops-batch · astro-batch · climate-batch
   (workbenches and model serving,     in cohort "arc-research"
    never preempted, 2 GPUs)           (1 GPU nominal each, may borrow idle GPUs,
                                        owners reclaim by preemption)
        └──────────── ResourceFlavor gpu-shared (GPU nodes, adds toleration) ────────────┘
```

Workbenches are not suspendable, so OpenShift AI requires them to use a queue backed by a **non-preemptive** ClusterQueue. Batch work (jobs, Ray clusters, training) goes through the preemptible `batch` queues.

## 📦 Install the Red Hat build of Kueue

1. In the OpenShift console, go to **Ecosystem** → **Software Catalog**, search for **Red Hat build of Kueue** and install it with update channel **stable-v1.5** and the default namespace `openshift-kueue-operator`.

    Prefer the command line? This does the same:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: v1
    kind: Namespace
    metadata:
      name: openshift-kueue-operator
      labels:
        openshift.io/cluster-monitoring: "true"
    ---
    apiVersion: operators.coreos.com/v1
    kind: OperatorGroup
    metadata:
      name: openshift-kueue-operator
      namespace: openshift-kueue-operator
    spec: {}
    ---
    apiVersion: operators.coreos.com/v1alpha1
    kind: Subscription
    metadata:
      name: kueue-operator
      namespace: openshift-kueue-operator
    spec:
      channel: stable-v1.5
      installPlanApproval: Automatic
      name: kueue-operator
      source: redhat-operators
      sourceNamespace: openshift-marketplace
    EOF
    ```

2. Wait for the operator:

    ```bash
    oc get pods -n openshift-kueue-operator
    ```

3. The DSC already has `kueue: Unmanaged`, so OpenShift AI now detects the operator and creates a default `Kueue` resource if none exists. Check it:

    ```bash
    oc get kueues.kueue.openshift.io
    oc get kueues.kueue.openshift.io cluster -o yaml | grep -A12 'integrations:'
    ```

4. Make sure the integrations ARC needs are enabled: batch jobs, Ray, Kubeflow Trainer jobs, workbenches and pods. If `BatchJob` or `RayCluster` is missing from `frameworks`, add it:

    ```bash
    oc patch kueues.kueue.openshift.io cluster --type merge -p '{"spec":{"config":{"integrations":{"frameworks":["BatchJob","Pod","RayJob","RayCluster","JobSet","PyTorchJob","TrainJob"]}}}}'
    ```

?> The exact list of framework names supported depends on the Kueue operator version. `oc explain kueues.kueue.openshift.io.spec.config.integrations.frameworks` shows the allowed values on your cluster.

5. Turn on Kueue features in the OpenShift AI dashboard:

    ```bash
    oc patch OdhDashboardConfig odh-dashboard-config -n redhat-ods-applications --type merge \
      -p '{"spec":{"dashboardConfig":{"disableKueue":false}}}'
    ```

6. Confirm the DSC now reports Kueue as ready:

    ```bash
    oc get datasciencecluster default-dsc -o jsonpath='{range .status.conditions[?(@.type=="KueueReady")]}{.status}{" "}{.message}{"\n"}{end}'
    ```

## 🏷️ Put the tenants under Kueue

Label each tenant project. From now on, a validating webhook rejects workbenches, inference services, Ray clusters and training jobs in these projects unless they name a queue:

```bash
for t in ops astro climate; do
  oc label namespace arc-$t kueue.openshift.io/managed=true --overwrite
done
```

## 🍦 Resource flavor

A `ResourceFlavor` describes a kind of node. Kueue injects its node labels and tolerations into admitted pods, so workloads land on GPU nodes without carrying tolerations themselves.

```bash
cat << 'EOF' | oc apply -f-
apiVersion: kueue.x-k8s.io/v1beta2
kind: ResourceFlavor
metadata:
  name: gpu-shared
spec:
  nodeLabels:
    nvidia.com/gpu.present: "true"
  tolerations:
    - key: arc.ai/gpu
      operator: Exists
      effect: PreferNoSchedule
---
apiVersion: kueue.x-k8s.io/v1beta2
kind: ResourceFlavor
metadata:
  name: default-flavor
EOF
```

## 🧮 Cluster queues

1. Create the non-preemptive interactive queue shared by all tenants:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: kueue.x-k8s.io/v1beta2
    kind: ClusterQueue
    metadata:
      name: arc-interactive
    spec:
      namespaceSelector:
        matchLabels:
          kueue.openshift.io/managed: "true"
      queueingStrategy: BestEffortFIFO
      preemption:
        withinClusterQueue: Never
        reclaimWithinCohort: Never
      resourceGroups:
        - coveredResources: ["cpu", "memory", "nvidia.com/gpu"]
          flavors:
            - name: default-flavor
              resources:
                - name: cpu
                  nominalQuota: 32
                - name: memory
                  nominalQuota: 128Gi
                - name: nvidia.com/gpu
                  nominalQuota: 0
            - name: gpu-shared
              resources:
                - name: cpu
                  nominalQuota: 24
                - name: memory
                  nominalQuota: 96Gi
                - name: nvidia.com/gpu
                  nominalQuota: 2
    EOF
    ```

    Kueue tries flavors in order. CPU-only workloads fit `default-flavor` and run on ordinary workers; anything that asks for a GPU does not fit there (GPU quota 0) and gets `gpu-shared`, which steers it to the GPU node.

2. Create one batch queue per tenant in the `arc-research` cohort. Each owns 1 GPU, may borrow up to 1 more when others are idle, and reclaims its own share by preempting borrowers:

    ```bash
    for t in ops astro climate; do
    cat << EOF | oc apply -f-
    apiVersion: kueue.x-k8s.io/v1beta2
    kind: ClusterQueue
    metadata:
      name: $t-batch
    spec:
      cohortName: arc-research
      namespaceSelector:
        matchLabels:
          kubernetes.io/metadata.name: arc-$t
      queueingStrategy: BestEffortFIFO
      preemption:
        reclaimWithinCohort: Any
        withinClusterQueue: LowerPriority
      resourceGroups:
        - coveredResources: ["cpu", "memory", "nvidia.com/gpu"]
          flavors:
            - name: default-flavor
              resources:
                - name: cpu
                  nominalQuota: 8
                - name: memory
                  nominalQuota: 32Gi
                - name: nvidia.com/gpu
                  nominalQuota: 0
            - name: gpu-shared
              resources:
                - name: cpu
                  nominalQuota: 8
                - name: memory
                  nominalQuota: 32Gi
                - name: nvidia.com/gpu
                  nominalQuota: 1
                  borrowingLimit: 1
    EOF
    done
    ```

?> Three batch queues with 1 GPU each plus 2 interactive GPUs is 5, one more than the 4 logical GPUs on a single time-sliced node. Kueue admits against quota, not physical capacity, so the cohort can over-commit. That is deliberate here: it lets you see a borrowed GPU being reclaimed. In production, keep nominal quotas within real capacity.

?> This workshop uses the Kueue `v1beta2` API, the current version in the Red Hat build of Kueue. `v1beta1` is deprecated. If you adapt older examples, note that the cluster queue's `cohort` field is now `cohortName`.

3. Check the queues:

    ```bash
    oc get clusterqueues
    ```

## 🎟️ Local queues

Every tenant gets two local queues with the **same names**, so one global hardware profile works in every project:

```bash
for t in ops astro climate; do
cat << EOF | oc apply -f-
apiVersion: kueue.x-k8s.io/v1beta2
kind: LocalQueue
metadata:
  name: interactive
  namespace: arc-$t
spec:
  clusterQueue: arc-interactive
---
apiVersion: kueue.x-k8s.io/v1beta2
kind: LocalQueue
metadata:
  name: batch
  namespace: arc-$t
spec:
  clusterQueue: $t-batch
EOF
done
oc get localqueues -A
```

## 🎛️ Connect hardware profiles to queues

Under Kueue, a hardware profile points to a local queue instead of carrying node selectors and tolerations. Switch ARC's GPU profile, and add a batch profile for jobs:

```bash
cat << 'EOF' | oc apply -f-
apiVersion: infrastructure.opendatahub.io/v1
kind: HardwareProfile
metadata:
  name: arc-gpu-shared
  namespace: redhat-ods-applications
  annotations:
    opendatahub.io/display-name: "ARC GPU (shared, dev)"
    opendatahub.io/description: "1 time-sliced GPU via the interactive queue. For notebooks and model serving."
    opendatahub.io/dashboard-feature-visibility: '["workbench","model-serving"]'
    opendatahub.io/disabled: "false"
    opendatahub.io/managed: "false"
  labels:
    app.opendatahub.io/hardwareprofile: "true"
spec:
  identifiers:
    - {displayName: CPU, identifier: cpu, resourceType: CPU, minCount: 2, defaultCount: 2, maxCount: 4}
    - {displayName: Memory, identifier: memory, resourceType: Memory, minCount: 8Gi, defaultCount: 8Gi, maxCount: 16Gi}
    - {displayName: GPU, identifier: nvidia.com/gpu, resourceType: Accelerator, minCount: 1, defaultCount: 1, maxCount: 1}
  scheduling:
    type: Queue
    kueue:
      localQueueName: interactive
---
apiVersion: infrastructure.opendatahub.io/v1
kind: HardwareProfile
metadata:
  name: arc-gpu-batch
  namespace: redhat-ods-applications
  annotations:
    opendatahub.io/display-name: "ARC GPU (batch)"
    opendatahub.io/description: "1-2 GPUs via the team's fair-share batch queue. May be preempted when borrowing."
    opendatahub.io/dashboard-feature-visibility: '["workbench","model-serving","pipelines"]'
    opendatahub.io/disabled: "false"
    opendatahub.io/managed: "false"
  labels:
    app.opendatahub.io/hardwareprofile: "true"
spec:
  identifiers:
    - {displayName: CPU, identifier: cpu, resourceType: CPU, minCount: 2, defaultCount: 4, maxCount: 8}
    - {displayName: Memory, identifier: memory, resourceType: Memory, minCount: 8Gi, defaultCount: 16Gi, maxCount: 32Gi}
    - {displayName: GPU, identifier: nvidia.com/gpu, resourceType: Accelerator, minCount: 1, defaultCount: 1, maxCount: 2}
  scheduling:
    type: Queue
    kueue:
      localQueueName: batch
EOF
```

The CPU-only profile also needs a queue now that tenants are Kueue-managed. Point it at `interactive`:

```bash
oc patch hardwareprofile arc-cpu-standard -n redhat-ods-applications --type merge \
  -p '{"spec":{"scheduling":{"type":"Queue","kueue":{"localQueueName":"interactive"}}}}'
```

## 🧪 Watch fair sharing and preemption

You play two tenants competing for GPUs with simple batch jobs.

1. Create a reusable job template. Each job asks for 1 GPU and runs for 10 minutes:

    ```bash
    cat > /tmp/gpu-job.sh << 'SCRIPT'
    #!/bin/bash
    # usage: gpu-job.sh <tenant> <name>
    cat << EOF | oc create -f-
    apiVersion: batch/v1
    kind: Job
    metadata:
      generateName: $2-
      namespace: arc-$1
      labels:
        kueue.x-k8s.io/queue-name: batch
    spec:
      suspend: true
      template:
        spec:
          restartPolicy: Never
          containers:
          - name: work
            image: nvcr.io/nvidia/cuda:12.4.1-base-ubi9
            command: ["sh", "-c", "nvidia-smi -L; sleep 600"]
            resources:
              requests: {cpu: "1", memory: 1Gi, nvidia.com/gpu: 1}
              limits: {cpu: "1", memory: 1Gi, nvidia.com/gpu: 1}
    EOF
    SCRIPT
    chmod +x /tmp/gpu-job.sh
    ```

2. **Climate goes first** and submits two jobs. Climate owns 1 GPU; the second job borrows an idle GPU from the cohort (Astronomy and Ops are not using theirs):

    ```bash
    /tmp/gpu-job.sh climate climate-train
    /tmp/gpu-job.sh climate climate-train
    oc get workloads -n arc-climate
    oc get clusterqueue climate-batch -o jsonpath='{.status.flavorsUsage}{"\n"}' | jq .
    ```

    Both workloads are `Admitted`. The cluster queue shows borrowing.

3. **Astronomy and Ops now need their GPUs** and submit one job each. The cohort has 3 GPUs in total (1 per tenant), and Climate holds 2 of them:

    ```bash
    /tmp/gpu-job.sh astro astro-reduce
    /tmp/gpu-job.sh ops ops-retrain
    oc get workloads -A | grep -E 'astro|ops'
    ```

    The first job fits in the GPU nobody had borrowed. The second needs the GPU Climate borrowed.

4. Kueue reclaims the nominal share by evicting the Climate job that was borrowing it:

    ```bash
    oc get workloads -n arc-climate
    oc get events -n arc-climate --field-selector reason=Preempted
    ```

    One Climate workload is now `Pending` again (requeued). It is admitted automatically when a GPU frees up.

5. Look at the same picture in the dashboard. As `cluster-admin`, open the OpenShift AI dashboard and find the new **Infrastructure** page under **Settings** (3.5). It shows accelerator health, utilisation and cohort usage from DCGM and Kueue.

6. Clean up the jobs:

    ```bash
    oc delete jobs --all -n arc-climate
    oc delete jobs --all -n arc-astro
    oc delete jobs --all -n arc-ops
    ```

## 🧪 Check your understanding

- Why must workbenches use a non-preemptive ClusterQueue?
- Climate's job was preempted. What happens to it next, and what would you change to stop Climate from borrowing at all?

**Congratulations!** 🎉 ARC's GPUs are shared fairly: guaranteed shares, borrowing when idle, and reclaim on demand. After lunch the tenants start building.
