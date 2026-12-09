# 🏋️ Ray and TrainJob

In this lab you run Climate's first distributed training job on the ARC AI Platform, first as a Kubeflow `TrainJob`, then on a Ray cluster, both admitted through Climate's fair-share `batch` queue.

> ⏱️ About 45 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 4, with the ARC queues from Lab 3.2

## 🧩 Install the JobSet Operator

Kubeflow Trainer v2 runs every `TrainJob` as a **JobSet**: a group of coordinated jobs that start together, find each other on the network and fail or succeed as one. The JobSet Operator provides that engine, and it is not installed with OpenShift AI, so install it first. Skip this step if `oc get pods -n openshift-jobset-operator` already shows a running `jobset-operator` pod.

1. Create the namespace, OperatorGroup and Subscription:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: v1
    kind: Namespace
    metadata:
      name: openshift-jobset-operator
      labels:
        openshift.io/cluster-monitoring: "true"
    ---
    apiVersion: operators.coreos.com/v1
    kind: OperatorGroup
    metadata:
      name: openshift-jobset-operator
      namespace: openshift-jobset-operator
    spec:
      targetNamespaces:
        - openshift-jobset-operator
    ---
    apiVersion: operators.coreos.com/v1alpha1
    kind: Subscription
    metadata:
      name: job-set
      namespace: openshift-jobset-operator
    spec:
      channel: stable-v1.0
      installPlanApproval: Automatic
      name: job-set
      source: redhat-operators
      sourceNamespace: openshift-marketplace
    EOF
    ```

2. Wait for the operator pod to be **Running**:

    ```bash
    oc get pods -n openshift-jobset-operator -w
    ```

3. Turn the operator on by creating its `JobSetOperator` resource:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: operator.openshift.io/v1
    kind: JobSetOperator
    metadata:
      name: cluster
    spec:
      logLevel: Normal
      managementState: Managed
      operatorLogLevel: Normal
    EOF
    ```

4. Confirm the JobSet API is available:

    ```bash
    oc api-resources | grep -i jobset
    ```

    ```text
    jobsets    jobset.x-k8s.io/v1alpha2    true    JobSet
    ```

?> If the `stable-v1.0` channel is not offered on your cluster, use the default: `oc get packagemanifest job-set -n openshift-marketplace -o jsonpath='{.status.defaultChannel}'`.

## ✅ Check the training runtimes

The `trainer` component you enabled on Day 1 installs ready-made runtimes:

```bash
oc get clustertrainingruntime
oc get clustertrainingruntime torch-distributed -o jsonpath='{.spec.template.spec.replicatedJobs[0].template.spec.template.spec.containers[0].image}{"\n"}'
```

## 🧠 Training script

Climate's real emulator is large. For the lab, a minimal DDP script on Fashion-MNIST shows the mechanics. Create it as a ConfigMap in `arc-climate`:

```bash
cat << 'EOF' | oc apply -n arc-climate -f-
apiVersion: v1
kind: ConfigMap
metadata:
  name: train-ddp
data:
  train.py: |
    import os
    import torch
    import torch.nn as nn
    import torch.distributed as dist
    from torch.utils.data import DataLoader
    from torch.utils.data.distributed import DistributedSampler
    from torch.nn.parallel import DistributedDataParallel as DDP
    from torchvision import datasets
    from torchvision.transforms import ToTensor

    def main():
        # NCCL refuses two ranks on the same physical GPU, which happens on a time-sliced node.
        backend = os.environ.get("DIST_BACKEND", "nccl" if torch.cuda.is_available() else "gloo")
        dist.init_process_group(backend=backend)
        local_rank = int(os.environ.get("LOCAL_RANK", "0"))
        device = torch.device("cuda", local_rank) if torch.cuda.is_available() else torch.device("cpu")
        if torch.cuda.is_available():
            torch.cuda.set_device(local_rank)

        data = datasets.FashionMNIST(root="/tmp/data", train=True, download=True, transform=ToTensor())
        sampler = DistributedSampler(data, num_replicas=dist.get_world_size(), rank=dist.get_rank(), shuffle=True)
        loader = DataLoader(data, batch_size=64, sampler=sampler)

        model = nn.Sequential(nn.Flatten(), nn.Linear(784, 512), nn.ReLU(), nn.Linear(512, 10)).to(device)
        model = DDP(model, device_ids=[local_rank] if torch.cuda.is_available() else None)
        opt = torch.optim.SGD(model.parameters(), lr=0.01)
        loss_fn = nn.CrossEntropyLoss()

        for epoch in range(30):  # about 3 minutes, long enough to watch preemption
            sampler.set_epoch(epoch)
            for x, y in loader:
                x, y = x.to(device), y.to(device)
                opt.zero_grad()
                loss = loss_fn(model(x), y)
                loss.backward()
                opt.step()
            if dist.get_rank() == 0:
                print(f"epoch {epoch} loss {loss.item():.4f} world_size {dist.get_world_size()}", flush=True)
        dist.destroy_process_group()

    if __name__ == "__main__":
        main()
EOF
```

