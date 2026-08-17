# C3G Frozen PI0.5 Policy Service Source Audit

Audit date: 2026-07-13 (Asia/Shanghai)

## Finding

The existing process PID `2108359` is a bounded, one-shot GhostGuard terminal
pilot. It is not an HTTP policy service: it has no `8765` listener and its
command invokes `scripts/run_p2_3_terminal_pilot.py`, not an HTTP server. This
deployment does not modify, stop, or reuse that process.

## Exact terminal-pilot inference source

- Interpreter: `/home/yixiuhong/.conda/envs/lerobotpi0/bin/python`
- Working directory: `/home/yixiuhong/ghostguard`
- Checkpoint: `/home/yixiuhong/outputs_old_backup/pi05_libero_finetune/checkpoints/050000/pretrained_model`
- Policy class: `lerobot.policies.pi05.modeling_pi05.PI05Policy`
- Runtime loader: `/home/yixiuhong/ghost_gripper_experiments/libero_runner.py`
- Runtime loader SHA256: `c06999533c688a6cb32515be2e6fa90517105cf49c1eecd09bcea099e9a69718`
- LeRobot source commit: `b18cef2e260a80db6cbe2327140950964c797b46`
- `modeling_pi05.py` SHA256: `772b6f17a899b11285fde3f39a56a3be9c429bcb001941fac5bf5d7723a34413`
- `lerobot/policies/factory.py` SHA256: `79caf2df45cce4d1b1551a156063f2098b5fa29ffc9e3ed62de60fc64d5f1c95`

The pilot calls `PI05Policy.from_pretrained(...).to(device).eval()`, constructs
the checkpoint's processor pipelines with `make_pre_post_processors`, applies
the LeRobot LIBERO environment processor, calls
`policy.predict_action_chunk(batch)`, and then applies the frozen policy
postprocessor.

## Observation and action path

1. Raw LIBERO images and robot state are converted to LeRobot's nested
   `pixels` / `robot_state` representation.
2. `preprocess_observation` converts uint8 HWC images to float32 BCHW and
   preserves nested robot state tensors.
3. `LiberoProcessorStep` flips the images by 180 degrees and forms the 8-D
   state `[eef position (3), eef axis-angle (3), gripper qpos (2)]`.
4. The checkpoint preprocessor renames camera features, batches, applies
   quantile normalization, tokenizes the instruction, and moves tensors to the
   configured device.
5. PI0.5 returns a 50-step, 7-D raw action chunk; the checkpoint
   postprocessor applies the recorded action unnormalizer.

The authoritative configuration proves:

- architecture: `pi05` (`paligemma_variant=gemma_2b`,
  `action_expert_variant=gemma_300m`);
- action dimension: 7;
- chunk size: 50;
- policy execution steps recorded in the checkpoint: 10;
- inference diffusion/flow steps: 10;
- normalization mapping: visual identity, state quantiles, action quantiles;
- terminal-pilot control mode: relative OSC, exposed to C3G as `eef_delta`.

## Current terminal-pilot command

```text
/home/yixiuhong/.conda/envs/lerobotpi0/bin/python scripts/run_p2_3_terminal_pilot.py --pilot-lock manifests/p2_3_repeat12_protocol_lock_manifest.json --branch-plan plans/p2_3_tier1_repeat2_plan.csv --state-csv results/protocol_v2_12_paired_counterfactual_advantage_and_regret_control_dev_20260711/task_p2_1_state_selection/P2_1_CAUSAL_CEILING_STATES.csv --candidate-manifest results/protocol_v2_12_paired_counterfactual_advantage_and_regret_control_dev_20260711/task_p2_2_hybrid_candidates/full20/P2_2_CANDIDATE_MANIFEST.csv --seed-registry results/protocol_v2_12_paired_counterfactual_advantage_and_regret_control_dev_20260711/task_p1_3_common_random_seed_scheduler/common_random_seed_registry.csv --output-dir results/p2_3_terminal_tier1/repeat2 --lerobot-src /home/yixiuhong/lerobot_src/src --policy-path /home/yixiuhong/outputs_old_backup/pi05_libero_finetune/checkpoints/050000/pretrained_model --device cpu --threads 4 --suite libero_90 --observation-size 360 --control-mode relative --max-episode-steps 400 --execution-horizon 20 --terminal-tier tier1_repeat2
```

Its environment fixes `CUDA_VISIBLE_DEVICES=""`, four CPU threads and offline
Hugging Face/Transformers/Datasets operation. The service deployment is a new,
separate user-managed process and repository.

## Checkpoint and processor evidence

- `model.safetensors`: 7,473,096,344 bytes; SHA256
  `279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c`.
  The full file was independently streamed and hashed on 2026-07-13; it exactly
  matched the prior locked terminal-pilot manifest.
- `config.json`: SHA256
  `ed85256aba86b2fb7d7bf5b790364e9d250f09a91403fc79a9118990ff61a917`.
- `train_config.json`: SHA256
  `57c3b961f305f791e093b6d507ba5e9691a2274668ce349d741083b34ef8e784`.
- Preprocessor bundle SHA256:
  `f686c160c2004c981c09ef38e85cd2eb84fe9d1f7270d7931b7c85576595dd6f`.
- Postprocessor bundle SHA256:
  `7a52cdcfbc09b2cd62f44988216c04da56b85ffccaea5534ac34c778c6c75a43`.
- Quantile normalization bundle SHA256:
  `e2007a17900c64a3992f8a3af45169815466131f6fcace8281e15db30cc22b37`.

## C3G contract audit

The implemented endpoints are exactly `GET /health`, `GET /identity`, and
`POST /actions`. The action request carries the C3G request schema, base64
observation bytes, their SHA256, instruction, deterministic seed, request ID,
and the exact expected identity. The response echoes request ID and observation
SHA and returns finite raw/postprocessed `[50,7]` chunks bound to the same
identity. Duplicate request IDs with different payloads are rejected.

The existing C3G determinism script uses a registered non-JSON sentinel rather
than a real observation. The service handles only that exact sentinel via a
clearly labelled synthetic zero-observation model inference; it does not use
that path for collection. Real C3G stable-observation JSON is decoded strictly
and passed through the authentic PI0.5 preprocessing path.

