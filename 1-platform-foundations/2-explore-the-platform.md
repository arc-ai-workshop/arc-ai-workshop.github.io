# 🔭 Explore the Platform

Before researchers arrive, the platform team needs to know where everything lives. In this lab you tour the dashboard, map components to namespaces and pods, and practise the component lifecycle and basic troubleshooting.

> ⏱️ About 30 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 1.2

## 🧭 Tour the dashboard

1. Open the OpenShift AI dashboard and look at the left navigation. Note where these areas are; you will use all of them:
    - **Projects**: data science projects (namespaces) where tenants work
    - **AI Hub**: model catalog, model registry and deployments
    - **Develop & train**: workbenches, AI pipelines, experiments
    - **Settings**: cluster settings, hardware profiles, serving runtimes, connection types, user management

2. Open **Settings** → **User management**. ARC will restrict access to named groups in Module 3. For now, note that by default **all authenticated users** can use OpenShift AI and every `cluster-admin` is an OpenShift AI administrator.

3. Open **Settings** → **Hardware profiles**. You see a `default-profile` with CPU and memory only. In Module 2 you will add GPU profiles.

4. Open **Settings** → **Serving runtimes**. Note the out-of-the-box runtimes such as vLLM and OpenVINO Model Server. You will use both on Day 3.

## 🗂️ Map components to namespaces

1. List the namespaces OpenShift AI manages:

    ```bash
    oc get namespaces | grep -E 'redhat-ods|rhoai'
    ```

    | Namespace | Purpose |
    | --- | --- |
    | `redhat-ods-operator` | The meta-operator (control plane) |
    | `redhat-ods-applications` | Dashboard and component controllers |
    | `redhat-ods-monitoring` | Platform observability stack |
    | `rhoai-model-registries` | Model registry instances (created in Module 5) |

2. Show which controller belongs to which component:

    ```bash
    oc get deployments -n redhat-ods-applications -o custom-columns=NAME:.metadata.name,READY:.status.readyReplicas
    ```

3. Check the custom resource definitions the platform added. These are the APIs tenants and admins will use all week:

    ```bash
    oc api-resources | grep -E 'opendatahub|kserve|trustyai|kubeflow|ray.io' | awk '{print $1, $NF}' | column -t
    ```

## ♻️ Practise the component lifecycle

ARC has not decided whether to offer a feature store yet. You will switch the **Feast** operator on, look at what it deploys, and switch it off again.

1. Patch the DSC to manage Feast:

    ```bash
    oc patch datasciencecluster default-dsc --type merge -p '{"spec":{"components":{"feastoperator":{"managementState":"Managed"}}}}'
    ```

2. Watch the new controller appear:

    ```bash
    oc get pods -n redhat-ods-applications -w | grep -i feast
    ```

    Press `Ctrl+C` once it is `Running`.

3. Set it back to `Removed` and confirm the pods are deleted:

    ```bash
    oc patch datasciencecluster default-dsc --type merge -p '{"spec":{"components":{"feastoperator":{"managementState":"Removed"}}}}'
    oc get pods -n redhat-ods-applications | grep -i feast
    ```

?> `Unmanaged` is the third state: the operator stops reconciling the component and leaves it as it is. Use it when you need a manual customization the operator would otherwise overwrite.

## 🩺 Troubleshooting logic

When a component misbehaves, work from the top down:

1. **Check the DSC status conditions** for the component:

    ```bash
    oc get datasciencecluster default-dsc -o jsonpath='{range .status.conditions[*]}{.type}{"\t"}{.status}{"\t"}{.message}{"\n"}{end}'
    ```

2. **Read the meta-operator logs** for reconcile errors:

    ```bash
    oc logs -n redhat-ods-operator deployment/rhods-operator --tail=50 | grep -iE 'error|fail'
    ```

3. **Check the component controller** in `redhat-ods-applications`, then the workload pods in the tenant namespace.

You will come back to this ladder on Day 3 in the troubleshooting drills.

## 🧪 Check your understanding

- A researcher reports that the dashboard is down. Which two commands do you run first?
- Where would you look to see whether the model registry operator is healthy?

**Congratulations!** 🎉 You know your way around the ARC AI Platform. After lunch you give it GPUs.
