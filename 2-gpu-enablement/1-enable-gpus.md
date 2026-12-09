# 🏎️ Enable NVIDIA GPUs

In this lab you install the two operators that turn a GPU node into a schedulable resource, verify the full GPU stack and wire GPU metrics into the console.

> ⏱️ About 75 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 2.1

## 🔎 Node Feature Discovery

Node Feature Discovery (NFD) inspects each node's hardware and publishes it as node labels. The GPU operator relies on the PCI vendor label (`10de` is NVIDIA) to find GPU nodes.

1. Create the namespace, operator group and subscription:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: v1
    kind: Namespace
    metadata:
      name: openshift-nfd
      labels:
        openshift.io/cluster-monitoring: "true"
    ---
    apiVersion: operators.coreos.com/v1
    kind: OperatorGroup
    metadata:
      name: openshift-nfd
      namespace: openshift-nfd
    spec:
      targetNamespaces:
      - openshift-nfd
    ---
    apiVersion: operators.coreos.com/v1alpha1
    kind: Subscription
    metadata:
      name: nfd
      namespace: openshift-nfd
    spec:
      channel: stable
      installPlanApproval: Automatic
      name: nfd
      source: redhat-operators
      sourceNamespace: openshift-marketplace
    EOF
    ```

2. Wait for the operator:

    ```bash
    oc get pods -n openshift-nfd
    ```

    ```text
    NAME                                      READY   STATUS    RESTARTS   AGE
    nfd-controller-manager-7c64df65f4-5mmm6   1/1     Running   0          85s
    ```

3. Create a `NodeFeatureDiscovery` instance. This minimal configuration publishes PCI vendor labels for network, display and processing accelerator classes:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: nfd.openshift.io/v1
    kind: NodeFeatureDiscovery
    metadata:
      name: nfd-instance
      namespace: openshift-nfd
    spec:
      workerConfig:
        configData: |
          core:
            sleepInterval: 60s
          sources:
            pci:
              deviceClassWhitelist:
                - "0200"
                - "03"
                - "12"
              deviceLabelFields:
                - "vendor"
    EOF
    ```

4. After a minute, find your GPU node by its NVIDIA PCI label:

    ```bash
    oc get nodes -l feature.node.kubernetes.io/pci-10de.present=true
    ```

    Save the node name; you will use it all afternoon:

    ```bash
    export GPU_NODE=$(oc get nodes -l feature.node.kubernetes.io/pci-10de.present=true -o jsonpath='{.items[0].metadata.name}')
    echo $GPU_NODE
    ```

?> No node returned? Check the NFD worker logs with `oc logs -n openshift-nfd -l app=nfd-worker --tail=20`. On some cloud instances the label appears as `pci-0302_10de` instead; run `oc get node <NODE_NAME> --show-labels | tr ',' '\n' | grep 10de` to see what you have.

## 🟩 NVIDIA GPU operator

The GPU operator deploys everything a GPU node needs as containers: the driver, the container toolkit, the device plugin that advertises `nvidia.com/gpu`, GPU feature discovery and the DCGM metrics exporter.

