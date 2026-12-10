# 🏢 Onboard the Tenants

In this lab you give each research group its own identity, project, permissions, resource limits and network boundary, then log in as a researcher to prove the isolation holds.

> ⏱️ About 75 minutes · New content written for this workshop, based on the OpenShift AI 3.5 documentation (Managing users and groups, Working on projects)

## 👥 Create ARC's users

Your cluster may already have an identity provider. You add a separate htpasswd provider called `arc-users` so the workshop users do not interfere with existing logins.

1. Create a password file with five users. All of them use the password `arc-workshop`:

    ```bash
    htpasswd -c -B -b /tmp/arc.htpasswd arc-admin arc-workshop
    for u in ops-user astro-user astro-intern climate-user; do
      htpasswd -B -b /tmp/arc.htpasswd $u arc-workshop
    done
    oc create secret generic arc-htpasswd --from-file=htpasswd=/tmp/arc.htpasswd -n openshift-config
    ```

?> No `htpasswd` in your terminal? Run `dnf install -y httpd-tools` in a UBI container, or use the pre-built secret.
   ```
   apiVersion: v1
   data:
     htpasswd: YXJjLWFkbWluOiQyeSQwNSRjZVoxenhZMkFBOWpsVENyRFRoN1NPQW9hb2RVTUVmR2QycUgvR2cwZnU5RmhGUUVldjhmNgpvcHMtdXNlcjokMnkkMDUkTGNGZXJwSzMwandhS25jLmJaam1HZXl4cFI1Q0pISFBsSExSWUIxaWU5UUpEQTNtRTlVclMKYXN0cm8tdXNlcjokMnkkMDUkWmRlZnFGN1ZGRFI1cGozM3ExOHRVdWR3MFh0eFBZWVpGbjlPbzhKT2phUDZOblViaVQ4Rm0KYXN0cm8taW50ZXJuOiQyeSQwNSQ2cmk3ek54Y1h3VDNWa3pPRlB6dWUuajVMTldnd0dPWWxUZUk0S0RuREZjVXpoRWIxemxQSwpjbGltYXRlLXVzZXI6JDJ5JDA1JDBtNDZIeWFCdzhpdGUubVl5RHE5SU9yV3BvY0c4VnNVOFh4SHY0WFcxVVlTai95eDlTRjUuCg==
   kind: Secret
   metadata:
     creationTimestamp: null
     name: arc-htpasswd
     namespace: openshift-config
   ```

2. Add the provider to the cluster OAuth configuration:

    ```bash
    oc get oauth cluster -o jsonpath='{.spec.identityProviders}{"\n"}'
    ```

    If that printed a list, append to it:

    ```bash
    oc patch oauth cluster --type json -p '[{"op":"add","path":"/spec/identityProviders/-","value":{"name":"arc-users","mappingMethod":"claim","type":"HTPasswd","htpasswd":{"fileData":{"name":"arc-htpasswd"}}}}]'
    ```

    If it printed nothing, create the list instead:

    ```bash
    oc patch oauth cluster --type merge -p '{"spec":{"identityProviders":[{"name":"arc-users","mappingMethod":"claim","type":"HTPasswd","htpasswd":{"fileData":{"name":"arc-htpasswd"}}}]}}'
    ```

3. The authentication operator rolls out new OAuth pods. Wait until they are all `Running`:

    ```bash
    oc get pods -n openshift-authentication -w
    ```

## 🏷️ Create groups

ARC manages access by group, never by individual user.

```bash
oc adm groups new arc-platform-admins arc-admin
oc adm groups new arc-users ops-user astro-user astro-intern climate-user
oc adm groups new team-ops ops-user
oc adm groups new team-astro astro-user astro-intern
oc adm groups new team-climate climate-user
oc get groups
```

Make `arc-admin` a cluster administrator for the rest of the workshop:

```bash
oc adm policy add-cluster-role-to-group cluster-admin arc-platform-admins
```

## 🔐 Restrict OpenShift AI to ARC's groups

1. In the OpenShift AI dashboard, go to **Settings** → **User management**.
2. Under **Red Hat OpenShift AI administrator groups**, select `arc-platform-admins` (keep any existing admin group so you do not lock yourself out).
3. Under **Red Hat OpenShift AI user groups**, remove `system:authenticated` and select `arc-users`.
4. Click **Save changes**.

