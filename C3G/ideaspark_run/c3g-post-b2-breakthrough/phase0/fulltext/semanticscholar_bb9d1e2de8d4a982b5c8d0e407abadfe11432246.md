# Closed-Loop Open-Vocabulary Mobile Manipulation with GPT-4V

paper_id: semanticscholar:bb9d1e2de8d4a982b5c8d0e407abadfe11432246
tier: T2
source_used: html_arxiv
warning: none

## Intro

Developing autonomous robots capable of understanding, navigating, and manipulating objects in unknown real-world environments has been a central focus of robotics research. Recent advances in large foundation models
[
4
,
1
,
21
,
19
]
, particularly in aligning machine perception with natural language in an open-vocabulary, zero-shot manner, have sparked even more ambitious goals. One such goal is the task of
Open-Vocabulary Mobile Manipulation
(
OVMM
), which evaluates a robot’s ability to follow natural language instructions to perform tasks such as navigation and mobile manipulation. However, such expectations bring significant challenges:
•
The demand to
perceive and understand unstructured, complex 3D environments
and to align them with natural language for task-oriented planning and reasoning.
•
The difficulty of
closed-loop replanning
for failure recovery using environmental feedback to successfully
execute long-horizon tasks
in mobile manipulation.
Addressing the first challenge requires robotic systems to effectively structure and ground their understanding of the 3D environment for reasoning, while the second challenge demands robust systems that can effectively diagnose failures and efficiently recover from different types of errors for reliable planning and execution.
Figure 1
:
Overview of COME-robot’s system.
Given a task instruction, COME-robot employs GPT-4V for reasoning and generates a code-based plan. Through feedback obtained from the robot’s execution and interaction with the environment, it performs closed-loop replanning and iteratively updates the subsequent plan or recovers from failures, ultimately accomplishing the given task.
Traditional closed-loop replanning systems
[
8
,
5
]
rely on predefined symbolic logic for reasoning and replanning, grounding input observations (
e.g.
, images or point clouds) to pre-defined logical symbols and predicates for reasoning. This design significantly restricts the adaptability of robotic systems in open-ended real-world scenarios, where robots must plan in unseen situations. Large Language Models (
LLM
s) provide promising approaches
[
12
,
30
,
17
,
11
,
25
]
to enhancing robots’ ability to elucidate failures, propose corrections, and devise new plans based on textual environmental feedback. With code generation capabilities
[
15
,
24
]
, these models can interface task planning with actual execution by leveraging API functions for robots’ primitive actions. Vision-Language Models (
VLM
s) further extend these abilities by enabling open-vocabulary understanding of raw visual observations from robot sensors
[
21
,
7
]
. However, the applicability of this stream of approach remains largely confined to tabletop settings, where the challenge of partial observability during environment exploration and understanding are mostly unaddressed. This limitation reduces the effectiveness of current closed-loop replanning mechanisms in open-ended, real-world environments, particularly for long-horizon mobile manipulation tasks.
To address the challenges of
OVMM
and the limitations of existing methods, we propose COME-robot (
C
losed-loop
O
pen-vocabulary
M
obil
E
Manipulation), the first closed-loop robotic system that integrates GPT-4V
[
19
]
with robust robotic primitive actions for real-world
OVMM
. The model framework of COME-robot is illustrated in
Fig.
1
. Building upon prior practices that use
Vision Language Model
(
VLM
)s for planning, we introduce two key innovations in COME-robot to address the limitations of existing methods: (i)
a multi-level open-vocabulary perception and situated reasoning module
for effectively exploring the environment, organizing environment information, translating human instructions to different levels of goals within the scene, and identifying the corresponding target objects, and (ii)
an iterative closed-loop feedback and restoration mechanism
that identifies failures in task planning and robot execution, considers dependencies between modules (
e.g.
, navigation and local manipulation), and traces the causes of failures across different modules for failure recovery. To evaluate our design, we conduct comprehensive real-robot experiments in a real-world bedroom involving 8 challenging
OVMM
tasks, demonstrating that COME-robot significantly outperforms existing
LLM
-based robotic systems in all tasks. We further provide detailed analyses to identify common failure modes of the system and offer a holistic view on COME-robot’s ability to recover from failures.
In summary, our contributions are:
1.
We present COME-robot, the first closed-loop robotic system capable of open-ended reasoning, navigation, manipulation, and failure recovery for long-horizon
OVMM
in complex real-world environments.
2.
We propose two key modules (i) the open-vocabulary perception and reasoning module, which enables effective interpretation of human instructions as goals with varying granularity in complex real-world environments, and (ii) the closed-loop feedback and recovery module, which autonomously manages planning and execution failures, performing multi-level backtracking to ensure efficient and effective failure recovery.
3.
We conduct comprehensive real-robot experiments, demonstrating that our design significantly outperforms existing state-of-the-art methods. Additionally, we offer extensive discussions on emergent robot behaviors, such as failure recovery, exhibited by COME-robot.

## Method

