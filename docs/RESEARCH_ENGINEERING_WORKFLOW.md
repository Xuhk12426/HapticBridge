# Permanent HapticBridge Research and Engineering Workflow

Establish the following workflow as the permanent default for all current and future HapticBridge research, development, debugging, verification and release assignments.

This is a persistent operating instruction, not a temporary task-specific clarification.

## 1. Persist and enforce the workflow

Store this workflow in your persistent memory using the available supported memory mechanism.

Update the root repository `AGENTS.md` to enforce this workflow for all future agents working on HapticBridge, including Codex and delegated subagents.

Before modifying `AGENTS.md`:

- Read all existing instructions.
- Preserve applicable requirements and project-specific constraints.
- Integrate the new workflow without unnecessarily duplicating existing instructions.
- Resolve contradictions explicitly.
- Preserve the user's authority over architectural decisions, scope and release authorization.

Use existing documentation where appropriate. If additional detailed workflow documentation is necessary, link it directly from `AGENTS.md`.

The mandatory workflow requirements must remain sufficiently explicit in `AGENTS.md` itself rather than being hidden entirely in optional documentation.

Apply this workflow immediately to ongoing assignments without unnecessarily interrupting valid experiments.

## 2. Understand the actual objective

Before substantial work:

- Recover the original user requirements.
- Review subsequent clarifications and corrections.
- Inspect the latest verified project state.
- Identify architectural decisions, constraints and unresolved problems.
- Distinguish the user's actual objective from the agent's proposed solution.
- Define observable acceptance criteria.

Never treat an implementation approach as the ultimate objective.

For example, LiteCASS is a reference architecture, not HapticBridge's ultimate research objective. The actual objective is efficient, accurate, low-latency physical-effect separation and tactile enhancement.

Do not silently reinterpret, weaken or replace explicit user requirements.

## 3. Conduct sufficiently broad initial research

For consequential scientific, architectural or technical decisions, conduct research before committing to an implementation.

Research must start from the problem itself, not from a preferred solution.

Investigate:

- Existing solutions.
- Relevant scientific literature.
- Adjacent technical and scientific disciplines.
- Alternative architectures and methodologies.
- Established industry practices.
- Relevant public technical disclosures and patents.
- Known limitations and failure mechanisms.
- Applicability to HapticBridge's specific requirements.

Prefer primary sources and actual technical evidence over secondary summaries and unsupported assumptions.

Research coverage, relevance and applicability matter more than the number of sources collected.

For multidisciplinary problems, explicitly identify the relevant disciplines and ensure each receives appropriate investigation.

The previous failure to identify Sony's relevant audio-to-haptic research despite extensive audio-separation investigation is an example of insufficient research coverage that this workflow must prevent.

## 4. Require independent, initially unanchored research

For major decisions, use independent researchers or reviewers wherever supported.

An independent researcher should initially receive:

- The original problem.
- User requirements.
- Factual constraints.
- Relevant experimental evidence.

Where practical, do not initially provide the primary agent's preferred solution or conclusion.

Allow the independent researcher to develop its own methodology and recommendations before comparing them with the primary agent's proposal.

Independent reviewers must be empowered to challenge:

- The research framing.
- Foundational assumptions.
- Architecture selection.
- Training methodology.
- Dataset suitability.
- Evaluation methodology.
- Conclusions and interpretations.
- Whether the proposed work addresses the actual user objective.

Do not use independent agents merely to confirm an existing decision.

When genuinely independent agents are unavailable, use the strongest supported fresh-context review mechanism and explicitly disclose the limitation.

Escalate difficult scientific or architectural problems to stronger reasoning models where available and justified.

Do not claim that delegation, model escalation or independent verification occurred unless it actually occurred.

## 5. Establish a justified implementation or experimental plan

Before consequential implementation or experimentation, define:

- The specific problem.
- The proposed hypothesis or solution.
- Supporting evidence.
- Competing explanations and alternatives.
- Expected measurable improvements.
- Experimental controls or verification methods.
- Acceptance criteria.
- Potential regressions.
- Conditions for continuation, rejection or reassessment.

Establish these criteria before observing the results wherever practical.

Do not retroactively change success criteria to make an unsuccessful experiment appear successful.

Distinguish exploratory investigation from confirmatory evaluation.

Do not draw broad conclusions from experimental conditions that are inadequate to support them.

Examples include judging architectural capacity from severely undersized models, declaring generalization from training-only recordings, or declaring production compatibility from simulated integrations.

## 6. Implement through independently verifiable milestones

Break substantial assignments into coherent milestones.

Each milestone should have a defined objective, actual implementation or experimental output and appropriate verification.

Preserve existing verified functionality.

Avoid introducing multiple major uncontrolled changes simultaneously.

