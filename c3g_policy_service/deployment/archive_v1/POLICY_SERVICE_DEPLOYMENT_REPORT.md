# C3G Frozen PI0.5 Policy Service Deployment Report

Final status: `POLICY_SERVICE_READY_FOR_C3G`

Deployment date: 2026-07-13 (Asia/Shanghai)

## Unique deployment endpoint

- Hostname: `gpu03`
- Host IPs observed: `172.19.164.160`, `192.168.10.1`, `172.30.22.219`,
  `172.17.0.1`, `172.18.0.1`
- Authoritative client endpoint: `http://127.0.0.1:8765`
- Bind address: `127.0.0.1`
- Port: `8765`
- Port mapping: none; this is a host process, not a container
- Network namespace: host and service both `net:[4026531840]`
- Listener evidence: `127.0.0.1:8765`, PID `963750`, Python fd `68`

No other port or endpoint was scanned or accepted.

## Persistent process evidence

- Service PID: `963750`
- Parent tmux server PID at validation: `3822272`
- Persistent session: `c3g_pi05_service_8765`
- Process start: `Mon Jul 13 21:04:07 2026`
- Working directory: `/home/yixiuhong/c3g_policy_service`
- Interpreter/Conda environment:
  `/home/yixiuhong/.conda/envs/lerobotpi0/bin/python`
- Physical CUDA device: GPU index 2,
  `GPU-eb22e795-17aa-d14d-4ed6-dff343fbaaeb`, NVIDIA A100-SXM4-40GB
- Service process GPU allocation at final validation: 7,970 MiB
- Log path:
  `/home/yixiuhong/c3g_policy_service/logs/policy_service_8765.log`
- Service code repository commit:
  `c931b7908bbf11f4e70ea1c518d7a4ea80e4aa55`
- Runtime config SHA256:
  `bd8da6de58db23483939334dc9e06104e05f5a088cad4a317ea4a9bc5cf4f6b7`
- Deployment identity SHA256:
  `88cfb8dac7ce26523fe5eb715f8683b38ed69fa7217319fa3be6018445e05559`

Exact persistent start command:

```bash
tmux new-session -d -s c3g_pi05_service_8765 "cd /home/yixiuhong/c3g_policy_service && export CUDA_VISIBLE_DEVICES=2 C3G_DEVICE=cpu OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 TOKENIZERS_PARALLELISM=false HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_DATASETS_OFFLINE=1 CUBLAS_WORKSPACE_CONFIG=:4096:8 && exec /home/yixiuhong/.conda/envs/lerobotpi0/bin/python -u server.py --config deployment/runtime_service_config.json --identity deployment/FROZEN_POLICY_DEPLOYMENT_IDENTITY.json >> logs/policy_service_8765.log 2>&1"
```

The service is user-managed deployment infrastructure. C3G did not start the
service and never loaded the local policy.

## Immutable policy identity

- Checkpoint:
  `/home/yixiuhong/outputs_old_backup/pi05_libero_finetune/checkpoints/050000/pretrained_model`
- Checkpoint revision:
  `model.safetensors@sha256:279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c`
- Checkpoint SHA256:
  `279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c`
- Preprocessor bundle SHA256:
  `f686c160c2004c981c09ef38e85cd2eb84fe9d1f7270d7931b7c85576595dd6f`
- Postprocessor bundle SHA256:
  `7a52cdcfbc09b2cd62f44988216c04da56b85ffccaea5534ac34c778c6c75a43`
- Normalization identity:
  `lerobot-quantiles-sha256:e2007a17900c64a3992f8a3af45169815466131f6fcace8281e15db30cc22b37`
- Action space: `eef_delta`
- Action dimension: 7
- Chunk size: 50
- Protocol: `c3g_frozen_policy_v1`

Every mandatory field in the authority JSON is `PROVEN`. The 7.47 GB model was
independently streamed and hashed in full, and its digest exactly matched the
locked GhostGuard terminal-pilot manifest.

## Endpoint validation

Host-local validation:

```text
GET /health   -> HTTP 200, status=healthy, policy_loaded=true
GET /identity -> HTTP 200, exact immutable contract identity
```

C3G CPU-only namespace validation used:

```bash
export CUDA_VISIBLE_DEVICES=""
export C3G_DEVICE=cpu
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
curl --max-time 5 --fail http://127.0.0.1:8765/health
curl --max-time 5 --fail http://127.0.0.1:8765/identity
```

Both curl commands exited 0. The returned service PID was `963750`; identity
exactly matched the authority file.

## Determinism and real-observation validation

The C3G registered contract sentinel was evaluated by the real loaded model on
the explicitly labelled synthetic preflight input. Three distinct request IDs
produced exact hashes:

- observation SHA256: `676667cf6e1e1f96b05ffecc8e02b1024cfa26955fb4ebc509032a46f5289716`
- raw action hash: `157b94e64bb130d311a976b70343822748dfa624dbddd8ba5a290535c6f81e42`
- postprocessed action hash:
  `a825b3ab3bec5c5398b53785fcc1b1e6db729de1be3ae4548ddc615c858e6eec`
- result: `EXTERNAL_POLICY_SERVICE_PASS`

A bounded deployment integration smoke then reset one CPU-only LIBERO state
under the already registered GLX/llvmpipe `xvfb-run` renderer. It did not step
the environment, execute an action, generate candidates, or write a Fresh
Lineage bundle. The 37,371-byte real observation and instruction were sent
three times with unique request IDs:

- observation SHA256: `12c931947359467107f3e496460fa10fb1f408a627849f244557bdac4442beae`
- raw action hash: `c85746e9eca74df524b54e4a39421fc524c6d1c69dfe4ce1dae31ac382d56c49`
- postprocessed action hash:
  `a0b0bf70fb1db13bca6ed71a1aca55ffda8a5a0304a98a6379762e36c5fd2f1c`
- raw/postprocessed shapes: `[50,7]`
- result: `REAL_OBSERVATION_DETERMINISM_PASS`

The service never silently reshapes, clips, changes normalization, or changes
checkpoint identity. It serializes model inference and rejects a duplicated
request ID when its payload differs.

## Preserved diagnostic failures

1. The first optional real-observation attempt used GLX without a display and
   stopped before service inference with `GLFW X11: DISPLAY missing` and
   `mujoco.FatalError: gladLoadGL error`.
2. The next attempt reused `c3g-preflight-0` with a different real payload; the
   service correctly returned HTTP 422 under the duplicate-request-ID rule.
3. The registered C3G GLX/llvmpipe `xvfb-run` path and unique request IDs were
   then used, producing the real-observation PASS above.

These diagnostics did not run actions or research experiments and did not
alter the immutable service identity.

## Boundary and blocker status

- Real PI0.5 loaded: YES
- Persistent listener: YES
- Service healthy and identity exact: YES
- C3G CPU-only namespace access: YES
- C3G started service: NO
- C3G loaded local policy: NO
- Fresh Lineage run: NO
- CCD run: NO
- Opportunity Audit run: NO
- Critic training/evaluation: NO
- External provider other than this local service: NO
- Current deployment blocker: none

The next C3G-side step is the separately controlled S1-D1/S1-D2 authority
audit and config registration. This report does not authorize or execute C3G
Fresh Lineage, CCD, Opportunity, P5, P6, or P7.