## 🚀 Submit a TrainJob through Kueue

Two nodes with one GPU each. Climate's queue owns 1 GPU and may borrow 1, so this job fits only when Astronomy's or Operations' batch GPU is idle.

1. Submit it:

    ```bash
    cat << 'EOF' | oc apply -n arc-climate -f-
    apiVersion: trainer.kubeflow.org/v1alpha1
    kind: TrainJob
    metadata:
      name: climate-ddp
      labels:
        kueue.x-k8s.io/queue-name: batch
      annotations:
        trainer.opendatahub.io/progression-tracking: "true"
    spec:
      runtimeRef:
        name: torch-distributed
        kind: ClusterTrainingRuntime
      trainer:
        command: ["torchrun", "/workspace/train.py"]
        numNodes: 2
        env:
          - name: DIST_BACKEND
            value: gloo
        resourcesPerNode:
          requests: {cpu: "2", memory: 8Gi, nvidia.com/gpu: 1}
          limits:   {cpu: "2", memory: 8Gi, nvidia.com/gpu: 1}
      podTemplateOverrides:
        - targetJobs:
            - name: node
          spec:
            volumes:
              - name: script
                configMap:
                  name: train-ddp
            containers:
              - name: node
                volumeMounts:
                  - name: script
                    mountPath: /workspace
    EOF
    ```

?> `DIST_BACKEND=gloo` is there because on a single time-sliced GPU both ranks get the same physical GPU, and NCCL rejects duplicate GPUs. On a cluster with two or more physical GPUs, remove the variable so the job uses NCCL.

?> Kueue reads the queue name from the `kueue.x-k8s.io/queue-name` **label**. Older examples, including the source workshop, use an annotation, which current Kueue releases no longer read. If the job runs without a Kueue workload appearing, check that the label is on the `TrainJob` itself.

2. Kueue admits both nodes **as one unit** (gang admission), or neither:

    ```bash
    oc get workloads -n arc-climate
    oc get trainjob climate-ddp -n arc-climate
    oc get pods -n arc-climate -l jobset.sigs.k8s.io/jobset-name=climate-ddp -o wide
    ```

3. Follow rank 0's log. You should see `world_size 2`:

    ```bash
    oc logs -n arc-climate -f $(oc get pods -n arc-climate -l jobset.sigs.k8s.io/jobset-name=climate-ddp,batch.kubernetes.io/job-completion-index=0 -o name)
    ```

4. While it runs, Astronomy and Operations both claim their batch GPU with the job script from Lab 3.2. The cohort has 3 batch GPUs and Climate holds 2, so the second job needs the GPU Climate borrowed:

    ```bash
    /tmp/gpu-job.sh astro astro-reduce
    /tmp/gpu-job.sh ops ops-retrain
    oc get workloads -n arc-climate -w
    ```

    Kueue preempts the **whole** TrainJob, not just one node, and requeues it. Delete the two jobs (step 5) and watch it come back.