!> Removing `system:authenticated` means anyone outside these groups loses access to the dashboard immediately. That is what ARC wants, but double-check your own user is in an admin group first.

## 📁 Create the tenant projects

1. Create one project per tenant. The `opendatahub.io/dashboard` label makes it a data science project in the dashboard:

    ```bash
    for t in ops astro climate; do
    cat << EOF | oc apply -f-
    apiVersion: v1
    kind: Namespace
    metadata:
      name: arc-$t
      labels:
        opendatahub.io/dashboard: "true"
        arc.ai/tenant: "$t"
      annotations:
        openshift.io/display-name: "ARC ${t^} research"
        openshift.io/requester: arc-admin
    EOF
    done
    ```

2. Grant each team `edit` in its own project. `edit` lets researchers create workbenches, pipelines and deployments, but not change permissions:

    ```bash
    oc adm policy add-role-to-group edit team-ops -n arc-ops
    oc adm policy add-role-to-group edit team-astro -n arc-astro
    oc adm policy add-role-to-group edit team-climate -n arc-climate
    ```

3. Give the Astronomy lead, `astro-user`, the `admin` role so they can manage their own team's permissions:

    ```bash
    oc adm policy add-role-to-user admin astro-user -n arc-astro
    ```

## 🎓 Create a custom workbench role

Astronomy has a student, `astro-intern`, who should be able to open and use the team's existing workbenches but not create, delete or reconfigure anything. OpenShift AI 3.5 lets project admins define custom roles for this.

1. Take `astro-intern` out of the `edit` binding by moving them to their own group:

    ```bash
    oc adm groups remove-users team-astro astro-intern
    oc adm groups new team-astro-students astro-intern
    ```

2. Create the role. Roles labelled `opendatahub.io/dashboard: "true"` show up in the dashboard with an **AI role** badge:

    ```bash
    cat << 'EOF' | oc apply -f-
    apiVersion: rbac.authorization.k8s.io/v1
    kind: Role
    metadata:
      name: workbench-user
      namespace: arc-astro
      labels:
        opendatahub.io/dashboard: "true"
      annotations:
        openshift.io/display-name: "Workbench user"
        openshift.io/description: "Open, start and stop existing workbenches. Cannot create or delete them."
    rules:
      - apiGroups: ["kubeflow.org"]
        resources: ["notebooks"]
        verbs: ["get", "list", "watch", "patch", "update"]
      - apiGroups: [""]
        resources: ["pods", "pods/log", "persistentvolumeclaims", "services"]
        verbs: ["get", "list", "watch"]
      - apiGroups: ["route.openshift.io"]
        resources: ["routes"]
        verbs: ["get", "list", "watch"]
    EOF
    ```

3. Bind it to the students group, and give them read-only access to the project itself:

    ```bash
    oc create rolebinding workbench-user-students --role=workbench-user --group=team-astro-students -n arc-astro
    oc adm policy add-role-to-group view team-astro-students -n arc-astro
    ```

?> You can build the same role in the dashboard: open the `arc-astro` project, go to **Permissions**, then the roles tab, and create a role with the form. The dashboard adds the label for you. Try it with a second role and compare the YAML.

## 📏 Quotas and limits

ARC caps what each tenant can consume so one project cannot exhaust the cluster. GPU fairness is handled by Kueue in the next lab; here you cap CPU, memory, storage and object counts.

1. Apply a quota and default limits to every tenant:

    ```bash
    for t in ops astro climate; do
    cat << EOF | oc apply -f-
    apiVersion: v1
    kind: ResourceQuota
    metadata:
      name: arc-tenant-quota
      namespace: arc-$t
    spec:
      hard:
        requests.cpu: "16"
        requests.memory: 64Gi
        limits.cpu: "24"
        limits.memory: 96Gi
        requests.storage: 200Gi
        persistentvolumeclaims: "10"
        count/notebooks.kubeflow.org: "4"
        count/inferenceservices.serving.kserve.io: "3"
    ---
    apiVersion: v1
    kind: LimitRange
    metadata:
      name: arc-tenant-defaults
      namespace: arc-$t
    spec:
      limits:
        - type: Container
          default:
            cpu: "1"
            memory: 2Gi
          defaultRequest:
            cpu: 250m
            memory: 512Mi
    EOF
    done
    ```