1. Create the namespace and operator group:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: v1
    kind: Namespace
    metadata:
      name: nvidia-gpu-operator
      labels:
        openshift.io/cluster-monitoring: "true"
    ---
    apiVersion: operators.coreos.com/v1
    kind: OperatorGroup
    metadata:
      name: nvidia-gpu-operator-group
      namespace: nvidia-gpu-operator
    spec:
      targetNamespaces:
      - nvidia-gpu-operator
    EOF
    ```

2. Subscribe to the operator's current default channel:

    ```bash
    CHANNEL=$(oc get packagemanifest gpu-operator-certified -n openshift-marketplace -o jsonpath='{.status.defaultChannel}')
    STARTING_CSV=$(oc get packagemanifests/gpu-operator-certified -n openshift-marketplace -ojson | jq -r '.status.channels[] | select(.name == "'$CHANNEL'") | .currentCSV')
    echo "channel=$CHANNEL csv=$STARTING_CSV"

    cat << EOF | oc apply -f-
    apiVersion: operators.coreos.com/v1alpha1
    kind: Subscription
    metadata:
      name: gpu-operator-certified
      namespace: nvidia-gpu-operator
    spec:
      channel: $CHANNEL
      installPlanApproval: Automatic
      name: gpu-operator-certified
      source: certified-operators
      sourceNamespace: openshift-marketplace
      startingCSV: $STARTING_CSV
    EOF
    ```

3. Wait for the operator pod:

    ```bash
    oc get pods -n nvidia-gpu-operator
    ```

4. Create a `ClusterPolicy` from the default example shipped in the operator's CSV:

    ```bash
    oc get csv -n nvidia-gpu-operator $STARTING_CSV -o jsonpath='{.metadata.annotations.alm-examples}' | jq '.[0]' > /tmp/clusterpolicy.json
    oc apply -f /tmp/clusterpolicy.json
    ```

?> The default policy picks the right driver for your OpenShift version. If ARC must pin a specific driver, set `repository`, `image` and `version` under `spec.driver` in `/tmp/clusterpolicy.json` before applying it.

5. Watch the GPU stack roll out. The driver container compiles or loads the kernel module, so this takes 5 to 10 minutes:

    ```bash
    oc get pods -n nvidia-gpu-operator -o wide -w
    ```

    When it is healthy you see pods like these, all `Running` or `Completed`:

    ```text
    gpu-feature-discovery-xxxxx                  1/1   Running
    nvidia-container-toolkit-daemonset-xxxxx     1/1   Running
    nvidia-cuda-validator-xxxxx                  0/1   Completed
    nvidia-dcgm-exporter-xxxxx                   1/1   Running
    nvidia-dcgm-xxxxx                            1/1   Running
    nvidia-device-plugin-daemonset-xxxxx         1/1   Running
    nvidia-driver-daemonset-xxxxx                2/2   Running
    nvidia-operator-validator-xxxxx              1/1   Running
    ```

6. Confirm the node now advertises GPUs:

    ```bash
    oc get node $GPU_NODE -o jsonpath='{.status.capacity.nvidia\.com/gpu}{"\n"}'
    oc get node $GPU_NODE --show-labels | tr ',' '\n' | grep nvidia.com/gpu
    ```

    Note the `nvidia.com/gpu.product` value (for example `NVIDIA-L4` or `NVIDIA-A10G`). You need it in the next lab.

7. Run `nvidia-smi` inside the driver pod to see the hardware the way a sysadmin would:

    ```bash
    DRIVER_POD=$(oc get pods -n nvidia-gpu-operator -l app.kubernetes.io/component=nvidia-driver -o jsonpath='{.items[0].metadata.name}')
    oc exec -n nvidia-gpu-operator $DRIVER_POD -c nvidia-driver-ctr -- nvidia-smi
    ```

## 🧪 Smoke test: run a GPU pod

Prove that an ordinary pod can get a GPU.

```bash
cat << 'EOF' | oc apply -f-
apiVersion: v1
kind: Pod
metadata:
  name: gpu-smoke-test
  namespace: default
spec:
  restartPolicy: Never
  containers:
  - name: cuda
    image: nvcr.io/nvidia/cuda:12.4.1-base-ubi9
    command: ["nvidia-smi"]
    resources:
      limits:
        nvidia.com/gpu: 1
EOF
```

```bash
oc logs -f gpu-smoke-test -n default
oc delete pod gpu-smoke-test -n default
```

## 📊 Monitor GPUs

The DCGM exporter already publishes GPU metrics to cluster monitoring. Add NVIDIA's dashboard to the console so ARC's operations team can see utilisation at a glance.

1. Download the dashboard and publish it as a console dashboard:

    ```bash
    curl -LfO https://github.com/NVIDIA/dcgm-exporter/raw/main/grafana/dcgm-exporter-dashboard.json
    oc create configmap nvidia-dcgm-exporter-dashboard -n openshift-config-managed --from-file=dcgm-exporter-dashboard.json
    # This shows the dashboards for administrators
    oc label configmap nvidia-dcgm-exporter-dashboard -n openshift-config-managed "console.openshift.io/dashboard=true"
    # This shows the dashboards for users
    oc label configmap nvidia-dcgm-exporter-dashboard -n openshift-config-managed "console.openshift.io/odc-dashboard=true"
    ```

2. In the console, go to **Observe** → **Dashboards** and open **NVIDIA DCGM Exporter Dashboard**.

3. Go to **Observe** → **Metrics** and query GPU utilisation directly:

    ```text
    DCGM_FI_DEV_GPU_UTIL_RATIO
    ```

    The value runs from 0 to 1. Try `DCGM_FI_DEV_FB_USED_BYTES` (GPU memory in use) and `DCGM_FI_DEV_BOARD_POWER_WATTS` too.

?> OpenShift AI 3.5 adds an **Infrastructure** page to the dashboard that shows accelerator health, utilisation and Kueue cohort usage from these same DCGM metrics. It needs Kueue, so you will open it in Module 3.

## 🧪 Check your understanding

- Which component advertises `nvidia.com/gpu` to the Kubernetes scheduler?
- The driver pod is stuck in `Init`. Which pod's logs do you read first, and why?

**Congratulations!** 🎉 ARC's GPU node is live and monitored. Next, make one GPU go further.
