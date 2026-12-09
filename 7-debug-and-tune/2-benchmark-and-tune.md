# 🥇 Benchmark and Tune

Astronomy says Stella "feels slow when the whole group uses it". Feelings are not a metric. In this lab you measure Stella with **GuideLLM**, find where it saturates, and tune vLLM one knob at a time.

> ⏱️ About 45 minutes · Adapted from the OpenShift AI Infrastructure Workshop, Module 3.4 (Benchmark in vLLM and llm-d)

## 📏 What you will measure

| Metric | Meaning | Users feel it as |
| --- | --- | --- |
| **TTFT** (time to first token) | Prompt processing plus queueing before the first token | "It takes ages to start answering" |
| **ITL** (inter-token latency) | Time between generated tokens | "It types slowly" |
| **Throughput** (output tokens per second) | Total tokens generated across all users | How many researchers one GPU can serve |
| **Requests per second** | Completed requests | Capacity planning |

Higher concurrency usually raises throughput until the GPU or KV cache saturates; after that, TTFT climbs steeply because requests wait.

## 🧪 Baseline

1. Make sure Stella from Lab 5.2 is running and nothing else uses the GPU (delete the drill services if they are still there).

2. Save a GuideLLM job template. It sends synthetic prompts of 512 tokens and asks for 256 tokens back, at 1, 2, 4, 8 and 16 concurrent users, for 30 seconds each (about 4 minutes per run). `RUN_NAME` is replaced for each run so results stay side by side:

    ```bash
    cat > /tmp/guidellm-job.yaml << 'EOF'
    apiVersion: batch/v1
    kind: Job
    metadata:
      name: guidellm-RUN_NAME
    spec:
      backoffLimit: 0
      ttlSecondsAfterFinished: 86400
      template:
        spec:
          restartPolicy: Never
          containers:
            - name: guidellm
              image: ghcr.io/vllm-project/guidellm:latest
              resources:
                requests: {cpu: "1", memory: 2Gi}
                limits: {cpu: "2", memory: 4Gi}
              env:
                - name: GUIDELLM__SPEC__BACKEND
                  value: '{"kind": "openai_http", "target": "http://stella-predictor:8000", "model": "stella"}'
                - name: GUIDELLM__SPEC__PROFILE
                  value: '{"kind": "concurrent", "streams": [1, 2, 4, 8, 16]}'
                - name: GUIDELLM__SPEC__CONSTRAINTS
                  value: '[{"kind": "max_duration", "seconds": 30}]'
                - name: GUIDELLM__SPEC__DATA
                  value: '[{"kind": "synthetic_text", "prompt_tokens": 512, "output_tokens": 256}]'
                - name: GUIDELLM__SPEC__TOKENIZER__KIND
                  value: "huggingface_auto"
                - name: GUIDELLM__SPEC__TOKENIZER__MODEL
                  value: "RedHatAI/Meta-Llama-3.1-8B-Instruct-FP8-dynamic"
                - {name: HF_HOME, value: /tmp/hf-cache}
                - {name: XDG_CACHE_HOME, value: /tmp}
              volumeMounts:
                - {name: cache, mountPath: /tmp/hf-cache}
          volumes:
            - {name: cache, emptyDir: {}}
    EOF
    ```

    Start the baseline run:

    ```bash
    sed 's/RUN_NAME/baseline/' /tmp/guidellm-job.yaml | oc apply -n arc-astro -f-
    ```

?> The job downloads the tokenizer from Hugging Face. In a disconnected environment, mirror the tokenizer into the image or a PVC and point `GUIDELLM__SPEC__TOKENIZER__MODEL` at the local path.

!> If the predictor service is not called `stella-predictor` on port 8000 in your cluster, check `oc get svc -n arc-astro` and adjust the `target`.

3. While it runs, watch the server and the GPU in a second terminal:

    ```bash
    oc port-forward -n arc-astro deployment/stella-predictor 8000:8000 >/dev/null &
    watch -n 5 "curl -s localhost:8000/metrics | grep -E '^vllm:(num_requests_running|num_requests_waiting|kv_cache_usage_perc)[{ ]'"
    ```

    In the console, **Observe** → **Metrics**: `DCGM_FI_DEV_GPU_UTIL_RATIO` (0 to 1) and `DCGM_FI_DEV_FB_USED_BYTES`. The `pod` label shows which pod uses each GPU.

4. Read the results:

    ```bash
    oc logs -f job/guidellm-baseline -n arc-astro
    ```

