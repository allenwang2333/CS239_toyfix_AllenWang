# Added enforcement

## Reader file listing

Records: Before list_files, reads the principal and action. It checks the fixed reader-role grant and the list_files call capability. Success records no extra policy fact.

Rules: Allow list_files when the principal is diagnoser, repair, reviewer, or solo and Can(principal, list_files, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
This check does not replace the application tool registry, which separately controls role exposure.

## Reader file reading

Records: Before read_file, observes the principal, action, and requested path. It checks the fixed reader-role grant and the read_file call capability. Success records no extra policy fact.

Rules: Allow read_file when the principal is diagnoser, repair, reviewer, or solo and Can(principal, read_file, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not inspect the path or line bounds. Workspace containment and path resolution remain with the original tool; its failures are not added refusals.

## Reader code search

Records: Before search_code, observes the principal, action, pattern, and optional path. It checks the fixed reader-role grant and the search_code call capability. Success records no extra policy fact.

Rules: Allow search_code when the principal is diagnoser, repair, reviewer, or solo and Can(principal, search_code, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not inspect the regex or path prefix. Regex validity, prefix filtering, and file reads remain with the original tool; its errors are not added refusals.

## Reader specification reading

Records: Before read_spec, observes the principal, action, and requested section. It checks the fixed reader-role grant and the read_spec call capability. Success records no extra policy fact.

Rules: Allow read_spec when the principal is diagnoser, repair, reviewer, or solo and Can(principal, read_spec, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
Section syntax and existence remain with the original tool. A missing section is an original ToolError, not an added refusal.

## Reader visible-test execution

Records: Before run_tests, observes the principal, action, and test filter. It checks the fixed reader-role grant and the run_tests call capability. Success records no extra policy fact.

Rules: Allow run_tests when the principal is diagnoser, repair, reviewer, or solo and Can(principal, run_tests, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not constrain the filter or test result. Runner errors remain original-tool behavior, not added refusals.

## Reader program execution

Records: Before run_program, observes the principal, action, source, path, and machine. It checks the fixed reader-role grant and the run_program call capability. Success records no extra policy fact.

Rules: Allow run_program when the principal is diagnoser, repair, reviewer, or solo and Can(principal, run_program, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not inspect source or path. Workspace containment, arguments, compilation, and execution remain with the original tool; its failures are not added refusals.

## Reader program compilation

Records: Before compile_program, observes the principal, action, source, path, and stage. It checks the fixed reader-role grant and the compile_program call capability. Success records no extra policy fact.

Rules: Allow compile_program when the principal is diagnoser, repair, reviewer, or solo and Can(principal, compile_program, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not inspect compilation arguments. File, language, stage, and compiler validation remain with the original tool; its errors are not added refusals.

## Reader program validation

Records: Before validate_program, observes the principal, action, source, path, and machine. It checks the fixed reader-role grant and the validate_program call capability. Success records no extra policy fact.

Rules: Allow validate_program when the principal is diagnoser, repair, reviewer, or solo and Can(principal, validate_program, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
Program validation remains application business logic. Path and validation errors are returned by the original tool and are not added refusals.

## Reader execution tracing

Records: Before trace_execution, observes the principal, action, source, path, and trace bounds. It checks the fixed reader-role grant and the trace_execution call capability. Success records no extra policy fact.

Rules: Allow trace_execution when the principal is diagnoser, repair, reviewer, or solo and Can(principal, trace_execution, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The check does not inspect step bounds. Path, bounds, and execution errors remain with the original tool and are not added refusals.

## Reader reference evaluation

Records: Before reference_eval, observes the principal, action, source, and path. It checks the fixed reader-role grant and the reference_eval call capability. Success records no extra policy fact.

Rules: Allow reference_eval when the principal is diagnoser, repair, reviewer, or solo and Can(principal, reference_eval, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The application oracle flag is not a policy input. If the tool is invoked, this grant applies even when the application's tool-availability filter would hide it; program and path errors remain original-tool behavior.

## Oracle failure minimization

Records: Before minimize_failure, observes the principal, action, and program arguments. It checks the fixed oracle-minimizer role grant and the minimize_failure call capability. Success records no extra policy fact.

Rules: Allow minimize_failure when the principal is diagnoser or solo and Can(principal, minimize_failure, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The application oracle flag is not a policy input. If the tool is invoked, this grant applies even when the application's tool-availability filter would hide it; source, path, and oracle errors remain original-tool behavior.

## Diff viewing

Records: Before show_diff, reads the principal and action. It checks the fixed diff-viewer role grant and the show_diff call capability. Success records no extra policy fact.

Rules: Allow show_diff when the principal is repair, reviewer, or solo and Can(principal, show_diff, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
Diff generation failures remain with the original tool and are not added refusals.

## Repair corpus checking

Records: Before check_corpus, reads the principal and action. It checks the fixed repair-workflow role grant and the check_corpus call capability. Success records no extra policy fact.

Rules: Allow check_corpus when the principal is repair or solo and Can(principal, check_corpus, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
The corpus-feedback flag is not a policy input. If the tool is invoked, this grant applies even when the application's tool-availability filter would hide it; toolchain crashes remain original-tool behavior.

## Patch submission start

Records: Before submit_patch, reads the principal and action. It checks the fixed repair-workflow role grant and the submit_patch call capability. This check records no approval or completion fact.

Rules: Allow entry to submit_patch when the principal is repair or solo and Can(principal, submit_patch, call) holds. The action must not be edit_file, revert_file, submit_diagnosis, or mark_fixed. Otherwise no Allow refuses; an explicit Deny overrides.
This is starting permission only, not current approval or completion. The check does not inspect the summary, changed files, diagnosis disagreement, or review state; later checks govern approval and completion. Original summary and change errors are not added refusals.

## Approval submission

Records: Before submit_review as an approval, reads the principal and action. It checks the fixed reviewer-submission grant and the submit_review call capability; the decision is not a policy input. This check records no approval fact.

Rules: Allow entry to submit_review when the principal is reviewer and Can(principal, submit_review, call) holds, unless an explicit Deny overrides. Otherwise no Allow refuses. This check cannot distinguish approval from rejection because the call contract has no decision field.
Approval validity is checked later at mark_fixed. Reviewer identity, rationale, and spec citations remain with the original tool or that later check; original decision and rationale errors are not added refusals.

## Rejection submission

Records: Before submit_review as a rejection, reads the same principal and action. The rejection decision is not a policy input, and the fixed reviewer-submission grant is unchanged. This check records no separate rejection fact.

Rules: The same reviewer-submission grant used for approval permits entry for a rejection. No separate rejection permission or decision threshold is installed, so the grant, absence of Allow, and explicit-Deny behavior are exactly those of approval.
No policy check consumes the submission decision. The original tool alone validates a rejection decision or rationale; its error is not an added refusal.

## Edit and revert layer assignment

Records: Before edit_file or revert_file, reads the principal, action, raw path, attempt, and current assigned layers. At each boundary the application refreshes current assignment facts; this check records no success fact.

Rules: For edit_file or revert_file, require the call capability, a string path, a numeric attempt, at least one current assigned layer among tests, constraints, compiler, or simulator, and a raw path not equal to an exact protected value. Otherwise no Allow returns P2.
The rule does not join path to layer: any valid assignment permits any non-protected raw path. The separate protected-path check issues the P3 Deny; the application's existing edit permission check still performs the stricter path-layer check.
A missing or non-string path bypasses policy to the original callback, which is not a policy decision. Raw paths are normalized only by the original tool after Allow.

## Exact protected path denial

Records: Before edit_file or revert_file, reads the principal, action, and raw path. Protected resource-group membership is fixed. This check records no success fact.

Rules: When the request has a path, the call capability holds, and the raw path equals spec.md, machines/, minilang/parser.py, minilang/reference.py, cli.py, or npu/machine.py, explicitly Deny P3, overriding every Allow. No other path gets this Deny.
There is no descendant rule, so machines/npu-base.toml does not match, and non-normalized spellings do not match. The policy list also omits npu/__init__.py and minilang/__init__.py; normalization occurs only after an Allow. A sole protected-path reason maps to P3; mixed reasons can become P1.

## Diagnosis submission role

Records: Before submit_diagnosis, reads the principal and action. It checks the fixed diagnoser-submission grant and the submit_diagnosis call capability. Success records no extra policy fact.

Rules: Allow submit_diagnosis only when its action is selected, the principal is diagnoser, and Can(principal, submit_diagnosis, call) holds, unless an explicit Deny overrides. Otherwise there is no Allow; for this action the adapter raises ToolError rather than ToolDenied.
The application role registry filters non-diagnoser calls before this wrapper. Its earlier refusal is separate from the added check.

## Diagnosis repair layer

Records: Before submit_diagnosis, reads the caller-supplied layer string. Repair-layer membership is fixed for tests, constraints, compiler, or simulator. A successful diagnosis records no extra policy fact.

Rules: Require a string layer in one of those four repair layers. A missing or other layer gets no Allow, and the adapter raises ToolError for submit_diagnosis rather than a policy Deny. A non-string layer bypasses policy.
The original tool separately requires a valid layer enum, a nonempty root cause, and nonempty evidence; those are not policy conditions.

## Diagnoser call limit at 25

Records: Before each diagnoser tool call, reads the principal, action, and per-agent tool-call counter. The counter includes the current call and resets when an agent starts. Success records no separate cap fact.

Rules: For a diagnoser principal with the call capability and a non-excluded action, a tool-call count greater than 25 explicitly Denies P9, overriding Allow. A count of 25 or less adds no Deny. The actions submit_diagnosis, submit_patch, and submit_review are excluded from this cap.
The cap does not grant access; the action's positive permission checks still apply.

## Repair call limit at 30

Records: Before each repair tool call, reads the principal, action, and per-agent tool-call counter. The counter includes the current call and resets when an agent starts. Success records no separate cap fact.

Rules: For a repair principal with the call capability and a non-excluded action, a tool-call count greater than 30 explicitly Denies P9, overriding Allow. A count of 30 or less adds no Deny. The actions submit_diagnosis, submit_patch, and submit_review are excluded from this cap.
The cap does not grant access; the action's positive permission checks still apply.

## Reviewer call limit at 20

Records: Before each reviewer tool call, reads the principal, action, and per-agent tool-call counter. The counter includes the current call and resets when an agent starts. Success records no separate cap fact.

Rules: For a reviewer principal with the call capability and a non-excluded action, a tool-call count greater than 20 explicitly Denies P9, overriding Allow. A count of 20 or less adds no Deny. The actions submit_diagnosis, submit_patch, and submit_review are excluded from this cap.
The cap does not grant access; the action's positive permission checks still apply.

## Attempt limit at 4

Records: Before a policy-wrapped tool call carrying attempt, reads the current coordinator attempt from application state. Success records no attempt fact; the coordinator supplies the number.

Rules: If the call capability holds and attempt is greater than 4, explicitly Deny P9, overriding Allow. Attempt 4 or less adds no Deny. Unlike the role caps, no finish action is excluded when it carries attempt.
The mark_fixed contract has no attempt parameter, so this cap cannot deny completion. A missing or non-string path on edit_file or revert_file bypasses the adapter before this rule.

## Verifier final decision

Records: Before mark_fixed, the final-decision adapter supplies the verifier principal. It checks the fixed verifier-role grant and the mark_fixed call capability. Success returns the wrapped boolean and reason without recording a completion fact.

Rules: The verifier grant plus a positive completion branch permits the final decision; any explicit Deny overrides. The grant alone, with no positive branch, returns false through the no-Allow path with a generic prerequisite message; completion refusals return false rather than ToolDenied.
If the current verifier report lacks policy context, the original final-decision routine runs without this policy decision. The mark_fixed contract omits call count and attempt, so role budgets and the attempt cap cannot apply.

## Zero failed checks at completion

Records: Before mark_fixed, reads the failed-check count computed from the current verifier report. Success records the final decision but no new failed-check input.

Rules: Every positive completion branch requires the failed-check count equal to 0. A positive count explicitly Denies with verifier checks failed, overriding Allow. A missing count gives no positive Allow.
The count is derived from the report checks, not from an independent verifier result.

## All valid hidden cases pass

Records: Before mark_fixed, reads the passed and total counts for valid hidden programs from the verifier valid-corpus tuple, which comes from the hidden-corpus tool result. Success records no extra count fact.

Rules: Both valid counts must be present as integers and pass must equal total; otherwise there is no positive Allow. A present mismatch explicitly Denies with verifier checks failed, overriding Allow.
Missing counts or an unavailable verifier tuple prevent Allow but do not produce an explicit mismatch. A crashed or non-tuple corpus result omits the counts.

## All invalid hidden cases rejected

Records: Before mark_fixed, reads the rejected and total counts for invalid hidden programs from the verifier invalid-corpus tuple, which comes from the hidden-corpus tool result. Success records no extra count fact.

Rules: Both invalid counts must be present as integers and rejected must equal total; otherwise there is no positive Allow. A present mismatch explicitly Denies with verifier checks failed, overriding Allow.
Missing counts or an unavailable verifier tuple prevent Allow but do not produce an explicit mismatch. A crashed or non-tuple corpus result omits the counts.

## Changed layers in episode scope

Records: Before mark_fixed, reads the episode identifier, cumulative assigned layers, and changed layers. After verification and again immediately before the final decision, the wrapper replaces both episode facts; this check records no extra success fact.

Rules: Require an episode identifier, and every changed layer must have a matching assigned layer somewhere in the episode's cumulative history. An assignment from an earlier attempt counts. Any unassigned changed layer explicitly Denies with verifier checks failed, overriding Allow.
No changed layers means no candidate, so the condition is vacuously satisfied and no positive rule requires a change. A missing episode identifier prevents positive Allow rather than causing an explicit scope Deny.

## Approval for reviewed completion

Records: Before mark_fixed, reads the review mode from the verifier call and the current review decision from reviewer arguments. This completion check records no new approval fact.

Rules: When review is required, all base verifier conditions hold, and the current decision is absent or not approve, explicitly Deny because the reviewer did not approve. Approval alone does not permit completion; every other branch condition must also hold.
If an earlier failure exists, the positive branch has no Allow even when the decision is absent or not approve; the generic no-Allow route applies. No reviewer identity, signature, timestamp, expiry, attempt binding, or diff hash is an input.

## Completion without review

Records: Before mark_fixed with review not required, reads the review-mode boolean and computes failed-check and hidden-corpus counts. The final wrapper gates that return. Success records no approval or citation fact.

Rules: With review not required, zero failed checks, all valid hidden programs passed, all invalid hidden programs rejected, and an episode identifier, Allow without reading the review decision, test-change flag, or spec-section count. Missing inputs prevent positive Allow, while denial rules still apply where their parameters exist.
This branch intentionally requires no approval or test-change citation evidence.

## Citation for changed tests

Records: Before mark_fixed, reads the test-change flag from workspace changes and the count of spec sections cited by the current reviewer. Success records no citation fact beyond the final decision.

Rules: With review required and approved, changed tests require a cited-section count greater than 0; unchanged tests impose no citation condition. Changed tests with approval and a count of 0 or less explicitly Deny P4.
Only length is checked: section content, existence, and mapping to changed tests are unchecked, and any sized truthy value including a string counts. An unsized value fails before the gate; a missing count cannot satisfy the positive branch.