5. Clean up:

    ```bash
    oc delete jobs --all -n arc-astro
    oc delete jobs --all -n arc-ops
    oc delete trainjob climate-ddp -n arc-climate
    ```

## ☀️ Run distributed work on Ray

1. As `climate-user`, create a workbench in **ARC Climate research**: image *Jupyter | Data Science | CPU*, hardware profile *ARC CPU (standard)*.

2. In a new notebook, install the Ray client that matches the Ray version the CodeFlare SDK deploys, then restart the kernel (**Kernel** → **Restart Kernel**). The workbench image ships a slightly newer Ray without the client extra, and Ray refuses to connect across versions:

    ```python
    from codeflare_sdk.common.utils.constants import RAY_VERSION
    %pip install -q "ray[client]=={RAY_VERSION}"
    ```

3. Create a small Ray cluster with one GPU worker in Climate's `batch` queue. The CodeFlare SDK talks to the KubeRay operator:

    ```python
    from codeflare_sdk import Cluster, ClusterConfiguration, TokenAuthentication

    # Paste your token and API server from `oc whoami -t` and `oc whoami --show-server`.
    # skip_tls=True because the workshop cluster's API certificate is self-signed.
    auth = TokenAuthentication(token="<TOKEN>", server="<API_SERVER>", skip_tls=True)
    auth.login()

    cluster = Cluster(ClusterConfiguration(
        name="climate-ray",
        namespace="arc-climate",
        num_workers=1,
        head_cpu_requests=1, head_cpu_limits=2, head_memory_requests=4, head_memory_limits=6,
        worker_cpu_requests=2, worker_cpu_limits=2, worker_memory_requests=8, worker_memory_limits=8,
        worker_extended_resource_requests={"nvidia.com/gpu": 1},
        local_queue="batch",
    ))
    cluster.apply()
    # The dashboard check needs to read the cluster's HTTPRoute in redhat-ods-applications,
    # which researchers cannot do, so it would wait forever. The cluster itself is checked.
    cluster.wait_ready(dashboard_check=False)
    cluster.details()
    ```

    ?> In production, give the SDK the cluster's CA instead of skipping TLS verification: `TokenAuthentication(..., skip_tls=False, ca_cert_path="<path to the API server CA bundle>")`.

!> OpenShift AI 3.5 deprecated the older CodeFlare SDK parameters (`head_cpus`, `min_cpus`, `max_memory`, `num_gpus` and similar) in favour of the request and limit parameters used here. Notebooks written for 2.x need updating.

4. Run a GPU task on the cluster from the notebook:

    ```python
    import ray
    ray.init(address=cluster.cluster_uri())

    @ray.remote(num_gpus=1)
    def where_am_i():
        import socket, subprocess
        gpu = subprocess.run(["nvidia-smi", "-L"], capture_output=True, text=True).stdout.strip()
        return socket.gethostname(), gpu

    print(ray.get(where_am_i.remote()))
    ```

5. Open the Ray dashboard to see the task. It is served through the OpenShift AI dashboard's address: take the dashboard URL from your browser and add `/ray/arc-climate/climate-ray/`, for example `https://rh-ai.apps.<cluster domain>/ray/arc-climate/climate-ray/`.

6. Tear the cluster down so Climate's GPU goes back to the cohort:

    ```python
    ray.shutdown()
    cluster.down()
    ```

?> Recreating `climate-ray` later and `ray.init` times out? The SDK keeps the client certificates from the old cluster, and they do not match the new one. Delete them and run the cluster cell again: `!rm -rf ~/.local/share/codeflare/tls/climate-ray-arc-climate`.

## 🧪 Check your understanding

- Why does gang admission matter for distributed training on shared GPUs?
- When would Climate choose Ray over a `TrainJob`?

**Congratulations!** 🎉 Climate can train across GPUs on the platform, within its fair share. Their existing Slurm jobs already have a path too: you ran them with Slinky in Lab 9.1 on Day 1.