5. Record the baseline in a table like this one. You will fill in the other rows as you tune. Take "Max waiting" from the `watch` terminal, and the preemptions from vLLM once the run has finished (the counter restarts with every new Stella pod): `curl -s localhost:8000/metrics | grep '^vllm:num_preemptions_total'`.

    | Run | Setting | TTFT p95 at 16 users | ITL p95 at 16 users | Output tokens/s at 16 users | Max waiting | Preemptions |
    | --- | --- | --- | --- | --- | --- | --- |
    | Baseline | runtime defaults, `gpu-memory-utilization=0.80` | | | | | |
    | Tune A | `max-num-seqs=4` | | | | | |
    | Tune B | `gpu-memory-utilization=0.50` | | | | | |
    | Tune C | best of the above | | | | | |

## 🎛️ Tune A: batch size

vLLM batches concurrent requests. `--max-num-seqs` caps how many sequences run together. Lower it to see what happens when the batch is too small for the load.

1. Add the argument to Stella. Arguments on the `InferenceService` are appended to the runtime's arguments, and the last value wins:

    ```bash
    oc patch inferenceservice stella -n arc-astro --type merge -p '{"spec":{"predictor":{"model":{"args":["--max-num-seqs=4"]}}}}'
    oc get pods -n arc-astro -l serving.kserve.io/inferenceservice=stella -w
    ```

2. When the new pod is ready, rerun the benchmark under a new name:

    ```bash
    sed 's/RUN_NAME/tune-a/' /tmp/guidellm-job.yaml | oc apply -n arc-astro -f-
    oc logs -f job/guidellm-tune-a -n arc-astro
    ```

    From 8 users on, requests now wait: `num_requests_waiting` goes up, TTFT p95 jumps and throughput drops, even though ITL for the running requests may improve. At 8 users the TTFT median barely moves, because half the requests still start at once: the waiting shows in the p95.

## 🎛️ Tune B: KV cache memory

The KV cache holds attention state for every running sequence. Less memory means fewer sequences fit and vLLM must queue or preempt.

1. Remove the batch cap and give vLLM less GPU memory:

    ```bash
    oc patch inferenceservice stella -n arc-astro --type merge -p '{"spec":{"predictor":{"model":{"args":["--gpu-memory-utilization=0.50"]}}}}'
    ```

2. In the new pod's log, compare the reported KV cache size (in tokens) and maximum concurrency with the baseline:

    ```bash
    oc logs -n arc-astro -l serving.kserve.io/inferenceservice=stella -c kserve-container --tail=-1 | grep -E 'KV cache size|Maximum concurrency'
    ```

    On an L4 the cache drops from about 64,000 tokens to about 9,900. Each benchmark request needs about 800 tokens (512 in, 256 out), so roughly 12 requests fit at once.

3. Benchmark again with `sed 's/RUN_NAME/tune-b/' /tmp/guidellm-job.yaml | oc apply -n arc-astro -f-` and record the results. Up to 8 users nothing changes, because 8 requests still fit. At 16 users they no longer do: `kv_cache_usage_perc` climbs towards 1, requests wait, `vllm:num_preemptions_total` rises, and ITL p95 and throughput get worse. On 30-second runs TTFT may barely move.

## 🏁 Tune C: pick ARC's settings

Choose the settings that give Astronomy the best experience **without** starving other tenants on the same time-sliced GPU, apply them, and run a final benchmark. Discuss with your neighbour:

- What is the most users one shared GPU can serve before TTFT exceeds 2 seconds?
- Would ARC be better served by a dedicated GPU, a MIG slice, or a second replica with llm-d?

Reset Stella to the runtime defaults when you are done:

```bash
oc patch inferenceservice stella -n arc-astro --type json -p '[{"op":"remove","path":"/spec/predictor/model/args"}]'
```

## 🧩 Optional: compare against llm-d

Redeploy `stella-llm-d` with steps 1–5 of the optional llm-d section in Lab 5.2 (stop Stella, open the gateway to `arc-astro`, apply `assets/stella-llm-d.yaml`, scale to two replicas), then run the same GuideLLM job with `target` set to the `LLMInferenceService` URL (`oc get llminferenceservice stella-llm-d -n arc-astro -o jsonpath='{.status.url}'`) and model `stella-llm-d`. Compare throughput at 8 users with the single-replica baseline.

On a single time-sliced GPU, expect llm-d to be **slower**: in a test run it delivered about 90 output tokens/s at 8 users against about 180 for the baseline. The two replicas take turns on the same GPU, so ITL roughly doubles, and each has a much smaller KV cache. With one GPU per replica, the same comparison came out in llm-d's favour (about 200 against 180). More replicas only add capacity when they add GPUs. Prefix-cache-aware routing helps most when many requests share a long system prompt; try a dataset with a shared prefix to see it. Clean up afterwards with step 6 of the same section.

## 🧪 Check your understanding

- TTFT rose sharply at 8 users but ITL barely changed. What does that tell you?
- Which vLLM metric would you alert on to catch Stella saturating before users complain?

**Congratulations!** 🎉 You measured, tuned and made a sizing recommendation with numbers behind it. That completes the core workshop. If time allows, continue with the stretch module on distributed training.
