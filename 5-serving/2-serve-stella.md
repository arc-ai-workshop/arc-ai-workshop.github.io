# 🌟 Serve Stella on GPUs

Astronomy wants **Stella**, an LLM research assistant, served on ARC's GPUs and reachable through an OpenAI-compatible API. In this lab you deploy it with vLLM through a hardware profile and Kueue, talk to it, and look at the metrics you will use for tuning this afternoon.

> ⏱️ About 60 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 2.2 (Intelligent Scheduling) and Module 3 (Distributed Inference)

## 🧩 The model and the runtime

- **Model:** Llama 3.1 8B Instruct, FP8-quantised, packaged by Red Hat as a **ModelCar**: an OCI image that contains only model weights. KServe mounts it at `/mnt/models` without downloading from S3.
- **Runtime:** vLLM from **Red Hat AI Inference Server**.
- **GPU:** one logical GPU from the *interactive* queue, using the *ARC GPU (shared, dev)* hardware profile.

!> The FP8 weights take about 9 GB of GPU memory. On a time-sliced GPU, vLLM must not claim the whole card, so this lab caps it with `--gpu-memory-utilization`. If other tenants already use the same physical GPU, start Stella before them or lower the value.

## 🛠️ Add the vLLM runtime to arc-astro

The dashboard ships a vLLM runtime template, but ARC pins its own version per tenant so upgrades are deliberate.

```bash
cat << 'EOF' | oc apply -n arc-astro -f-
apiVersion: serving.kserve.io/v1alpha1
kind: ServingRuntime
metadata:
  name: arc-vllm-cuda
  annotations:
    opendatahub.io/apiProtocol: REST
    opendatahub.io/recommended-accelerators: '["nvidia.com/gpu"]'
    openshift.io/display-name: "ARC vLLM (NVIDIA GPU)"
  labels:
    opendatahub.io/dashboard: "true"
spec:
  annotations:
    prometheus.io/path: /metrics
    prometheus.io/port: "8000"
  multiModel: false
  supportedModelFormats:
    - name: vLLM
      autoSelect: true
  containers:
    - name: kserve-container
      image: registry.redhat.io/rhaiis/vllm-cuda-rhel9:3.3.0
      command: ["python", "-m", "vllm.entrypoints.openai.api_server"]
      args:
        - --port=8000
        - --model=/mnt/models
        - --served-model-name={{.Name}}
        - --max-model-len=8192
        - --gpu-memory-utilization=0.80
        - --disable-uvicorn-access-log
      env:
        - {name: HF_HOME, value: /tmp/hf_home}
        - {name: HF_HUB_OFFLINE, value: "1"}
        - {name: VLLM_NO_USAGE_STATS, value: "1"}
      ports:
        - containerPort: 8000
          protocol: TCP
EOF
```

?> Use the Red Hat AI Inference Server image that matches your OpenShift AI 3.5 release. The dashboard's built-in vLLM template shows the version shipped with your platform: `oc get template vllm-cuda-runtime-template -n redhat-ods-applications -o jsonpath='{.objects[0].spec.containers[0].image}{"\n"}'`

## 🚀 Deploy Stella

1. Create the `InferenceService`. Note the Kueue queue label and the hardware profile annotations. The `ResourceFlavor` adds the GPU-node toleration on admission, so the manifest does not need one:

    ```bash
    cat << 'EOF' | oc apply -n arc-astro -f-
    apiVersion: serving.kserve.io/v1beta1
    kind: InferenceService
    metadata:
      name: stella
      labels:
        kueue.x-k8s.io/queue-name: interactive
        opendatahub.io/dashboard: "true"
      annotations:
        openshift.io/display-name: "Stella research assistant"
        serving.kserve.io/deploymentMode: RawDeployment
        security.opendatahub.io/enable-auth: "false"
        opendatahub.io/hardware-profile-name: arc-gpu-shared
        opendatahub.io/hardware-profile-namespace: redhat-ods-applications
    spec:
      predictor:
        minReplicas: 1
        maxReplicas: 1
        deploymentStrategy:
          type: Recreate
        model:
          modelFormat:
            name: vLLM
          runtime: arc-vllm-cuda
          storageUri: oci://registry.redhat.io/rhelai1/modelcar-llama-3-1-8b-instruct-fp8-dynamic:1.5
          resources:
            requests: {cpu: "2", memory: 12Gi, nvidia.com/gpu: "1"}
            limits:   {cpu: "4", memory: 16Gi, nvidia.com/gpu: "1"}
    EOF
    ```

2. Kueue admits the workload against the `arc-interactive` queue. Check it, then follow the pod:

    ```bash
    oc get workloads -n arc-astro
    oc get pods -n arc-astro -l serving.kserve.io/inferenceservice=stella -w
    ```

3. The first start pulls a large image and loads weights, which takes several minutes. Follow the vLLM log until you see the server listening:

    ```bash
    oc logs -n arc-astro -l serving.kserve.io/inferenceservice=stella -c kserve-container -f
    ```

    Look for lines reporting the model weights size, the KV cache size and `Application startup complete`.

