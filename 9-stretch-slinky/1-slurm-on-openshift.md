# 🐧 Slurm on OpenShift

In this lab you stand up a small Slurm cluster inside OpenShift with Slinky and run Climate's first Borealis-style batch jobs on it.

> ⏱️ About 45 minutes · New content written for this workshop, based on the Red Hat Developer article *How to run Slurm workloads on OpenShift with Slinky operator* (March 2026) and the Slinky project documentation

!> Community software. Pin the operator and chart versions you tested before a customer delivery, and run this lab end to end on the delivery cluster first.

## ✅ Prerequisites

1. Slinky needs **cert-manager** for TLS between Slurm components. Check whether it is already installed (OpenShift AI 3.x clusters often have it):

    ```bash
    oc get pods -n cert-manager
    ```

    If not, install **cert-manager Operator for Red Hat OpenShift** from **Ecosystem** → **Software Catalog** with the defaults, and wait until the pods in `cert-manager` are `Running`.

2. You need **Helm 3** for the Helm path. The OpenShift web terminal includes it:

    ```bash
    helm version
    ```

## 📦 Install the Slurm operator

You can use the software catalog or Helm. Pick one.

**Option A: Software catalog**

1. Go to **Ecosystem** → **Software Catalog** and search for **Slurm Operator** (provider: Red Hat HPC community).
2. Install it with the defaults: channel `release-1.0`, **All namespaces on the cluster** (the operator runs in `openshift-operators`; it does not support a single namespace), approval **Automatic**.

!> The catalog ships operator 1.0.x. This lab was tested with 1.3.0 from Helm (Option B), and the `oversubscribeNode` setting used below does not exist in 1.0.x. Prefer Option B.

**Option B: Helm**

```bash
helm install slurm-operator-crds oci://ghcr.io/slinkyproject/charts/slurm-operator-crds \
  --version 1.3.0 --namespace slinky --create-namespace
helm install slurm-operator oci://ghcr.io/slinkyproject/charts/slurm-operator \
  --version 1.3.0 --namespace slinky --wait
```

Verify either way (with Option A, look in `openshift-operators` instead of `slinky`):

```bash
oc get pods -n slinky
oc get crds | grep slinky
```

You should see the operator running and CRDs such as `controllers.slinky.slurm.net` and `nodesets.slinky.slurm.net`.

## 🔐 Prepare the Slurm namespace

1. Create the namespace that will hold the Slurm cluster:

    ```bash
    oc new-project slurm
    ```

2. Slurm daemons run as UID 401, which the default OpenShift security context does not allow. Grant the `anyuid` SCC to the service accounts in this namespace:

    ```bash
    oc adm policy add-scc-to-group anyuid system:serviceaccounts:slurm
    ```

!> `anyuid` relaxes OpenShift's default security for everything in this namespace. Keep Slurm in its own namespace, never in a tenant's data science project, and review this before production.

3. Create the two shared secrets Slurm uses for authentication (a Slurm key and a JWT key):

    ```bash
    oc create secret generic slurm-auth-slurm -n slurm \
      --from-literal=slurm.key="$(openssl rand -base64 32)"
    oc create secret generic slurm-auth-jwths256 -n slurm \
      --from-literal=jwt_hs256.key="$(openssl rand -base64 32)"
    oc label secret slurm-auth-slurm -n slurm app.kubernetes.io/managed-by=Helm
    oc label secret slurm-auth-slurm -n slurm meta.helm.sh/release-name="slurm"
    oc label secret slurm-auth-slurm -n slurm meta.helm.sh/release-namespace="slurm"
    oc annotate secret slurm-auth-slurm -n slurm meta.helm.sh/release-name="slurm"
    oc annotate secret slurm-auth-slurm -n slurm meta.helm.sh/release-namespace="slurm"

    oc adm policy add-scc-to-user privileged -z default -n slurm
    ```

## 🏗️ Deploy the Slurm cluster

The Slinky project publishes a Helm chart that creates a `Controller` (slurmctld) and a `NodeSet` (slurmd pods) with sensible defaults. Install it with a small footprint:

```bash
cat > /tmp/slurm-values.yaml << 'EOF'
# Small evaluation cluster for the ARC workshop.
# Check `helm show values oci://ghcr.io/slinkyproject/charts/slurm` for the keys in your chart version.
nodesets:
  slinky:
    replicas: 2
    # Let several slurmd pods share one OpenShift node. Without it, each node takes only one
    # slurmd pod, and scaling to 4 below needs 4 schedulable non-GPU workers.
    oversubscribeNode: true
    partition:
      enabled: true
      configMap:
        Default: "YES"
