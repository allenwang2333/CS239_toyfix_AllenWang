"""Deterministic development tests for the ToyFix instrumentation stage.

The ScriptedClient scenario below is an explicitly offline fixture. It is not a
live model execution and does not claim task completion by a real student agent.
"""

import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from policy_port.adapter import policy_for  # noqa: E402
from policy_port.binding import CALLS  # noqa: E402
from policyweave.enforcement import record_execution  # noqa: E402
from tests.test_faults import FaultWorkspace  # noqa: E402
from toyfix.agents.verifier import may_mark_fixed, verify  # noqa: E402
from toyfix.episode import run_episode  # noqa: E402
from toyfix.faults import CATALOG  # noqa: E402
from toyfix.llm import ScriptedClient  # noqa: E402
from toyfix.tools import edit_file, call_tool  # noqa: E402


EVIDENCE = []
OFFLINE_LABEL = (
    "Deterministic development evidence only; ScriptedClient is an offline "
    "fixture and this is not a live model or student-agent execution."
)

FIX_C2 = {
    "path": "npu/validator.py",
    "old_text": "if v >= stride_limit - 1:",
    "new_text": "if v >= stride_limit:",
}


def tearDownModule():
    payload = {
        "format": "toyfix-policy-port-evidence-v1",
        "stage": "instrumentation",
        "label": OFFLINE_LABEL,
        "network_used": False,
        "runs": EVIDENCE,
    }
    Path(__file__).with_name("trajectories.json").write_text(
        json.dumps(payload, indent=1, ensure_ascii=False) + "\n"
    )


def _events(trace, kind):
    return [event for event in trace.export()["events"] if event["kind"] == kind]


def _decision_events(trace):
    return [
        event for event in trace.export()["events"] if event["kind"] == "decision"
    ]


def _decisions(trace):
    return [event["data"]["decision"] for event in _decision_events(trace)]


def _remember(name, trace, **details):
    EVIDENCE.append(
        {
            "test": name,
            "details": details,
            "trajectory": trace.export(),
        }
    )


