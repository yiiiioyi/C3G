# LIBERO-Plus Fallback Preflight

Status: `FALLBACK_PREFLIGHT_BLOCKED`

This is a read-only preparation artifact. No source, assets, package, simulator, policy, or
candidate experiment was installed or run.

## Locked evidence

- Official repository: `https://github.com/sylvestf/LIBERO-plus`
- Observed main HEAD: `4976dc30028e805ff8094b55501d532c48fec182`
- Official asset dataset: `Sylvest/LIBERO-plus`
- `assets.zip`: 6,395,849,578 bytes; published LFS SHA256
  `96764a4bfbdaea98d4411598caeab235458318fe0f549611b93d1a323027b3cf`
- C3G scope remains Layout and Robot Initial State only.

## Why execution is blocked

The code repository exposes no confirmed LICENSE file. The asset dataset revision is not pinned,
although its current asset blob hash is known. The official installation procedure asks users to
remove existing LIBERO, install system packages, and use an editable install; all three conflict
with C3G's isolated and non-invasive boundary. The requirements also include `usd-core>=25.5`
instead of an exact pin.

Execution therefore requires a separately authorized F2 protocol that resolves license and dataset
identity, approves the material 6.4 GB asset acquisition and dependency strategy, and creates a new
worker. Exact restore must pass before Base screening, and Opportunity must pass before Selector or
Critic training.
