#!/bin/bash
# Removes everything the Lab 7.1 drills created and starts Stella again.
oc delete inferenceservice stella-xl stella-long -n arc-astro --ignore-not-found
oc delete inferenceservice jobcast-canary -n arc-ops --ignore-not-found
oc delete job climate-render -n arc-climate --ignore-not-found
oc delete networkpolicy allow-astro-to-jobcast -n arc-ops --ignore-not-found
oc annotate inferenceservice stella -n arc-astro serving.kserve.io/stop- 2>/dev/null || true