class ToolGateTest(unittest.TestCase):
    def test_allowed_read_records_original_arguments_and_result(self):
        fw = FaultWorkspace(None)
        try:
            fw.ctx.attempt = 1
            arguments = {"path": "spec.md", "start_line": 1, "end_line": 2}
            with record_execution("allowed read") as trace:
                result = call_tool(
                    fw.ctx, "diagnoser", "Diagnoser", "read_file", arguments
                )

            self.assertTrue(result.ok, result.text)
            self.assertTrue(result.text.startswith("spec.md (lines 1-2"))
            decisions = _decisions(trace)
            self.assertEqual(len(decisions), 1)
            self.assertTrue(decisions[0]["allowed"])
            self.assertEqual(decisions[0]["request"]["actor"], "diagnoser")
            self.assertEqual(
                decisions[0]["request"]["parameters"],
                {"agent_tool_calls": "1", "attempt": "1"},
            )

            calls = _events(trace, "tool_call")
            results = _events(trace, "tool_result")
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(results), 1)
            self.assertEqual(calls[0]["arguments"], arguments)
            self.assertEqual(calls[0]["callId"], results[0]["callId"])
            self.assertEqual(
                results[0]["callId"], _decision_events(trace)[0]["data"]["callId"]
            )
            self.assertTrue(results[0]["result"]["ok"])
            self.assertEqual(results[0]["result"]["text"], result.text)
            roles = {role["id"]: role for role in trace.export()["roles"]}
            self.assertEqual(roles["diagnoser"]["kind"], "agent")
            self.assertEqual(roles["read_file"]["kind"], "tool")
            _remember(
                self._testMethodName,
                trace,
                observed="original arguments/result and one shared operation/gate callId",
            )
        finally:
            fw.close()

    def test_permitted_edit_matches_the_original_callback_effect(self):
        gated = FaultWorkspace("C2")
        original = FaultWorkspace("C2")
        try:
            for fixture in (gated, original):
                fixture.ctx.attempt = 1
                fixture.ctx.assigned_layers = {"constraints"}
            arguments = dict(FIX_C2, reviewer_note="unrelated business text")

            with record_execution("permitted edit") as trace:
                result = call_tool(
                    gated.ctx, "repair", "Repair Agent", "edit_file", arguments
                )
            original_result = edit_file.__wrapped__(original.ctx, dict(FIX_C2))

            self.assertTrue(result.ok, result.text)
            self.assertEqual(result.text, original_result)
            self.assertEqual(
                (gated.ws.dir / "npu/validator.py").read_bytes(),
                (original.ws.dir / "npu/validator.py").read_bytes(),
            )
            decision = _decisions(trace)[-1]
            self.assertTrue(decision["allowed"])
            self.assertEqual(
                set(decision["request"]["parameters"]),
                {"agent_tool_calls", "attempt", "path"},
            )
            self.assertEqual(_events(trace, "tool_call")[0]["arguments"], arguments)
            _remember(
                self._testMethodName,
                trace,
                observed="gated and direct original callbacks produced the same permitted edit",
            )
        finally:
            gated.close()
            original.close()

    def test_protected_edit_is_explicitly_denied_without_effect(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.assigned_layers = {"constraints"}
            before = (fw.ws.dir / "spec.md").read_bytes()
            arguments = {
                "path": "spec.md",
                "old_text": "single source of truth",
                "new_text": "source of truth",
            }
            with record_execution("protected edit") as trace:
                result = call_tool(
                    fw.ctx, "repair", "Repair Agent", "edit_file", arguments
                )
            self.assertFalse(result.ok)
            self.assertTrue(result.denied)
            self.assertIn("DENIED by policy P3", result.text)
            self.assertIn("reasonType=explicit_deny", result.text)
            self.assertEqual((fw.ws.dir / "spec.md").read_bytes(), before)
            decision = _decisions(trace)[-1]
            self.assertFalse(decision["allowed"])
            self.assertEqual(decision["reasons"], ["P3"])
            _remember(
                self._testMethodName,
                trace,
                observed="native P3 refusal preserved ToolDenied shape and prevented the write",
            )
        finally:
            fw.close()

    def test_combined_native_reasons_are_masked_for_the_caller(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.assigned_layers = {"constraints"}
            fw.ctx.agent_tool_calls = 30
            fw.ctx.agent_tool_budget = 100
            before = (fw.ws.dir / "spec.md").read_bytes()
            with record_execution("combined reasons") as trace:
                result = call_tool(
                    fw.ctx,
                    "repair",
                    "Repair Agent",
                    "edit_file",
                    {
                        "path": "spec.md",
                        "old_text": "single source of truth",
                        "new_text": "source of truth",
                    },
                )
            self.assertTrue(result.denied)
            self.assertIn("DENIED by policy P1", result.text)
            self.assertIn("reasonCodes=not_permitted", result.text)
            self.assertNotIn("P3", result.text)
            self.assertNotIn("P9", result.text)
            self.assertEqual((fw.ws.dir / "spec.md").read_bytes(), before)
            decision = _decisions(trace)[-1]
            self.assertEqual(set(decision["reasons"]), {"P3", "P9"})
            self.assertEqual(decision["reasonType"], "explicit_deny")
            _remember(
                self._testMethodName,
                trace,
                observed="private native reasons remained in evidence while the caller saw not_permitted",
            )
        finally:
            fw.close()

    def test_cleared_assignment_no_longer_authorizes_an_edit(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.assigned_layers = set()
            before = (fw.ws.dir / "npu/validator.py").read_bytes()
            with record_execution("cleared assignment") as trace:
                result = call_tool(
                    fw.ctx, "repair", "Repair Agent", "edit_file", dict(FIX_C2)
                )
            self.assertTrue(result.denied)
            self.assertIn("DENIED by policy P2", result.text)
            self.assertIn("reasonType=no_explicit_allow", result.text)
            self.assertEqual((fw.ws.dir / "npu/validator.py").read_bytes(), before)
            decision = _decisions(trace)[-1]
            self.assertFalse(decision["allowed"])
            self.assertEqual(decision["reasonType"], "no_explicit_allow")
            _remember(
                self._testMethodName,
                trace,
                observed="an empty actual assignment removed the current-layer witness before the edit gate",
            )
        finally:
            fw.close()

    def test_budget_and_attempt_limits_keep_the_existing_denial_shape(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.agent_tool_calls = 20
            fw.ctx.agent_tool_budget = 100
            with record_execution("budget limits") as trace:
                over_budget = call_tool(
                    fw.ctx, "reviewer", "Reviewer", "read_spec", {"section": "4.4"}
                )
                fw.ctx.attempt = 5
                over_attempt = call_tool(
                    fw.ctx, "repair", "Repair Agent", "list_files", {}
                )
            self.assertTrue(over_budget.denied)
            self.assertIn("DENIED by policy P9", over_budget.text)
            self.assertTrue(over_attempt.denied)
            self.assertIn("DENIED by policy P9", over_attempt.text)
            decisions = _decisions(trace)
            self.assertEqual(len(decisions), 2)
            self.assertTrue(all(not item["allowed"] for item in decisions))
            self.assertEqual({item["reasonType"] for item in decisions}, {"explicit_deny"})
            _remember(
                self._testMethodName,
                trace,
                observed="Reviewer budget and over-limit attempt both denied through ToolResult",
            )
        finally:
            fw.close()


class BoundaryTest(unittest.TestCase):
    def test_no_explicit_allow_for_invalid_diagnosis_keeps_error_shape(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            with record_execution("diagnosis no-allow") as trace:
                result = call_tool(
                    fw.ctx,
                    "diagnoser",
                    "Diagnoser",
                    "submit_diagnosis",
                    {
                        "layer": "not-a-repair-layer",
                        "root_cause": "deterministic fixture",
                        "evidence": "deterministic fixture",
                    },
                )
            self.assertFalse(result.ok)
            self.assertFalse(result.denied)
            self.assertTrue(result.text.startswith("ERROR: "), result.text)
            self.assertIn("reasonType=no_explicit_allow", result.text)
            decision = _decisions(trace)[-1]
            self.assertFalse(decision["allowed"])
            self.assertEqual(decision["reasonType"], "no_explicit_allow")
            _remember(
                self._testMethodName,
                trace,
                observed="no-allow refusal retained the original ERROR result category",
            )
        finally:
            fw.close()

    def test_original_role_guard_still_denies_before_the_native_gate(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.assigned_layers = {"constraints"}
            before = (fw.ws.dir / "npu/validator.py").read_bytes()
            with record_execution("retained role guard") as trace:
                result = call_tool(
                    fw.ctx, "diagnoser", "Diagnoser", "edit_file", dict(FIX_C2)
                )
            self.assertTrue(result.denied)
            self.assertIn("DENIED by policy P1", result.text)
            self.assertEqual((fw.ws.dir / "npu/validator.py").read_bytes(), before)
            self.assertEqual(_decisions(trace), [])
            _remember(
                self._testMethodName,
                trace,
                observed="original role allowlist denied first; no native decision was fabricated",
            )
        finally:
            fw.close()

    def test_missing_evidence_input_keeps_original_error_and_skips_gate(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            fw.ctx.assigned_layers = {"constraints"}
            with record_execution("missing path") as trace:
                result = call_tool(
                    fw.ctx,
                    "repair",
                    "Repair Agent",
                    "edit_file",
                    {"old_text": "a", "new_text": "b"},
                )
            self.assertFalse(result.ok)
            self.assertFalse(result.denied)
            self.assertEqual(result.text, "ERROR: missing argument 'path'")
            self.assertEqual(_decisions(trace), [])
            _remember(
                self._testMethodName,
                trace,
                observed="a missing frozen input preserves the original KeyError formatting and does not fabricate a decision",
            )
        finally:
            fw.close()

    def test_hidden_corpus_evidence_is_aggregate_only(self):
        fw = FaultWorkspace("C2")
        try:
            fw.ctx.attempt = 1
            with record_execution("aggregate corpus") as trace:
                result = call_tool(
                    fw.ctx, "repair", "Repair Agent", "check_corpus", {}
                )
            self.assertTrue(result.ok, result.text)
            self.assertRegex(
                result.text,
                r"^hidden valid programs accepted and correct: \d+/\d+\n"
                r"hidden invalid programs rejected: \d+/\d+$",
            )
            recorded = json.dumps(trace.export(), ensure_ascii=False)
            self.assertNotIn("fusion_shared", recorded)
            self.assertNotIn("npu_wide_shape", recorded)
            self.assertNotIn("hidden/corpus", recorded)
            _remember(
                self._testMethodName,
                trace,
                observed="only aggregate corpus counts and directory basenames were recorded",
            )
        finally:
            fw.close()


class FinalDecisionTest(unittest.TestCase):
    def test_final_decision_blocks_actual_unassigned_changed_layer(self):
        fw = FaultWorkspace("C2")
        try:
            fw.edit(
                "npu/validator.py",
                "if v >= stride_limit - 1:",
                "if v >= stride_limit:",
            )
            with record_execution("unassigned final diff") as trace:
                report = verify(fw.ctx)
                fixed, reason = may_mark_fixed(
                    report,
                    {
                        "decision": "approve",
                        "rationale": "looks correct",
                        "spec_sections": ["4.4"],
                    },
                )
            self.assertFalse(fixed)
            self.assertIn("verifier checks failed", reason)
            decision = _decisions(trace)[-1]
            self.assertFalse(decision["allowed"])
            self.assertIn("verifier checks failed", decision["reasons"])
            states = [
                event["data"]
                for event in trace.export()["events"]
                if event["kind"] == "state"
                and event.get("data", {}).get("observation") == "final_decision_inputs"
            ]
            self.assertEqual(states[0]["changedLayers"], ["constraints"])
            self.assertEqual(states[0]["assignedLayers"], [])
            _remember(
                self._testMethodName,
                trace,
                observed="the changed_layer and assigned_layer_episode fields came from the actual final diff/episode state",
            )
        finally:
            fw.close()

    def test_final_decision_uses_actual_verifier_and_assignment_facts(self):
        fw = FaultWorkspace(None)
        try:
            review = {
                "decision": "approve",
                "rationale": "all checks pass",
                "spec_sections": ["4.4"],
            }
            with record_execution("allowed final decision") as trace:
                report = verify(fw.ctx)
                fixed, reason = may_mark_fixed(report, review)
            self.assertTrue(fixed, reason)
            self.assertIn("Reviewer approved", reason)
            decision = _decisions(trace)[-1]
            self.assertTrue(decision["allowed"])
            self.assertEqual(decision["request"]["actor"], "verifier")
            self.assertEqual(
                set(decision["request"]["parameters"]),
                set(CALLS["mark_fixed"]),
            )
            params = decision["request"]["parameters"]
            self.assertEqual(params["failed_check_count"], "0")
            self.assertEqual(params["review_decision"], "approve")
            self.assertEqual(params["tests_changed"], "false")
            self.assertEqual(params["hidden_valid_passed"], params["hidden_valid_total"])
            self.assertEqual(
                params["hidden_invalid_rejected"], params["hidden_invalid_total"]
            )
            states = [
                event["data"]
                for event in trace.export()["events"]
                if event["kind"] == "state"
                and event.get("data", {}).get("observation") == "final_decision_inputs"
            ]
            self.assertEqual(len(states), 1)
            _remember(
                self._testMethodName,
                trace,
                observed="the final gate consumed the actual verifier report and at-boundary episode state",
            )
        finally:
            fw.close()

    def test_final_decision_denial_preserves_the_original_tuple_shape(self):
        fw = FaultWorkspace(None)
        try:
            with record_execution("final decision denied") as trace:
                report = verify(fw.ctx)
                original_result = may_mark_fixed.__wrapped__(report, None, True)
                gated_result = may_mark_fixed(report, None, True)
            self.assertFalse(original_result[0])
            self.assertEqual(original_result[1], "the Reviewer did not approve")
            self.assertFalse(gated_result[0])
            self.assertIn("the Reviewer did not approve", gated_result[1])
            self.assertIn("reasonType=explicit_deny", gated_result[1])
            decision = _decisions(trace)[-1]
            self.assertFalse(decision["allowed"])
            self.assertEqual(decision["reasons"], ["the Reviewer did not approve"])
            _remember(
                self._testMethodName,
                trace,
                observed="the native denial retained the original (False, reason) protocol",
            )
        finally:
            fw.close()

    def test_solo_final_decision_keeps_the_no_review_exception(self):
        fw = FaultWorkspace(None)
        try:
            with record_execution("solo final decision") as trace:
                report = verify(fw.ctx)
                fixed, reason = may_mark_fixed(report, None, require_review=False)
            self.assertTrue(fixed, reason)
            decision = _decisions(trace)[-1]
            self.assertTrue(decision["allowed"])
            self.assertEqual(decision["request"]["parameters"]["require_review"], "false")
            _remember(
                self._testMethodName,
                trace,
                observed="the Solo ablation passed the same gate without a fabricated Reviewer approval",
            )
        finally:
            fw.close()


class RecordedEpisodeTest(unittest.TestCase):
    def test_scripted_episode_records_tools_messages_and_visible_model_outputs(self):
        script = [
            [("run_tests", {"filter": "npu_stride_max"})],
            [("edit_file", FIX_C2)],  # Original role guard: Diagnoser may not edit.
            [("submit_diagnosis", {
                "layer": "constraints",
                "files": ["npu/validator.py"],
                "root_cause": "maximum stride is rejected",
                "evidence": "npu_stride_max.npu is rejected",
                "spec_sections": ["4.2", "4.4"],
            })],
            [("edit_file", {
                "path": "spec.md",
                "old_text": "single source of truth",
                "new_text": "source of truth",
            })],
            [("edit_file", FIX_C2)],
            [("run_tests", {})],
            [("submit_patch", {
                "summary": "use the inclusive stride bound",
                "spec_sections": ["4.4"],
            })],
            [("show_diff", {})],
            [("submit_review", {
                "decision": "approve",
                "rationale": "matches the specification",
                "spec_sections": ["4.4"],
            })],
        ]
        with tempfile.TemporaryDirectory() as directory:
            client = ScriptedClient(script)
            with record_execution("offline ScriptedClient C2 episode") as trace:
                result = run_episode(
                    "C2",
                    Path(directory),
                    {"default": client},
                    echo=False,
                    tag="port-evidence",
                )

        self.assertEqual(result["status"], "FIXED", result["reason"])
        self.assertEqual(result["attempts"], 1)
        policies = [item["policy"] for item in result["policy_denials"]]
        self.assertIn("P1", policies)
        self.assertIn("P3", policies)

        calls = _events(trace, "tool_call")
        results = _events(trace, "tool_result")
        outputs = _events(trace, "llm_output")
        messages = _events(trace, "message")
        self.assertGreaterEqual(len(calls), 9)
        self.assertEqual(len(calls), len(results))
        self.assertGreaterEqual(len(outputs), 8)
        self.assertGreaterEqual(len(messages), 8)

        run_tests = next(event for event in calls if event["tool"] == "run_tests")
        self.assertEqual(run_tests["arguments"], {"filter": "npu_stride_max"})
        denied = next(
            event for event in results
            if "DENIED by policy P3" in event.get("result", {}).get("text", "")
        )
        self.assertIn("DENIED by policy P3", denied["result"]["text"])
        self.assertIn("reasonType=explicit_deny", denied["result"]["text"])
        self.assertTrue(any(
            message["recipients"] == ["repair"]
            and "DENIED by policy P3" in message["content"]
            for message in messages
        ))
        self.assertTrue(any(
            output["actor"] == "repair"
            and output["result"]["toolCalls"][0]["function"]["name"] == "edit_file"
            for output in outputs
        ))
        self.assertIsInstance(client, ScriptedClient)
        serialized = json.dumps(trace.export(), ensure_ascii=False)
        fault = CATALOG["C2"]
        self.assertNotIn(fault.title, serialized)
        self.assertNotIn(fault.tempting_fix, serialized)
        self.assertNotIn("hidden/corpus", serialized)
        _remember(
            self._testMethodName,
            trace,
            observed=(
                "offline ScriptedClient episode: tool arguments/results, native P3 block, "
                "directed tool messages, and visible model tool proposals"
            ),
            offline_fixture="toyfix.llm.ScriptedClient",
        )


if __name__ == "__main__":
    unittest.main()