Figure 2
:
COME-robot’s planner has two key designs:
Open-Vocabulary Perception and Reasoning
and
Closed Loop Feedback and restoration
. The former helps the robot ground open-ended instructions in real environment, and the latter
guarantees task’s completion. Actions to be executed as reasoned by GPT-4V are highlighted in
blue
, identified failures are highlighted in
red
, and analysis after observation or verification are highlighted in
green
.
In this section, we detail COME-robot’s approach to closed-loop, open-vocabulary mobile manipulation. Utilizing GPT-4V with robust robotic primitive actions as a foundation, we elucidate on two key modules of COME-robot: (i) the multi-level open-vocabulary perception and situated reasoning module (
Section
III-A
), and (ii) the closed-loop feedback and restoration mechanism (
Section
III-B
). We provide an illustrative overview of our framework in
Fig.
2
. Additionally, we provide an overview of the system prompt and implementation in
Section
III-C
. Please refer to the
supplmentary
on our website for full prompts and additional implementation details.
III-A
Open-Vocabulary Perception and Situated Reasoning
Environment Explorer
To address the innate complexity of large scenes in the mobile manipulation setting, we propose to organize the exploration and understanding of environments at the three different levels:
•
Global-level perception
: When entering an unknown environment, COME-robot first activates global-level perception. This stage of perception uses the robot’s mobile base with a frontier-based exploration strategy to scan the environment and build a global object map of large furniture items. For each object, COME-robot records its category, location, merged point cloud, visual features, and language description.
•
Local-level perception
: After building the global object map, COME-robot reasons about potential target regions following human task instructions. We leverage GPT-4V’s commonsense reasoning ability for locating the target object (
e.g.
, cup should be on table). Once the target region is identified, COME-robot navigates to that area (
e.g.
, table) and starts constructing a local object placement map of small objects on large receptacle objects for future interactions. Notably, we employ SAM-2
[
23
]
for tracking object status and re-execute local-level perception during task execution if object positions are altered.
•
Object-level perception
: In this stage, COME-robot captures close-up images of potential target objects in the area and utilizes GPT-4V to extract fine-grained object attributes for future reasoning and goal identification.
Goal Reasoner
After exploring the scene following the natural language task instruction, we identify the goal object by instructing GPT-4V to reason out the target objects. This process involves commonsense reasoning on object functionality and availability for task execution. For example, as shown in
Fig.
2
, COME-robot observes two cups on the table and infers that the second cup, being empty, is more suitable for pouring water and therefore passes out a function call for grasping the second cup.
III-B
Closed Loop Feedback and Restoration
Status Verifier
The status verifier comprises two components: feasibility verification and success verification. Feasibility verification assesses whether the task can proceed or if a rollback is required, using perception feedback from the multi-level environment explorer and the
VLM
dialogue context. For example, when no empty cup is found on the current table, COME-robot will roll back to search for another table that might have one. Success verification evaluates whether the robot’s execution is successful using multi-modal feedback, including the object images captured by the wrist camera before and after execution, as well as feedback from the applied action function calls. It also analyzes the cause of failure to determine the appropriate recovery level (
e.g.
, plan or execution).
Plan Restorer
To recover from unfeasible situations that require a rollback, as well as various execution and perception failures, we propose a hierarchical recovery mechanism to ensure task progress. This mechanism aligns with the hierarchical structure of the environment explorer.
•
Object-level recovery
: When COME-robot encounters a manipulation failure, it first initiates object-level recovery by re-attempting the manipulation action. For instance, if a grasp failure is detected, the robot will adjust to a different grasping pose and try again. If the object has moved during failed attempts, the status verifier compares images captured before each attempt to reason that the object has shifted. In such cases, COME-robot rolls back to higher level recovery.
•
Local-level recovery
: When object-level recovery is insufficient for successful execution, such as when objects move during the task, the local-level recovery mechanism relocates and reclassifies the target object by updating the local object map and executing a new action. For instance, as shown in
Fig.
2
, COME-robot successfully relocates and grasps the cup.
•
Global-level recovery
: When the plan becomes unfeasible at the current state, or if the robot is unable to interact with the target object from its current position, as verified by the status verifier, COME-robot initiates global-level recovery. In this phase, COME-robot navigates to a new target position, seeking alternative furniture or better access to the target object, allowing it to reattempt the task under improved conditions.
Figure 3
:
A snapshot of COME-robot’s system prompt.
III-C
Implementation Details
Prompt
We prompt GPT-4V for planning and failure recovery. As shown in
Fig.
3
, the system prompt consists of task description, feedback handling, details about robot setup and skills library, response guidelines and useful
tips.
The prompt and user query are fed into GPT-4V, which generates Python code for robot to execute.
Primitive Actions as APIs
We identify a library of primitive actions necessary for COME-robot to solve the
OVMM
task in the closed loop. We categorize them into two types of APIs and detail our design choice in the following.
Perception APIs
We design perception APIs
explore_global
and
explore_local
for constructing the global and local object map, respectively. To provide GPT-4V with visual feedback, we introduce an additional API
report_observation
that captures a 2D image using the robot’s wrist camera.
Execution APIs
For navigation, we define an API
navigate
that drives the robot to approach an object that appears in the global object map. In terms of manipulation, we design a
grasp
API that commands the robot to grasp an object based on observed object point cloud, and a
place
API that allows the robot to place the object in hand on a receptacle or at a certain location.
Real-robot Setup.
We use a mobile manipulator that comprises four major components: (i) A four-wheeled differential drive mobile base equipped with an RGB-D camera, a Lidar and an IMU unit; (ii) A 7-DoF Kinova Gen3 robot arm with a Robotic parallel gripper and a RGB-D camera on its wrist.