4. Confirm the `InferenceService` is ready and on the GPU node:

    ```bash
    oc get inferenceservice stella -n arc-astro
    oc get pods -n arc-astro -l serving.kserve.io/inferenceservice=stella -o wide
    ```

## 💬 Talk to Stella

1. Port-forward to the predictor and list the served model:

    ```bash
    oc port-forward -n arc-astro deployment/stella-predictor 8000:8000 &
    curl -s http://localhost:8000/v1/models | jq '.data[0].id, .data[0].max_model_len'
    ```

2. Ask an astronomy question through the OpenAI-compatible chat API:

    ```bash
    curl -s http://localhost:8000/v1/chat/completions -H 'Content-Type: application/json' -d '{
      "model": "stella",
      "messages": [
        {"role": "system", "content": "You are Stella, a concise research assistant for astronomers at ARC."},
        {"role": "user", "content": "In three bullet points, what limits the exposure time of a ground-based observation?"}
      ],
      "max_tokens": 200,
      "temperature": 0.3
    }' | jq -r '.choices[0].message.content'
    ```

3. Any OpenAI client works. From the `arc-astro` side, a researcher would use the in-cluster URL:

    ```bash
    oc get inferenceservice stella -n arc-astro -o jsonpath='{.status.address.url}{"\n"}'
    ```

    !> The status reports port `8080`, but on OpenShift AI 3.5 the predictor service is headless, so callers connect straight to the pod on the port vLLM listens on. The working base URL is `http://stella-predictor.arc-astro.svc.cluster.local:8000/v1`.

## 📊 Read vLLM's metrics

vLLM exposes Prometheus metrics. These are the numbers you will tune against after lunch:

```bash
curl -s http://localhost:8000/metrics | grep -E '^vllm:(num_requests_running|num_requests_waiting|kv_cache_usage_perc|prompt_tokens_total|generation_tokens_total)'
```

| Metric | What it tells you |
| --- | --- |
| `vllm:num_requests_running` | Requests currently in the batch |
| `vllm:num_requests_waiting` | Requests queued because the batch or KV cache is full |
| `vllm:kv_cache_usage_perc` | How full the KV cache is (1 = 100%) |
| `vllm:prompt_tokens_total`, `vllm:generation_tokens_total` | Token throughput counters |

Stop the port-forward when you are done:

```bash
kill %1
```

## 🧩 Optional: scale out with llm-d

A single vLLM instance is limited by one GPU. **llm-d** (distributed inference, GA in 3.5) runs several vLLM replicas behind an inference-aware router that routes by queue depth, active requests and **prefix cache hits**. You deploy it with an `LLMInferenceService`.

!> Two copies of the 8B model only just fit on one L4 (23 GB). The manifest caps each replica at 47% of GPU memory and a 4096-token context, and you start the second replica only once the first is running: if both start together, each counts the other's weights against its own budget and vLLM fails with `No available memory for the cache blocks`. llm-d also needs a Gateway and its tokenizer runs on an amd64 node.

?> The `LLMInferenceService` pods do not carry a Kueue queue label, so they bypass ARC's GPU quotas. This example runs two independent single-GPU replicas as plain Deployments. Only multi-node llm-d (one model split across nodes) needs the LeaderWorkerSet operator.

1. As admin, stop the single-replica Stella so its GPU is free:

    ```bash
    oc annotate inferenceservice stella -n arc-astro serving.kserve.io/stop=true
    ```

2. llm-d traffic goes through the platform's inference gateway, `openshift-ai-inference` in `openshift-ingress`. Do **not** create or replace it. Check that it is programmed, then allow routes from `arc-astro`:

    ```bash
    oc get gateway openshift-ai-inference -n openshift-ingress \
      -o jsonpath='{range .status.listeners[*].conditions[*]}{.type}={.status} {.message}{"\n"}{end}'
    oc patch gateway openshift-ai-inference -n openshift-ingress --type=json \
      -p '[{"op":"add","path":"/spec/listeners/0/allowedRoutes/namespaces/selector/matchExpressions/0/values/-","value":"arc-astro"}]'
    ```

    If `Programmed=False` with `secret openshift-ingress/default-gateway-tls not found`, the gateway has no TLS certificate. Give it a copy of the cluster's wildcard ingress certificate:

    ```bash
    oc get secret cert-manager-ingress-cert -n openshift-ingress -o json \
      | jq '{apiVersion, kind, type, data: {"tls.crt": .data["tls.crt"], "tls.key": .data["tls.key"]}, metadata: {name: "default-gateway-tls", namespace: "openshift-ingress"}}' \
      | oc create -f -
    ```

