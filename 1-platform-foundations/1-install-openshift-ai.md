# 🧱 Install OpenShift AI 3.5

In this lab you install the OpenShift AI operator, verify the platform foundation and switch on the components ARC needs. By the end, the ARC AI Platform dashboard is live.

> ⏱️ About 60 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 1

## ✅ Check the prerequisites

1. Log in to the [OpenShift web console](https://console-openshift-console.<CLUSTER_DOMAIN>) as a `cluster-admin` user.

2. Open the web terminal (the `>_` icon at the top right; the first start takes a minute) and confirm the OpenShift version. No `>_` icon? Tell your instructor: the Web Terminal operator is missing on your cluster. OpenShift AI 3.x needs **4.19.9 or later**:

    ```bash
    oc version
    ```

3. Confirm that your cluster has at least one GPU worker. You will enable the GPU in Module 2; for now just note its name:

    ```bash
    oc get nodes -o custom-columns=NAME:.metadata.name,INSTANCE:.metadata.labels.'node\.kubernetes\.io/instance-type'
    ```

?> OpenShift AI 3.x replaced per-workbench routes with the Kubernetes **Gateway API** and needs a few platform services. If the operator reports a missing dependency during install, check the instructor environment notes; your cluster should already meet them.

## 🧩 Install the Red Hat OpenShift AI operator

The operator is the control plane for every AI service on the cluster.

1. In the console, go to **Ecosystem** → **Software Catalog** (older consoles: **Operators** → **OperatorHub**).

2. Search for **Red Hat OpenShift AI** and open the tile.

3. Click **Install** and set:
    - **Update channel:** `stable-3.x` (tracks the latest 3.x release, currently 3.5). `stable-3.5` and `eus-3.5` are also valid if ARC wants to pin.
    - **Installation mode:** All namespaces on the cluster
    - **Installed Namespace:** Operator recommended namespace, `redhat-ods-operator`
    - **Update approval:** Automatic

4. Click **Install** and wait for the status **Succeeded**.

5. Verify the operator pods from the terminal:

    ```bash
    oc get pods -n redhat-ods-operator
    ```

    ```text
    NAME                              READY   STATUS    RESTARTS   AGE
    rhods-operator-8687948655-dntbt   1/1     Running   0          2m
    rhods-operator-8687948655-lxbzq   1/1     Running   0          2m
    rhods-operator-8687948655-xhjvz   1/1     Running   0          2m
    ```

6. Check which version you got:

    ```bash
    oc get csv -n redhat-ods-operator | grep rhods
    ```

## 🏗️ Verify the platform foundation (DSCInitialization)

The operator creates a `DSCInitialization` called `default-dsci` automatically. It must be `Ready` before any component deploys.

1. In the console, go to **Ecosystem** → **Installed Operators** → **Red Hat OpenShift AI** → **DSC Initialization** and open `default-dsci`.

2. On the **YAML** tab, confirm these settings:

    ```yaml
    spec:
      applicationsNamespace: redhat-ods-applications
      monitoring:
        managementState: Managed
        namespace: redhat-ods-monitoring
      trustedCABundle:
        managementState: Managed
    ```

3. Check the phase from the terminal:

    ```bash
    oc get dscinitialization default-dsci -o jsonpath='{.status.phase}{"\n"}'
    ```

    It should print `Ready`.

## 🎚️ Create ARC's DataScienceCluster

ARC needs most of the platform over the three days. Rather than switching components on one by one later, you create the full `DataScienceCluster` now, with two deliberate exceptions:

- **Kueue** is set to `Unmanaged`. In 3.x the embedded Kueue was removed; you will install the **Red Hat build of Kueue** operator in Module 3 and OpenShift AI will integrate with it.
- **trainingoperator** (Kubeflow Training Operator v1) stays `Removed`. It is deprecated; ARC uses **Kubeflow Trainer v2** (`trainer`) instead.

1. Go to the **Data Science Cluster** tab and click **Create DataScienceCluster**, then switch to **YAML view**.

2. Replace the content with:

    ```yaml
    kind: DataScienceCluster
    apiVersion: datasciencecluster.opendatahub.io/v2
    metadata:
      name: default-dsc
      labels:
        app.kubernetes.io/name: datasciencecluster
    spec:
      components:
        dashboard:
          managementState: Managed
        workbenches:
          managementState: Managed
        aipipelines:
          managementState: Managed
        kserve:
          managementState: Managed
        modelregistry:
          managementState: Managed
        trustyai:
          managementState: Managed
        mlflowoperator:
          managementState: Managed
        ray:
          managementState: Managed
        trainer:
          managementState: Managed
        kueue:
          managementState: Unmanaged
        trainingoperator:
          managementState: Removed
        feastoperator:
          managementState: Removed
        llamastackoperator:
          managementState: Removed
        sparkoperator:
          managementState: Removed
    ```

3. Click **Create**. Reconciliation takes several minutes.

!> The exact list of component names can change between minor releases. If the console rejects a field, run `oc explain datasciencecluster.spec.components` and remove or rename that entry.

4. Watch the phase. It stays `Not Ready` for now, because two components wait for operators you install later (see the note below):

    ```bash
    oc get datasciencecluster default-dsc -o jsonpath='{.status.phase}{"\n"}'
    ```

5. Review the per-component conditions. Any component that is not ready shows up here first:

    ```bash
    oc get datasciencecluster default-dsc -o jsonpath='{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.reason}{"\n"}{end}'
    ```

?> Two components report `PreConditionFailed` for now, and keep the cluster `Not Ready`: `kueue` (the Red Hat build of Kueue operator is not installed yet, Module 3) and `trainer` (the JobSet operator is not installed yet, stretch Module 8). Every other component should be `True` or `Removed`. The `KserveLLMInferenceService…Dependencies` conditions may also be `False` (Connectivity Link, LeaderWorkerSet): they cover optional llm-d features and do not affect `KserveReady`.

## 🔍 Verify the deployment

1. List the pods the operator deployed for you:

    ```bash
    oc get pods -n redhat-ods-applications
    ```

    Look for the dashboard, the AI pipelines operator, the KServe controller, the model registry operator, the TrustyAI operator and the Ray (KubeRay) operator.

2. Find the dashboard URL and open it:

    ```bash
    oc get gateway -A
    oc get route -A | grep -i dashboard
    ```

    Or click the application launcher (the grid icon) in the OpenShift console and choose **Red Hat OpenShift AI**.

3. Log in with your cluster-admin user. You should land on the OpenShift AI home page.

## 🧪 Check your understanding

- What happens to a component's resources if you change its `managementState` from `Managed` to `Removed`?
- Why does ARC set Kueue to `Unmanaged` instead of `Managed`?

<details>
<summary>Answers</summary>

- The operator deletes that component's deployments and resources. You will try this in the next lab.
- `Managed` deployed the embedded Kueue, which was removed in 3.0. `Unmanaged` tells OpenShift AI to integrate with the separately installed Red Hat build of Kueue.

</details>

**Congratulations!** 🎉 The ARC AI Platform is installed. Next, explore what you just built.
