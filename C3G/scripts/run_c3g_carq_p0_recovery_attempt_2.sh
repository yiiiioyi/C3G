#!/usr/bin/env bash
set -euo pipefail

# Versioned attempt-2 launcher. Scientific behavior is delegated unchanged to
# the frozen experiment script; no activation, policy import, service call, or
# retry is performed here.
readonly C3G_P0_PYTHON="/home/yixiuhong/.conda/envs/lerobotpi0/bin/python"
readonly C3G_P0_SCRIPT="/home/yixiuhong/C3G/scripts/run_c3g_carq_p0.py"

if [[ ! -x "${C3G_P0_PYTHON}" ]]; then
  echo "FAIL_CLOSED: frozen interpreter is unavailable" >&2
  exit 40
fi

if [[ $# -ne 1 ]]; then
  echo "usage: $0 {preregister|run|validate}" >&2
  exit 41
fi

case "$1" in
  preregister|run|validate)
    exec "${C3G_P0_PYTHON}" "${C3G_P0_SCRIPT}" "$1"
    ;;
  *)
    echo "FAIL_CLOSED: unsupported mode" >&2
    exit 42
    ;;
esac
