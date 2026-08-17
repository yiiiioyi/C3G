# F0-R2 Final Route Report

Route decision: `INCONCLUSIVE_LOW_DENOMINATOR`

The v3 migration and engineering gates passed through the complete base-only
screen:

```text
v3 service registration = PASS
v3 action contract = PASS
v3 Fresh Lineage = 2 parents / 8 candidates / strict PASS
v3 Real CCD = 24/24 exact branch repeats
v3 closed-loop = 3/3 exact terminal repeats
original failed episode = 3/3 reproducible, HTTP 422 count 0
full F0-T4 = 48/48 episodes, infrastructure failures 0
```

Scientific routing stopped because the preregistered base-failure denominator
was not met:

```text
maximum base failures on any task = 3
minimum required base failures = 4
primary gate task = none
F0-T5 execution-prefix calibration = NOT_RUN_NO_PRIMARY_GATE_TASK
F0-T6 candidate truth audit = NOT_RUN_NO_PRIMARY_GATE_TASK
F0-T7 Opportunity protocol freeze = NOT_RUN_NO_PRIMARY_GATE_TASK
F0-T8 Opportunity pilot = NOT_RUN_NO_PRIMARY_GATE_TASK
G1 / G2_PRE = not evaluable
Critic training authorized = false
```

Route artifacts:

```text
F0_R2_ROUTE_DECISION.json SHA256 = 592c3c1785c4d55ef94d622a4fe2201180492bcc0b6be769be40d6d6efcf2ab1
F0_R2_ROUTE_MANIFEST.json SHA256 = 59c51d38ac4865d06dcd4a77bdf91a87ae308663ba90d8ed9964b0ebb0c9a06d
route manifest recorded SHA256 = ceea5c27d6a6b15eed9ea69f54dc6df44233b47af49780d2071714e8ea8c2e71
source F0-T4 report SHA256 = f401cf08563ecc1c57ea0018b358e6a01ad10fc4243b76104920815cbf9aa315
```

No threshold was relaxed, task 5 was not promoted with only three failures,
and no Opportunity experiment, Critic training, formal held-out run, local
policy load, or service start was performed.
