#!/bin/bash
set -e
cd "$(dirname "$0")"
./01_setup.sh && ./02_start.sh && ./03_deploy.sh && ./04_test.sh && ./05_measure.sh | tee FABRIC_BENCHMARK.md
