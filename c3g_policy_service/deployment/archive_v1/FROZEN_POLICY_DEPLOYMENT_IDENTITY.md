# Frozen PI0.5 Deployment Identity

Status: `IMMUTABLE_POLICY_IDENTITY_PROVEN`

All mandatory identity fields are classified `PROVEN`. No mandatory field is
`MISSING`, `CONFLICT`, `INFERRED_ONLY`, or `UNKNOWN`.

The deployed checkpoint is content-addressed by the independently verified
`model.safetensors` SHA256
`279e884fbdae0f3b5d26d42b50fd26531d3d2b3b5c4140444d680b9b135d087c`.
Its policy type is PI0.5, action dimension is 7, action chunk size is 50, and
the C3G action-space registration is `eef_delta` under the terminal pilot's
proven relative OSC control mode.

Processor identities include both configuration and state artifacts:

- preprocessor bundle: `f686c160c2004c981c09ef38e85cd2eb84fe9d1f7270d7931b7c85576595dd6f`;
- postprocessor bundle: `7a52cdcfbc09b2cd62f44988216c04da56b85ffccaea5534ac34c778c6c75a43`;
- quantile normalization bundle: `e2007a17900c64a3992f8a3af45169815466131f6fcace8281e15db30cc22b37`.

Service code is fixed at commit
`c931b7908bbf11f4e70ea1c518d7a4ea80e4aa55`; runtime configuration SHA256 is
`bd8da6de58db23483939334dc9e06104e05f5a088cad4a317ea4a9bc5cf4f6b7`.
The exact contract subset returned by `/identity` is the
`contract_identity` object in the JSON authority file.

