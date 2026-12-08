# ⏱️ Share GPUs

ARC has more researchers than GPUs. Most notebooks and small inference services use a fraction of a GPU, so giving each one a whole device wastes money. In this lab you configure **time-slicing** so one physical GPU appears as several, and you learn when **MIG** is the better option.

> ⏱️ About 45 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 2.2 and the Platform Foundation Bootcamp, GPU as a Service

## ⚖️ Time-slicing or MIG?

| | Time-slicing | MIG (Multi-Instance GPU) |
| --- | --- | --- |
| How it works | Pods take turns on the whole GPU | GPU is partitioned in hardware into isolated instances |
| Memory isolation | None: pods share GPU memory | Yes: each instance has its own memory |
| Fault isolation | None | Yes |
| Supported GPUs | Any NVIDIA GPU | A100, A30, H100, H200 and newer data-centre GPUs |
| Best for | Notebooks, dev, bursty light inference | Multi-tenant production, predictable latency |

!> Time-slicing gives **no memory isolation**. One tenant's process can exhaust GPU memory and crash another tenant's process. ARC uses it only for development workloads; production tenants get whole GPUs or MIG slices.

## 🔪 Configure time-slicing

1. Look up the exact GPU product label on your node:

    ```bash
    export GPU_NODE=$(oc get nodes -l feature.node.kubernetes.io/pci-10de.present=true -o jsonpath='{.items[0].metadata.name}')
    export GPU_PRODUCT=$(oc get node $GPU_NODE -o jsonpath='{.metadata.labels.nvidia\.com/gpu\.product}')
    echo $GPU_PRODUCT
    ```

2. Create a device plugin configuration that turns each physical GPU into **4** logical GPUs:

    ```bash
    cat << EOF | oc apply -f-
    apiVersion: v1
    kind: ConfigMap
    metadata:
      name: device-plugin-config
      namespace: nvidia-gpu-operator
    data:
      ${GPU_PRODUCT}: |-
        version: v1
        sharing:
          timeSlicing:
            resources:
              - name: nvidia.com/gpu
                replicas: 4
    EOF
    ```

3. Point the `ClusterPolicy` at the configuration and keep GPU feature discovery enabled so labels stay accurate:

    ```bash
    oc patch clusterpolicy gpu-cluster-policy -n nvidia-gpu-operator --type json \
      --patch '[{"op": "replace", "path": "/spec/gfd/enabled", "value": true}]'
    oc patch clusterpolicy gpu-cluster-policy -n nvidia-gpu-operator --type merge \
      -p '{"spec": {"devicePlugin": {"config": {"name": "device-plugin-config"}}}}'
    ```

4. Tell the device plugin which configuration key applies to this node:

    ```bash
    oc label --overwrite node $GPU_NODE nvidia.com/device-plugin.config=${GPU_PRODUCT}
    ```

5. Wait for the device plugin to restart, then check capacity. Each physical GPU now counts as `4`, so a node with four GPUs reports `16`:

    ```bash
    oc get pods -n nvidia-gpu-operator -l app=nvidia-device-plugin-daemonset -w
    oc get node $GPU_NODE -o jsonpath='{.status.capacity.nvidia\.com/gpu}{"\n"}'
    ```

6. Notice the product label changed too. GPU feature discovery appends `-SHARED` so workloads can tell shared from dedicated GPUs:

    ```bash
    oc get node $GPU_NODE -o jsonpath='{.metadata.labels.nvidia\.com/gpu\.product}{"\n"}'
    oc get node $GPU_NODE -o jsonpath='{.metadata.labels.nvidia\.com/gpu\.replicas}{"\n"}'
    ```

## 🧪 Prove it: four pods per GPU

1. Start one pod per logical GPU. Each requests one GPU and keeps it busy:

    ```bash
    export TOTAL=$(oc get node $GPU_NODE -o jsonpath='{.status.capacity.nvidia\.com/gpu}')
    for i in $(seq 1 $TOTAL); do
    cat << EOF | oc apply -f-
    apiVersion: v1
    kind: Pod
    metadata:
      name: shared-gpu-$i
      namespace: default
      labels:
        app: shared-gpu
    spec:
      restartPolicy: Never
      containers:
      - name: cuda
        image: nvcr.io/nvidia/cuda:12.4.1-base-ubi9
        command: ["sh", "-c", "nvidia-smi -L; sleep 600"]
        resources:
          limits:
            nvidia.com/gpu: 1
    EOF
    done
    ```

2. All of them should be `Running` on the same node:

    ```bash
    oc get pods -n default -l app=shared-gpu -o wide
    ```

3. Count how many pods see each physical GPU. Every GPU UUID appears four times:

    ```bash
    for i in $(seq 1 $TOTAL); do oc logs shared-gpu-$i -n default; done | sort | uniq -c
    ```

4. Try one more pod. It stays `Pending` with `Insufficient nvidia.com/gpu` because all logical GPUs are taken:

    ```bash
    oc run shared-gpu-extra -n default --labels=app=shared-gpu --image=nvcr.io/nvidia/cuda:12.4.1-base-ubi9 --restart=Never \
      --overrides='{"spec":{"containers":[{"name":"c","image":"nvcr.io/nvidia/cuda:12.4.1-base-ubi9","command":["sleep","600"],"resources":{"limits":{"nvidia.com/gpu":1}}}]}}'
    oc describe pod shared-gpu-extra -n default | tail -5
    ```

5. Clean up:

    ```bash
    oc delete pod -n default -l app=shared-gpu
    ```

## 🧩 Optional: MIG on A100 and H100 nodes

Only do this section if your GPU supports MIG. Your instructor will tell you.

1. Use the `single` strategy, which exposes MIG instances as `nvidia.com/gpu`:

    ```bash
    oc patch clusterpolicy gpu-cluster-policy -n nvidia-gpu-operator --type merge \
      -p '{"spec": {"mig": {"strategy": "single"}}}'
    ```

2. Remove the time-slicing label, then apply one of NVIDIA's predefined MIG layouts, for example seven 1g.10gb instances on an 80 GB GPU:

    ```bash
    oc label node $GPU_NODE nvidia.com/device-plugin.config-
    oc label --overwrite node $GPU_NODE nvidia.com/mig.config=all-1g.10gb
    ```

3. The MIG manager drains GPU workloads, reconfigures the GPU and reports progress in a label:

    ```bash
    oc get node $GPU_NODE -o jsonpath='{.metadata.labels.nvidia\.com/mig\.config\.state}{"\n"}' -w
    ```

    When it shows `success`, capacity reflects the instances:

    ```bash
    oc get node $GPU_NODE -o jsonpath='{.status.capacity.nvidia\.com/gpu}{"\n"}'
    ```

?> With the `mixed` strategy each profile is a separate resource, such as `nvidia.com/mig-1g.10gb`. ARC would use `mixed` to offer different slice sizes to different tenants through different hardware profiles.

!> Return MIG nodes to the time-slicing configuration before the next lab: `oc label --overwrite node $GPU_NODE nvidia.com/mig.config=all-disabled`, then repeat step 4 of the time-slicing section.

## 🧪 Check your understanding

- A tenant complains their notebook crashed with a CUDA out-of-memory error, but they only use 2 GB. What is the likely cause on a time-sliced node?
- Which option would you choose for ARC's production LLM service, and why?

**Congratulations!** 🎉 One GPU now serves four developers. Next, make GPUs self-service and keep everything else off them.