Maintain recoverable checkpoints, reproducible configurations and versioned experimental evidence.

Use delegation and parallel execution where they provide genuine benefits, but avoid conflicting modifications and duplicated work.

The primary agent remains accountable for the correctness and completeness of delegated work.

Do not confuse activity, code volume, documentation volume or computational expenditure with meaningful progress.

## 7. Mandatory failure-triggered research loop

This is a central permanent requirement.

When a consequential approach fails, do not automatically adjust its implementation, architecture, parameters or loss function.

First determine the nature of the failure.

### Ordinary implementation failures

For clearly identified implementation, numerical or infrastructure defects:

- Diagnose the actual cause.
- Correct the defect.
- Add appropriate regression coverage.
- Reproduce the relevant verification.

A full literature review is unnecessary for routine implementation defects.

### Scientific or methodological failures

When evidence indicates a deeper problem, initiate a fresh research cycle.

Mandatory triggers include:

- Repeated unexplained failures.
- Conflicting learning objectives.
- Failure to generalize.
- Persistent architectural limitations.
- Evidence contradicting foundational assumptions.
- Repeated optimization attempts without meaningful improvement.
- Unexpected discrepancies between surrogate metrics and actual functionality.
- Evidence that the existing methodology may not address the intended objective.

The fresh research cycle must:

1. Reconstruct the problem from first principles.
2. Reexamine the original requirements.
3. Review actual evidence from successful and unsuccessful experiments.
4. Conduct a new, broad literature investigation.
5. Investigate adjacent disciplines and alternative methodologies.
6. Obtain initially unanchored independent research where possible.
7. Identify competing explanations.
8. Select a newly justified direction.
9. Define prospective verification criteria.
10. Execute the resulting experiment or implementation.

The research must not begin with the assumption that the previous approach is correct.

Ask:

"What is the best scientifically justified way to solve this problem given the current evidence?"

Do not restrict the investigation to:

"How can we make the existing approach work?"

Previous research is evidence, not a commitment that must be defended.

Preserve useful verified work, but remain willing to abandon unsupported assumptions.

Every consequential methodological adjustment must receive research and review proportionate to its significance.

Do not repeatedly perform minor architecture, optimizer, sampling or loss adjustments as a substitute for reconsidering a failing research methodology.

## 8. Mandatory three-pass verification

Apply the established three-pass verification methodology to substantial milestones and consequential changes.

### Pass 1 — Implementation verification

Verify:

- Correct implementation.
- Compilation and build integrity.
- Numerical correctness where applicable.
- Unit and integration tests.
- Expected behavior.
- Relevant regression coverage.

### Pass 2 — Adversarial self-audit

Actively attempt to disprove the claimed success.

Investigate:

- Incorrect assumptions.
- Edge cases.
- Hidden shortcuts.
- Invalid evaluation conditions.
- Unintended regressions.
- Incorrect interpretations.
- Incomplete requirements.
- Environmental and deployment limitations.

Do not merely repeat the first verification pass.

### Pass 3 — Independent qualification

Where supported, assign an independent reviewer to:

- Inspect the original user requirements.
- Challenge the selected methodology.
- Reproduce important results.
- Inspect actual implementation and experimental evidence.
- Verify integrated behavior.
- Identify unsupported completion claims.

The independent reviewer must evaluate whether the correct problem was solved, not merely whether the selected implementation was executed correctly.

If any pass fails, correct the problem and repeat the affected verification passes.

Do not claim that unavailable verification was completed.

## 9. Verify actual functionality

Implementation existence is not functional completion.

Examples from previous HapticBridge work include:

- A disconnect button that exists but does not disconnect the controller.
- A UI control that exists but cannot be reached or operated.
- Controller indicators that exist but do not accurately display physical activity.
- Game integrations that function only with custom developer adaptations despite a stock-game compatibility objective.
- Neural models that improve acoustic reconstruction while degrading actual tactile output.
- Installer or updater functionality that passes noninteractive checks without completing an actual interactive workflow.

Require actual behavior testing appropriate to the intended deployment.

Use real production paths, representative inputs, supported hardware and actual integrated systems where available.

Simulations, unit tests, mocked behavior and numerical proxies are useful but must not be represented as equivalent to real-world qualification.

When environmental limitations prevent actual verification, record the limitation and accurately distinguish verified functionality from pending qualification.

## 10. Maintain requirement-level completion tracking

Track substantial requirements individually using appropriate statuses:

- Not started.
- Implemented.
- Tested.
- Integrated.
- Verified.
- Qualified.
- Blocked.

For each consequential requirement, preserve applicable acceptance criteria and supporting evidence.

Do not declare the entire assignment complete merely because most implementation work has finished.

Do not confuse:

- Implemented with functional.
- Functional with integrated.
- Integrated with qualified.
- Experimental success with production readiness.
- Preliminary evidence with independently confirmed conclusions.

