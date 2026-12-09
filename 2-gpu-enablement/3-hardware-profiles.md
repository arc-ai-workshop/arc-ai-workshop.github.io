# 🎛️ Hardware Profiles

Researchers should never write a toleration or a resource limit by hand. In this lab you reserve GPU nodes for AI workloads with a taint, then publish **hardware profiles** that researchers pick from a dropdown in the dashboard.

> ⏱️ About 45 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 2.2

## 🚧 Reserve GPU nodes for AI workloads

1. Taint the GPU node so that pods without a matching toleration go to other nodes:

    ```bash
    export GPU_NODE=$(oc get nodes -l feature.node.kubernetes.io/pci-10de.present=true -o jsonpath='{.items[0].metadata.name}')
    oc adm taint node $GPU_NODE arc.ai/gpu=true:PreferNoSchedule --overwrite
    ```

    ?> Why `PreferNoSchedule` and not `NoSchedule`? In this workshop the GPU node is also the cluster's only control-plane node, and OpenShift's own control-plane pods (OAuth, the software catalog) must keep running there. `PreferNoSchedule` keeps ordinary pods away while there is room elsewhere, without blocking the platform. On a cluster with dedicated GPU workers, ARC would use `NoSchedule`.

2. The NVIDIA daemonsets must still run on the node. Add a matching toleration to the `ClusterPolicy`:

    ```bash
    oc patch clusterpolicy gpu-cluster-policy -n nvidia-gpu-operator --type merge -p '
    {
      "spec": {
        "daemonsets": {
          "tolerations": [
            {"key": "arc.ai/gpu", "operator": "Exists", "effect": "PreferNoSchedule"}
          ]
        }
      }
    }'
    ```

3. Watch the GPU stack reconcile. The operator restarts the driver and cordons the node for a few minutes while it does (the console may briefly log you out, because the node also runs the control plane). Every pod should return to `Running` on the tainted node:

    ```bash
    oc get pods -n nvidia-gpu-operator -o wide
    ```

!> Patch the `ClusterPolicy` straight after tainting. With a `NoSchedule` taint, NVIDIA pods that restart before they have the toleration stay `Pending` and the GPU disappears from the node's capacity.

4. Prove the taint works. This plain pod has no toleration and lands on a non-GPU node:

    ```bash
    oc run taint-check -n default --image=registry.access.redhat.com/ubi9/ubi-minimal --restart=Never -- sleep 60
    oc get pod taint-check -n default -o wide
    oc delete pod taint-check -n default
    ```

## 🧾 Publish ARC's hardware profiles

A hardware profile bundles resource identifiers (CPU, memory, GPU) with default, minimum and maximum values, plus scheduling rules. Profiles in `redhat-ods-applications` are global; profiles in a project are visible only there.

1. Create a **shared GPU** profile for development (one time-sliced GPU):

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: infrastructure.opendatahub.io/v1
    kind: HardwareProfile
    metadata:
      name: arc-gpu-shared
      namespace: redhat-ods-applications
      annotations:
        opendatahub.io/display-name: "ARC GPU (shared, dev)"
        opendatahub.io/description: "1 time-sliced GPU, 2-4 CPUs, 8-16 GiB. For notebooks and experiments."
        opendatahub.io/dashboard-feature-visibility: '["workbench","model-serving"]'
        opendatahub.io/disabled: "false"
        opendatahub.io/managed: "false"
      labels:
        app.opendatahub.io/hardwareprofile: "true"
    spec:
      identifiers:
        - displayName: CPU
          identifier: cpu
          resourceType: CPU
          minCount: 2
          defaultCount: 2
          maxCount: 4
        - displayName: Memory
          identifier: memory
          resourceType: Memory
          minCount: 8Gi
          defaultCount: 8Gi
          maxCount: 16Gi
        - displayName: GPU
          identifier: nvidia.com/gpu
          resourceType: Accelerator
          minCount: 1
          defaultCount: 1
          maxCount: 1
      scheduling:
        type: Node
        node:
          nodeSelector:
            nvidia.com/gpu.present: "true"
          tolerations:
            - key: arc.ai/gpu
              operator: Exists
              effect: PreferNoSchedule
    EOF
    ```

2. Create a **CPU-only** profile that ARC makes the default for notebooks, so GPUs are only used on purpose:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: infrastructure.opendatahub.io/v1
    kind: HardwareProfile
    metadata:
      name: arc-cpu-standard
      namespace: redhat-ods-applications
      annotations:
        opendatahub.io/display-name: "ARC CPU (standard)"
        opendatahub.io/description: "2-4 CPUs, 4-8 GiB. Default for notebooks and pipelines."
        opendatahub.io/dashboard-feature-visibility: '["workbench","model-serving","pipelines"]'
        opendatahub.io/disabled: "false"
        opendatahub.io/managed: "false"
      labels:
        app.opendatahub.io/hardwareprofile: "true"
    spec:
      identifiers:
        - displayName: CPU
          identifier: cpu
          resourceType: CPU
          minCount: 2
          defaultCount: 2
          maxCount: 4
        - displayName: Memory
          identifier: memory
          resourceType: Memory
          minCount: 4Gi
          defaultCount: 4Gi
          maxCount: 8Gi
    EOF
    ```

3. Disable the built-in default profile so every workload uses an ARC profile:

    ```bash
    oc annotate hardwareprofile default-profile -n redhat-ods-applications opendatahub.io/disabled=true --overwrite
    ```

4. Check the result in the dashboard: **Settings** → **Hardware profiles**. Both ARC profiles are enabled and the default is disabled.

?> In Module 3 you will switch the GPU profile from `type: Node` to `type: Queue`, so Kueue decides where and when GPU workloads run. When Kueue manages a project, a profile must name a LocalQueue and cannot carry node selectors or tolerations of its own.

## 🧪 Test as a researcher

1. In the dashboard, go to **Projects** → **Create project** and name it `gpu-test`.

2. Create a workbench:
    - **Name:** `gpu-check`
    - **Image:** *PyTorch* (CUDA)
    - **Hardware profile:** *ARC GPU (shared, dev)*
    - Leave storage at the default.

3. When the workbench is `Running`, open it, start a **Terminal** in JupyterLab and run:

    ```bash
    nvidia-smi
    python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"
    ```

4. From your admin terminal, confirm where the pod landed and what it requested. The toleration and GPU limit came from the profile, not from the researcher:

    ```bash
    oc get pods -n gpu-test -o wide
    oc get pod -n gpu-test -l app=gpu-check -o jsonpath='{.items[0].spec.tolerations}{"\n"}{.items[0].spec.containers[0].resources}{"\n"}'
    ```

5. Stop the workbench in the dashboard and delete the `gpu-test` project.

## 🧪 Check your understanding

- Why does ARC make the CPU profile the default rather than the GPU one?
- What would happen to the workbench if you removed the toleration from the profile but kept the taint on the node?

**Congratulations!** 🎉 ARC has a platform, GPUs, sharing and self-service profiles. One more lab today: the Climate group's Slurm jobs, in [Module 9: Slurm on OpenShift with Slinky](9-stretch-slinky/README.md).