2. Check usage against the quota:

    ```bash
    oc describe resourcequota arc-tenant-quota -n arc-astro
    ```

## 🧱 Network isolation

By default every pod can reach every other pod on the cluster. ARC allows traffic inside a tenant project and from the platform's own namespaces, and blocks traffic between tenants.

1. Apply the policies to each tenant:

    ```bash
    for t in ops astro climate; do
    cat << EOF | oc apply -f-
    apiVersion: networking.k8s.io/v1
    kind: NetworkPolicy
    metadata:
      name: allow-same-namespace
      namespace: arc-$t
    spec:
      podSelector: {}
      policyTypes: ["Ingress"]
      ingress:
        - from:
            - podSelector: {}
    ---
    apiVersion: networking.k8s.io/v1
    kind: NetworkPolicy
    metadata:
      name: allow-from-platform
      namespace: arc-$t
    spec:
      podSelector: {}
      policyTypes: ["Ingress"]
      ingress:
        - from:
            - namespaceSelector:
                matchExpressions:
                  - key: kubernetes.io/metadata.name
                    operator: In
                    values:
                      - openshift-ingress
                      - redhat-ods-applications
                      - redhat-ods-monitoring
                      - openshift-monitoring
                      - openshift-user-workload-monitoring
    EOF
    done
    ```

!> OpenShift AI 3.x routes workbench and model traffic through the Gateway API. On most clusters the gateway runs in `openshift-ingress`. If workbenches stop loading after this step, find the gateway pods with `oc get pods -A -l gateway.networking.k8s.io/gateway-name` and add their namespace to the list.

2. List the policies, including any OpenShift AI created on its own:

    ```bash
    oc get networkpolicy -n arc-astro
    ```

## 🧪 Prove the isolation

1. Start a small web server in `arc-ops` and a client in both `arc-ops` and `arc-astro`:

    ```bash
    oc new-app --name=ops-echo -n arc-ops --image=registry.access.redhat.com/ubi9/httpd-24
    oc rollout status deployment/ops-echo -n arc-ops
    for ns in arc-ops arc-astro; do
      oc run net-client -n $ns --image=registry.access.redhat.com/ubi9/ubi-minimal --restart=Never -- sleep 600
    done
    ```

2. From inside `arc-ops` the service answers:

    ```bash
    oc exec -n arc-ops net-client -- curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 http://ops-echo.arc-ops.svc:8080
    ```

3. From `arc-astro` the request times out:

    ```bash
    oc exec -n arc-astro net-client -- curl -s -o /dev/null -w '%{http_code}\n' --max-time 5 http://ops-echo.arc-ops.svc:8080 || echo "blocked"
    ```

4. Log in as a researcher. Open a private browser window, go to the OpenShift AI dashboard, choose the `arc-users` login and sign in as `astro-user` / `arc-workshop`. You see only **ARC Astro research**.

5. From the terminal, log in as `astro-user` and try to read another tenant's project:

    ```bash
    oc login -u astro-user -p arc-workshop
    oc get pods -n arc-astro
    oc get pods -n arc-ops
    ```

    The second command returns `Forbidden`.

6. Log in as `astro-intern` and try to create a workbench in the dashboard. The **Create workbench** button is missing or fails, but the intern can still open existing ones.

7. Log back in as your cluster-admin user and clean up the test resources:

    ```bash
    oc login -u <your admin user>
    oc delete all -l app=ops-echo -n arc-ops
    oc delete pod net-client -n arc-ops
    oc delete pod net-client -n arc-astro
    ```

## 🧪 Check your understanding

- Why does ARC bind roles to groups rather than users?
- Which layer stops `arc-astro` from calling an `arc-ops` model endpoint, and which layer stops `astro-user` from listing `arc-ops` pods?

**Congratulations!** 🎉 ARC's three tenants are onboarded and isolated. Next, share the GPUs between them fairly.
