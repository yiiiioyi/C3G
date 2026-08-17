# LIBERO-PRO Installation Audit

Status: `LIBERO_PRO_INSTALLATION_AUDIT_PASS`

Audit SHA256: `d678c8f413813285886b7332e5dbb49af7e55ff36907a25e61d4fc3811cee10c`

Benchmark identity SHA256: `0559fc9294068ba34cb0f7635b15ca021e9a34c790e4bbf3dbf40ff06f103727`

## Locked official sources

- Code: `https://github.com/Zxy-MLlab/LIBERO-PRO` at commit `eafdb809426b13153aa1e4c42d6601844217dfec`.
- Git tree: `afa43e29238aab2e4bca08af028602291012494f`; checkout clean and unmodified.
- Dataset: `zhouxueyang/LIBERO-Pro` at revision `3a33dc4cfbea7ff5eac6764e9c557500972b6259`.
- Selected scope: `libero_spatial_swap` and `libero_goal_swap`, 20 BDDL plus 20 init files.
- Selected data: 42 files / 152906 bytes,
  including the dataset README and `.gitattributes` provenance files.
- Demonstrations downloaded: **no**.

Code is MIT. The official repository README explicitly assigns datasets CC-BY-4.0, while the
Hugging Face metadata tag says MIT. Both are recorded; C3G applies the stricter explicit
CC-BY-4.0 attribution requirement rather than silently choosing the looser tag.

## Isolation and packaging finding

The official checkout's `setup.py` returns no packages because the outer `libero/` directory has
no `__init__.py`. A direct editable install is therefore not treated as a reliable package entry.
C3G did not patch the official source or overwrite the existing environment. The accepted T2
entry is an isolated benchmark subprocess with an explicit source root and runtime config:

- code root: `/home/yixiuhong/c3g_benchmarks/LIBERO-PRO`
- data root: `/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA`
- runtime config: `/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-RUNTIME/config.yaml`
- bootstrap suites: `{"libero_goal_swap": 10, "libero_spatial_swap": 10}`

## Dependency audit

| Package | Official pin | Available version | Exact |
|---|---:|---:|---:|
| `numpy` | `1.22.4` | `2.2.6` | no |
| `robosuite` | `1.4.0` | `1.4.0` | yes |
| `bddl` | `1.0.1` | `1.0.1` | yes |
| `gym` | `0.25.2` | `None` | no |
| `cloudpickle` | `2.1.0` | `3.1.2` | no |
| `opencv-python` | `4.6.0.66` | `4.13.0.92` | no |
| `hydra-core` | `1.2.0` | `1.3.2` | no |
| `easydict` | `1.9` | `1.13` | no |

`robosuite==1.4.0` and `bddl==1.0.1` match exactly. Other training/utility pins drift from the
upstream Python 3.8 recipe, so runtime compatibility is not inferred here. It remains a strict
F1-T3 simulator/adapter/restore gate.

No simulator, policy, service, candidate generator, selector, Critic, or experiment ran in T2.
