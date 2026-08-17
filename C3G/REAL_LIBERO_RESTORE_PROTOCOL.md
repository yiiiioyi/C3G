# Real LIBERO Restore Protocol

## Scope

This protocol is the R1 gate for C3G-Sim. It uses one real LIBERO task, two
fixed init-state parents, two deterministic safety-validated actions, and three
repeats per action. It never imports or calls a policy.

The C3G snapshot is an independent implementation informed by the audited v2.9
closure design. It does not import sibling code and does not call the incomplete
legacy `libero_runner.restore_state` path.

## CPU renderer

The host has no `libOSMesa`, so `MUJOCO_GL=osmesa` cannot import PyOpenGL.
Robosuite's EGL backend also interprets the explicitly empty
`CUDA_VISIBLE_DEVICES` as a device list and therefore cannot satisfy the C3G CPU
guard. The registered substitute is an ephemeral foreground `xvfb-run` display
with Mesa software GLX:

```text
MUJOCO_GL=glx
PYOPENGL_PLATFORM=glx
LIBGL_ALWAYS_SOFTWARE=1
MESA_LOADER_DRIVER_OVERRIDE=llvmpipe
CUDA_VISIBLE_DEVICES=""
```

MuJoCo offscreen `offsamples` is fixed to zero and the render context is rebuilt
when the setting changes.

## Required closure

Every snapshot must contain non-empty sections for simulator state, mutable model
state, controller state, robot history, wrapper timing, observable sampling,
task-specific state, environment RNG/seed, and renderer configuration. Missing
sections are `REAL_RESTORE_BLOCKED`; they cannot be inferred.

## Exact comparisons

Each repeat records and compares:

- initial and final full closure hashes;
- initial and final observation byte hashes;
- binary LIBERO task progress and terminal success;
- contact, robot-collision and non-finite-state signals;
- executed action-prefix hash and length.

Progress tolerance is registered as zero. Any inconsistency produces
`REAL_RESTORE_FAIL`; tolerance cannot be changed after seeing results. Only an
all-exact report authorizes the real Fresh Lineage stage.
