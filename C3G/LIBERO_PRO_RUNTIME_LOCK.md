# LIBERO-PRO Official Runtime Lock

Status: `OFFICIAL_RUNTIME_LOCK_PASS`

Official commit: `eafdb809426b13153aa1e4c42d6601844217dfec`  
Official tree: `afa43e29238aab2e4bca08af028602291012494f`

## Locked recipe

- Python: `==3.8.13`
- Direct official requirements: 15 exact pins
- Gym / NumPy / robosuite / bddl: `==0.25.2` / `==1.22.4` / `==1.4.0` / `==1.0.1`
- MuJoCo and imageio have no direct repository pin. Their resolved versions must be recorded after installation.

## Evidence conflicts and decisions

- README requests CUDA torch 1.11.0+cu113 stack: **exclude from simulator worker** — C3G CPU-only boundary and simulator adapter does not load local policy.
- README requests pip install -e .: **exclude editable install** — prior exact-source audit found zero packages; use explicit source-root bootstrap.
- no environment.yml or Dockerfile and no direct MuJoCo pin: **do not invent a MuJoCo version; record the isolated resolver result** — official requirements pin robosuite but leave its backend transitive.

The CPU worker will not install CUDA PyTorch, will not load a local policy, and will not run
`pip install -e` against the official source. C3G will retain explicit source-root bootstrap.
