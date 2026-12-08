#!/bin/bash
# Creates the broken resources for the Lab 7.1 troubleshooting drills. Run as cluster-admin.
set -e
DIR=$(cd "$(dirname "$0")" && pwd)
oc apply -f "$DIR/drill-1-stella-xl.yaml"
oc apply -f "$DIR/drill-2-jobcast-canary.yaml"
oc apply -f "$DIR/drill-3-climate-render.yaml"
oc apply -f "$DIR/drill-5-stella-long.yaml"
echo "Drills 1, 2, 3 and 5 are live. Drill 4 needs no setup."
