# F1-R1 T0 Evidence Lock

Status: `EVIDENCE_LOCK_PASS`

Captured at `2026-07-15T15:42:23+08:00` from clean C3G commit
`c4042df6b0f4bcf33c61ed32e1c0a29050cb11d5`.

## Preserved failed gate

- Report SHA256: `626bbf7bddfa59c08b9c139d139e5c440e5939ce66f27c357690a3feb7da9785`
- Manifest file SHA256: `cb665e519c3f3b8a285035797979033e06330a817d29f6e8eae3600a948fe127`
- The directory `outputs/libero_pro_restore_gate_20260715` was read only and was not
  deleted, renamed, or overwritten.

## Frozen policy service

- `GET /health`: HTTP success; `status=healthy`, `policy_loaded=true`,
  `policy_protocol_version=c3g_frozen_policy_v3`.
- `GET /identity`: HTTP success; registered response identity SHA256 remains
  `ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64`.
- Service PID was `656874`; `service_started_by_c3g=false`.
- C3G did not modify or restart the service and did not request inference.

The complete captured responses are in `F1_R1_T0_RAW_EVIDENCE.json`.