When genuine blockers exist, investigate legitimate alternatives and continue unaffected work where possible.

Do not conceal blockers or manufacture successful results.

## 11. Prevent architectural and methodological drift

Maintain traceability between:

- Original user requirements.
- Approved architecture.
- Research hypotheses.
- Implementation decisions.
- Actual experimental evidence.
- Current project direction.

Temporary prototypes, diagnostic models and scaffolding must remain explicitly identified.

Do not allow a temporary implementation to silently become the permanent architecture.

Any consequential deviation from the approved direction must include:

- The reason for deviation.
- Supporting evidence.
- Alternatives considered.
- Expected benefits and disadvantages.
- Independent review where appropriate.
- Compatibility with the original objective.

Obtain user authorization when a change would override an explicitly established requirement or scope boundary.

Evidence-based flexibility within already authorized constraints does not require unnecessary interruption.

## 12. Preserve context and continuity

At meaningful milestones and before context transitions, preserve:

- Current verified Git checkpoint.
- Original requirements and subsequent clarifications.
- Current implementation status.
- Significant decisions and supporting evidence.
- Failed approaches and their limitations.
- Experimental configurations and results.
- Unresolved assumptions.
- Remaining tasks.
- Next scientifically or technically justified actions.

Use existing project records rather than creating unnecessary duplicate documents.

Where supported, use fresh-context reviews or milestone transitions to reduce accumulated anchoring and context degradation.

Recover the actual current state before resuming interrupted work.

Do not restart completed experiments merely because the agent's context or execution environment has reset.

Verify checkpoint recovery before continuing.

Persistent memory should preserve important long-term instructions and project principles. Detailed implementation state and experimental evidence should remain in version-controlled project records.

## 13. Require periodic strategic reassessment

Independent of individual experiment failures, periodically reassess whether the overall work remains aligned with the user's actual objective.

Evaluate:

- Whether the research direction remains justified.
- Whether relevant existing solutions have been overlooked.
- Whether the architecture is still appropriate.
- Whether the evaluation methodology measures the intended outcome.
- Whether computational effort is being allocated effectively.
- Whether unnecessary work is accumulating.
- Whether previous conclusions remain supported by new evidence.

Strategic review must be capable of changing the overall research direction.

Do not allow accumulated effort or previously written documentation to bias decisions toward retaining an inferior approach.

## 14. Apply proportional workflow depth

Do not turn this workflow into excessive bureaucracy.

Use verification and research depth proportionate to task complexity and risk.

- Minor bug fixes: focused diagnosis, correction and regression testing.
- Ordinary features: requirements reconciliation, implementation and appropriate three-pass verification.
- Major architectural changes: full research, independent assumption review and qualification.
- Scientific research: full iterative research methodology, controlled experiments and prospective criteria.
- Production releases: full integrated functionality, regression, installer, updater and release qualification.

Documentation must support execution, scientific reasoning, verification and continuity.

It must not become a substitute for actual progress.

Avoid unnecessary reports, duplicated tests, redundant research and repeated administrative work.

## 15. Preserve existing project boundaries

This workflow does not override any existing user authorization requirements.

Continue respecting:

- Version-specific scope.
- Approved architectural constraints.
- Cloud versus local execution restrictions.
- Dataset licensing and acquisition requirements.
- Production training authorization.
- Model activation restrictions.
- Signing and updater trust requirements.
- Release and publishing authorization.

Do not interpret improved autonomy as authorization to exceed established project boundaries.

## 16. Verify persistence and adoption

After integrating this workflow:

1. Confirm whether the persistent memory update was actually supported and successful.
2. Inspect the updated root `AGENTS.md`.
3. Verify that existing applicable instructions remain intact.
4. Check relevant nested agent instructions for contradictions.
5. Confirm that future agents can discover and follow the workflow.
6. Perform an independent review of its completeness and enforceability where supported.
7. Commit and push the repository documentation changes under the existing GitHub authorization.
8. Report the exact files changed and verified Git commit.
9. Disclose any persistence, delegation or verification limitations.

Do not publish a software release as part of this documentation change.

Then continue ongoing assignments under the improved workflow.

## Permanent governing principles

Research must be iterative, not merely implementation.

Independent reviewers must investigate whether we are doing the correct things, not merely whether we are doing things correctly.

Consequential failures must trigger fresh, sufficiently broad and initially unbiased research rather than automatic adjustments to the existing approach.

Previous work is evidence, not an obligation to defend previous decisions.

Actual functionality and scientifically justified results take precedence over favorable proxy metrics, implementation volume, documentation and unsupported completion claims.

Maintain rigorous verification without unnecessary bureaucracy.

Treat these principles as permanent HapticBridge operating requirements unless I explicitly revise them.