# F2-T4 Position Base-only Difficulty Screen Protocol

Status: `F2_T4_PROTOCOL_LOCKED_NOT_EXECUTED`

The screen is frozen to suite order `[libero_spatial_swap, libero_goal_swap]`, task IDs 0–5, and init-state rows 0–5: 72 Base-policy episodes total. Policy seed is 0, execution prefix is 10, and maximum steps are 400.

Every episode records its official task-definition and Position init-state identities, terminal result, steps, decisions, provider calls, pose clipping, action rejection, infrastructure status, action sequence, final closure/observation, and failure/contact signals. Each episode is committed as an atomic bundle. The formal screen manifest is created only after 72 complete bundles.

Eligibility is Base success 20–70%, preferred 30–60%, at least four failures, zero infrastructure failures, and zero action rejections. Selection minimizes distance to 45%, then uses frozen suite order and lower task ID. Candidate outcomes are unavailable and cannot influence selection.