3. Deploy Stella with prefix-cache-aware routing, starting with one replica. The full manifest, including the router scheduler configuration, is in `assets/stella-llm-d.yaml` in this repository. Apply it and wait until it is ready (about 10 minutes):

    ```bash
    oc apply -n arc-astro -f assets/stella-llm-d.yaml
    oc get llminferenceservice -n arc-astro -w
    ```
    ```
    apiVersion: serving.kserve.io/v1alpha1
    kind: LLMInferenceService
    metadata:
      name: stella-llm-d
      namespace: arc-astro
      annotations:
        opendatahub.io/model-type: generative
        openshift.io/display-name: stella-llm-d
        security.opendatahub.io/enable-auth: 'false'
        prometheus.io/path: /metrics
        prometheus.io/port: "8000"
    spec:
      replicas: 1
      model:
        uri: oci://registry.redhat.io/rhelai1/modelcar-llama-3-1-8b-instruct-fp8-dynamic:1.5
        name: stella-llm-d
      router:
        scheduler:
          template:
            containers:
              - name: main
                env:
                  - name: TOKENIZER_CACHE_DIR
                    value: /tmp/tokenizer-cache
                  - name: HF_HOME
                    value: /tmp/tokenizer-cache
                  - name: TRANSFORMERS_CACHE
                    value: /tmp/tokenizer-cache
                  - name: XDG_CACHE_HOME
                    value: /tmp
                args:
                  - '--cert-path'
                  - /var/run/kserve/tls
                  - '--pool-name'
                  - '{{ ChildName .ObjectMeta.Name `-inference-pool` }}'
                  - '--pool-namespace'
                  - '{{ .ObjectMeta.Namespace }}'
                  - '--zap-encoder'
                  - json
                  - '--grpc-port'
                  - '9002'
                  - '--grpc-health-port'
                  - '9003'
                  - '--secure-serving'
                  - '--model-server-metrics-scheme'
                  - https
                  - --kv-cache-usage-percentage-metric
                  - "vllm:kv_cache_usage_perc"
                  - '--config-text'
                  - |
                    apiVersion: inference.networking.x-k8s.io/v1alpha1
                    kind: EndpointPickerConfig
                    plugins:
                    - type: single-profile-handler
                    - type: queue-scorer
                    - type: active-request-scorer
                    - type: prefix-cache-scorer
                    schedulingProfiles:
                    - name: default
                      plugins:
                      - pluginRef: queue-scorer
                        weight: 2
                      - pluginRef: active-request-scorer
                        weight: 2
                      - pluginRef: prefix-cache-scorer
                        weight: 3
                volumeMounts:
                  - name: tokenizer-cache
                    mountPath: /tmp/tokenizer-cache
                  - name: cachi2-cache
                    mountPath: /cachi2
            volumes:
              - name: tokenizer-cache
                emptyDir: {}
              - name: cachi2-cache
                emptyDir: {}
        route: {}
        gateway: {}
      template:
        containers:
          - name: main
            env:
              - name: VLLM_ADDITIONAL_ARGS
                value: "--disable-uvicorn-access-log --max-model-len=4096 --gpu-memory-utilization=0.47"
            resources:
              limits:
                cpu: '4'
                memory: 8Gi
                nvidia.com/gpu: "1"
              requests:
                cpu: '4'
                memory: 8Gi
                nvidia.com/gpu: "1"
            livenessProbe:
              httpGet:
                path: /health
                port: 8000
                scheme: HTTPS
              initialDelaySeconds: 120
              periodSeconds: 30
              timeoutSeconds: 30
              failureThreshold: 5
    ```

4. Add the second replica and wait until both pods are `2/2`:

    ```bash
    oc patch llminferenceservice stella-llm-d -n arc-astro --type merge -p '{"spec":{"replicas":2}}'
    oc get pods -n arc-astro -l app.kubernetes.io/component=llminferenceservice-workload -w
    ```

    On a single GPU, both replicas share it: each gets about 5,500 tokens of KV cache, and time-slicing splits the GPU's compute between them. This does not make Stella faster; it lets you see the router spread requests over replicas. On a cluster with more GPUs the same manifest puts each replica on its own GPU.

5. Call it through its URL. If the first call returns nothing, the router is still warming up: wait a few seconds and run it again:

    ```bash
    LLMD_URL=$(oc get llminferenceservice stella-llm-d -n arc-astro -o jsonpath='{.status.url}')
    curl -s $LLMD_URL/v1/completions -H 'Content-Type: application/json' \
      -d '{"model": "stella-llm-d", "prompt": "The Andromeda galaxy is", "max_tokens": 40}' | jq -r '.choices[0].text'
    ```

6. Clean up and bring back the single-replica Stella, which the afternoon labs use. If you want the optional llm-d comparison in Lab 7.2, you redeploy llm-d there after the baseline benchmark:

    ```bash
    oc delete llminferenceservice stella-llm-d -n arc-astro
    oc annotate inferenceservice stella -n arc-astro serving.kserve.io/stop-
    ```

!> llm-d flow control changed between 3.4 and 3.5 (API group, metrics prefix and saturation detector configuration). If you reuse llm-d manifests from older material, check them against the 3.5 release notes.

## 🧪 Check your understanding

- Why does the `InferenceService` carry a Kueue label but no toleration?
- `vllm:num_requests_waiting` keeps rising while `vllm:kv_cache_usage_perc` sits near 1. What is the bottleneck?

**Congratulations!** 🎉 Stella is live on ARC's GPUs. After lunch you watch JobCast for drift and put Stella under load.
