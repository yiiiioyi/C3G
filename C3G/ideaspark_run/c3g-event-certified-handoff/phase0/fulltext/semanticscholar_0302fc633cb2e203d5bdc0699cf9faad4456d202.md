# A Factory-Floor Deployment Case Study of VLA Pipelines for Industrial Packaging Task: Workflow, Failures, and Lessons

paper_id: semanticscholar:0302fc633cb2e203d5bdc0699cf9faad4456d202
tier: T2
source_used: html_arxiv
warning: none

## Intro

Vision-Language-Action (VLA) models
[
4
,
6
,
1
,
3
]
have recently emerged as promising general-purpose robot policies, with impressive demonstrations across a wide range of manipulation tasks.
However, many of these results are reported in controlled lab settings, where scenes, objects, and success criteria are more forgiving than in production environments.
In contrast, factory-floor deployment imposes stringent operational constraints—throughput, robustness to occlusion, low latency, safe execution, and tight downstream quality requirements, that can expose brittle behaviors even when lab performance looks strong.
As a result, despite rapid progress in foundation models for robotics, the gap between successful lab demonstrations and production-ready behavior in industrial settings remains significant.
Recent efforts have begun to study this gap more directly. Wang et al.
[
7
]
evaluate
π
0
\pi_{0}
in the wild over more than 300 zero-shot real-world manipulation trials, revealing both promising general-purpose capabilities and important practical failure modes.
Likewise, LeRobot’s shirt-folding system
[
5
]
demonstrates that high performance on a challenging deformable-manipulation task is possible when the entire pipeline from data collection to deployment is carefully engineered.
While these results are encouraging, they do not fully address the realities of industrial production tasks, where integration with upstream and downstream processes, safety practices, and runtime constraints can make dependable operation substantially more demanding.
Figure 1:
Overview of the seasoning task and the steps to complete the task.
This gap motivates the present study. Rather than asking whether a foundation model can generalize across many tasks, we focus on a narrower but practically important question: what does it take to adapt a pretrained VLA model for a single industrial task, and what limits its reliability during real deployment?
In particular, we consider only task-specific fine-tuning and do not address pretraining.
Our goal is to characterize the concrete effort required to narrow the deployment gap on a factory floor, including how much task data is needed for fine-tuning, how data should be collected iteratively to address observed failures, and what additional challenges arise during actual deployment.
We study these questions through a real factory packaging use-case.
The goal is to pick a transparent accessory bag containing a user manual and an industrial connector cable from a bin with a pile of similar bags and insert it into the available cavity of a cardboard package that already contains the primary product as shown in Figure
1
.
While the task is simple to describe, meeting production requirements is challenging in practice.
Key difficulties include singulating a transparent bag from clutter, handling variation in grasp points arising from different bag orientations, and ensuring that the contents of the bag settle inside the package cavity rather than on top of the packed product.
In addition, the final packed state must satisfy a strict downstream requirement: the accessory bag and its contents must not protrude above the product surface, since the package must close flat after insertion.
Together, these task-specific constraints make the packaging task a useful case study for examining the practical bottlenecks that arise when fine-tuning and deploying a VLA policy on the factory floor.
Building on this task setting, we report a real factory-floor deployment study on adapting a pretrained VLA policy to an industrial packaging task.
Our contributions are:
1.
Factory-floor deployment study and workflow:
an end-to-end account of adapting a pretrained VLA to an industrial packaging task, detailing the iterative onsite workflow (rollouts, failure analysis, targeted data collection, curation, and fine-tuning) and the practical considerations that drove key design decisions.
2.
Failure taxonomy:
a qualitative and quantitative analysis of common failure modes observed during factory-floor evaluation.
3.
Lessons learned from industrial VLA deployment:
deployment-driven takeaways that generalize beyond our setup, covering teleoperation, data curation and runtime engineering.

## Method

For our experiments, we used a pair of UR7e robots equipped with Robotiq 2F-85 grippers. Custom 3D-printed fingertips were installed on the gripper to make it easier to manipulate the plastic bags.
Additional light panels were installed to ensure controlled lighting conditions in the work-cell.
To further reduce the environmental variance, we installed additional fixtures to keep the cardboard box and bin in a fixed position.
For data collection, we used the tracking from a Meta Quest 3 to control the end-effector pose of the robots. A significant amount of effort was spent on refining the teleoperation stack such that it was smooth, responsive, and safe. This included the implementation of features such as interpolation of lower frequency commands to high frequency commands that the robots expect (500hz for URs), impedance control for compliance, and motion planning with collision avoidance for safety.
Image observations were captured through the wrist-mounted cameras on the robot arms and an additional base camera mounted on the work-cell.
All rollouts were run on a Siemens Industrial PC (IPC) equipped with an RTX 5090 GPU. We also implemented asynchronous inference with real-time chunking
[
2
]
, which we found was critical for ensuring the trained policies run smoothly and accurately.