EOF
helm install slurm oci://ghcr.io/slinkyproject/charts/slurm --version 1.3.0 --namespace slurm -f /tmp/slurm-values.yaml
```

?> Chart keys change between Slinky releases. If the install fails on a values key, run `helm show values oci://ghcr.io/slinkyproject/charts/slurm | less`, find the NodeSet section, and adjust. You can also install with no values file and scale afterwards.

1. Watch the pods start. Expect a controller pod and two worker pods:

    ```bash
    oc get pods -n slurm -w
    ```

2. Inspect what the chart created. These are the custom resources the operator reconciles:

    ```bash
    oc get controllers,nodesets -n slurm
    export NODESET=$(oc get nodesets -n slurm -o jsonpath='{.items[0].metadata.name}')
    oc get nodeset $NODESET -n slurm -o yaml | less
    ```

    Note the `slurmd` image and the resources on each worker pod. This is the YAML you would manage in Git for a real cluster.

3. Ask Slurm what it sees:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- sinfo
    ```

    Two nodes (one per `slurmd` pod) in the default partition, state `idle`.

## 🚀 Run Borealis-style jobs

1. Submit a first job, exactly as a Borealis user would, from the controller pod:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- \
      sbatch --output=/tmp/hello.out --wrap="echo 'Hello from Slurm on OpenShift' && hostname"
    oc exec -n slurm slurm-controller-0 -c slurmctld -- squeue
    ```

2. Submit a job with a resource request:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- \
      sbatch --cpus-per-task=1 --mem=512M --output=/tmp/nproc.out --wrap="nproc; free -m"
    ```

3. Submit a small array job, the way Climate fans out ensemble members:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- \
      sbatch --array=1-6 --output=/tmp/member-%a.out --wrap='echo "ensemble member $SLURM_ARRAY_TASK_ID on $(hostname)"; sleep 20'
    oc exec -n slurm slurm-controller-0 -c slurmctld -- squeue
    ```

4. Look at a job in detail:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- scontrol show job $(oc exec -n slurm slurm-controller-0 -c slurmctld -- squeue -h -o %A | head -1)
    ```

5. Job output lands on the worker that ran the job. Read one:

    ```bash
    for p in $(oc get pods -n slurm -o name | grep worker); do
      echo "== $p"; oc exec -n slurm $p -- sh -c 'cat /tmp/*.out 2>/dev/null' ; done
    ```

?> In production, `/home` and job output live on shared storage mounted into every `slurmd` pod, and users log in through a `LoginSet` rather than `oc exec` into the controller.

## 📈 Scale Slurm capacity

1. Scale the NodeSet from 2 to 4 workers:

    ```bash
    oc scale nodeset $NODESET -n slurm --replicas=4
    oc get pods -n slurm -w
    oc exec -n slurm slurm-controller-0 -c slurmctld -- sinfo
    ```

2. Submit a larger array and watch Slurm use all four nodes:

    ```bash
    oc exec -n slurm slurm-controller-0 -c slurmctld -- sbatch --array=1-12 --wrap='hostname; sleep 30'
    oc exec -n slurm slurm-controller-0 -c slurmctld -- squeue -o "%.8i %.10j %.8T %.12N"
    ```

3. Scale back to 2 while jobs run. Slurm drains the departing nodes first; watch their state change to `drain` in `sinfo` before the pods go away.

## 💬 Discussion: Slurm and OpenShift AI on one cluster

Talk these through with your group and your instructor:

- **GPUs:** Slurm can schedule GPUs through generic resources (GRES) when `slurmd` pods request `nvidia.com/gpu`. Those GPUs are then invisible to Kueue. How would ARC split GPUs between Slurm NodeSets and Kueue queues: dedicated nodes, or quotas?
- **Isolation:** Slurm pods need `anyuid`. Is that acceptable on the same cluster as tenant projects?
- **Users:** how would Borealis identities (LDAP) reach a `LoginSet`?
- **Support:** which parts would ARC need commercial support for, and who provides it?
- **Alternative:** the Slinky project also offers **slurm-bridge**, where Slurm schedules ordinary Kubernetes pods. When would that be a better fit?

## 🧹 Clean up

```bash
helm uninstall slurm -n slurm
oc delete project slurm
oc adm policy remove-scc-from-group anyuid system:serviceaccounts:slurm
# Remove the operator only if you are done with Slinky:
helm uninstall slurm-operator slurm-operator-crds -n slinky 2>/dev/null; oc delete project slinky
```

## 🧪 Check your understanding

- What does one NodeSet replica represent in Slurm, and in OpenShift?
- Why does ARC keep Slurm in its own namespace?

**Congratulations!** 🎉 Borealis-style batch jobs ran on OpenShift next to the AI platform. That wraps up Day 1: ARC has a platform, GPUs, self-service profiles and a first look at Slurm next to it. Tomorrow the tenants move in, and you will meet Kueue, the supported way to share GPUs between them.
