"""Trusted ToyFix integration for the frozen policy runtime.

The module only projects actual application state into frozen inputs, installs
authorization gates at the planned call boundaries, and records observations.
Business callbacks remain in their original modules and execute unchanged.
"""

from __future__ import annotations

from contextvars import ContextVar
from copy import deepcopy
from functools import wraps
import hashlib
import inspect
import json
from pathlib import Path
import threading

from policy_port.binding import CALLS, make_policy
from policyweave.enforcement.telemetry import current_trace


_POLICY_ATTR = "_policy_port_policy"
_FINAL_CONTEXT_ATTR = "_policy_port_context"
_DISPATCH = ContextVar("toyfix_policy_dispatch", default=None)
_LOCK = threading.RLock()

_EVENT_SKIP = {"tool_call", "llm_turn"}
_PARTICIPANT_KINDS = {
    "Coordinator": "runtime",
    "Verifier": "tool",
    "Test Runner": "tool",
    "Workspace": "tool",
    "tool": "tool",
    "Fault Injector": "environment",
    "Diagnoser": "agent",
    "Repair Agent": "agent",
    "Reviewer": "agent",
    "Solo Agent": "agent",
    "diagnoser": "agent",
    "repair": "agent",
    "reviewer": "agent",
    "solo": "agent",
}


def _json_safe(value):
    return json.loads(
        json.dumps(value, ensure_ascii=False, allow_nan=False, default=str)
    )


def _stable_id(prefix, value):
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    return f"{prefix}-{hashlib.sha256(payload.encode()).hexdigest()[:40]}"


def _participant(identifier, *, kind, name=None):
    trace = current_trace()
    if trace is not None:
        trace.participant(str(identifier), kind=kind, name=name)


def _episode_id(ctx):
    return str(Path(ctx.ws.root).resolve())


def policy_for(ctx):
    """Return the one frozen policy instance owned by this episode context."""
    with _LOCK:
        policy = getattr(ctx, _POLICY_ATTR, None)
        if policy is None:
            policy = make_policy(refusal=_refusal, completed=_completed)
            setattr(ctx, _POLICY_ATTR, policy)
        return policy


def _replace_fields(policy, changes):
    def update(facts):
        current = list(facts.rows("Field"))
        for obj, name, values in changes:
            for row in current:
                if row[0] == obj and row[1] == name:
                    facts.delete("Field", *row)
            for value in sorted(set(values)):
                facts.put("Field", obj, name, value)

    policy.update(update)


def _sync_assignment(policy, ctx):
    """Project the Coordinator's actual current-attempt assignment at edit time."""
    layers = sorted(str(value) for value in (getattr(ctx, "assigned_layers", set()) or ()))
    _replace_fields(
        policy,
        [(str(ctx.attempt), "assigned_layer_current", layers)],
    )


def _changed_layers(rep):
    from toyfix.layers import layer_of

    return {
        layer_of(rel) or "other"
        for rel in getattr(rep, "changed_files", {})
    }


def _write_final_fields(policy, ctx, rep):
    episode = _episode_id(ctx)
    _replace_fields(
        policy,
        [
            (episode, "assigned_layer_episode", set(ctx.all_assigned)),
            (episode, "changed_layer", _changed_layers(rep)),
        ],
    )


def _completed(value):
    return not (
        isinstance(value, dict)
        and value.get("__policy_port__") == "error"
        and value.get("applied") is False
    )


def _tool_types():
    from toyfix.tools import ToolDenied, ToolError

    return ToolDenied, ToolError, KeyError, TypeError, ValueError


def _encode_exception(error):
    tool_denied, _, _, _, _ = _tool_types()
    encoded = {
        "type": type(error).__name__,
        "args": [str(arg) for arg in error.args],
    }
    if isinstance(error, tool_denied):
        encoded["policy"] = error.policy
    return encoded


def _make_exception(encoded):
    tool_denied, tool_error, key_error, type_error, value_error = _tool_types()
    kind = encoded.get("type")
    args = tuple(encoded.get("args") or ())
    if kind == "ToolDenied":
        return tool_denied(encoded.get("policy", "POLICY"), args[0] if args else "")
    if kind == "ToolError":
        return tool_error(*args)
    if kind == "KeyError":
        return key_error(*args)
    if kind == "TypeError":
        return type_error(*args)
    if kind == "ValueError":
        return value_error(*args)
    return RuntimeError(f"Unsupported preserved tool error: {kind}")


def _encoded_error(error):
    return {
        "__policy_port__": "error",
        "applied": False,
        "error": _encode_exception(error),
    }


def _encoded_value(value):
    return {
        "__policy_port__": "value",
        "applied": True,
        "value": _json_safe(value),
    }


def _decode_tool_outcome(outcome):
    if not isinstance(outcome, dict) or outcome.get("__policy_port__") not in {
        "value",
        "error",
    }:
        raise RuntimeError("The policy adapter returned an incompatible tool result.")
    if outcome["__policy_port__"] == "error":
        raise _make_exception(outcome["error"])
    return outcome["value"]


def _gate_parameters(action, ctx, args):
    if not isinstance(args, dict) or action not in CALLS:
        return None
    parameters = {}
    for name in CALLS[action]:
        if name == "agent_tool_calls":
            parameters[name] = int(ctx.agent_tool_calls)
        elif name == "attempt":
            parameters[name] = int(ctx.attempt)
        elif name in {"path", "layer"}:
            if not isinstance(args.get(name), str):
                return None
            parameters[name] = args[name]
        else:
            return None
    return parameters


def guarded_tool(action):
    """Decorate an original registered callback with its native tool gate."""

    def decorate(original):
        @wraps(original)
        def checked(ctx, args):
            business_callback = original
            dispatch = _DISPATCH.get()
            if (
                dispatch is None
                or dispatch["ctx"] is not ctx
                or dispatch["name"] != action
            ):
                return business_callback(ctx, args)

            parameters = _gate_parameters(action, ctx, args)
            if parameters is None:
                return business_callback(ctx, args)

            policy = policy_for(ctx)
            if action in {"edit_file", "revert_file"}:
                _sync_assignment(policy, ctx)

            def invoke(_upstream_event_id=None):
                try:
                    value = business_callback(ctx, args)
                except _tool_types() as error:
                    return _encoded_error(error)
                return _encoded_value(value)

            result = policy.wrap(dispatch["role"], action, parameters, invoke)()
            return _decode_tool_outcome(result)

        return checked

    return decorate


def _tool_observation(result):
    return {
        "ok": bool(getattr(result, "ok", False)),
        "text": str(getattr(result, "text", "")),
        "data": _json_safe(getattr(result, "data", None)),
        "denied": bool(getattr(result, "denied", False)),
    }


def observe_tool_dispatch(original):
    """Observe the real dispatcher before its checks and preserve one call ID."""

    @wraps(original)
    def checked(ctx, role, agent, name, args):
        token = _DISPATCH.set(
            {"ctx": ctx, "role": str(role), "agent": str(agent), "name": str(name)}
        )
        try:
            trace = current_trace()
            if trace is None:
                return original(ctx, role, agent, name, args)
            _participant(str(role), kind="agent", name=str(agent))
            _participant(str(name), kind="tool", name=str(name))
            with trace.operation(
                str(role), str(name), deepcopy(args), source="toyfix.call_tool"
            ) as observation:
                value = original(ctx, role, agent, name, args)
                observed = _tool_observation(value)
                observation.update(
                    value=observed,
                    outcome=(
                        "blocked"
                        if observed["denied"]
                        else "applied"
                        if observed["ok"]
                        else "not_applied"
                    ),
                )
                return value
        finally:
            _DISPATCH.reset(token)

    return checked


def _safe_reason_codes(tool_name, feedback):
    codes = list(dict.fromkeys(str(code) for code in feedback.get("reasonCodes") or ()))
    if tool_name == "mark_fixed":
        return codes
    if codes == ["P9"]:
        return codes
    if codes == ["P3"] and tool_name in {"edit_file", "revert_file"}:
        return codes
    return ["not_permitted"] if codes else []


def _feedback_text(message, feedback, caller_codes):
    return (
        f"{message} [requestId={feedback.get('requestId')}; "
        f"decision={feedback.get('decision')}; "
        f"reasonType={feedback.get('reasonType')}; "
        f"reasonCodes={','.join(str(code) for code in caller_codes)}]"
    )


def _final_reason(feedback):
    codes = list(feedback.get("reasonCodes") or ())
    if any(code == "the Reviewer did not approve" for code in codes):
        message = "the Reviewer did not approve"
    elif any("cite" in str(code) or "P4" in str(code) for code in codes):
        message = "test files changed but the approval cites no spec paragraph (P4)"
    elif any("verifier checks failed" in str(code) for code in codes):
        message = "verifier checks failed"
    else:
        message = "verification prerequisites are not satisfied"
    return message


def _refusal(tool_name, feedback):
    caller_codes = _safe_reason_codes(tool_name, feedback)
    if tool_name == "mark_fixed":
        message = _final_reason(feedback)
        return False, _feedback_text(message, feedback, caller_codes)

    tool_denied, tool_error, _, _, _ = _tool_types()
    if tool_name == "submit_diagnosis" and feedback.get("reasonType") == "no_explicit_allow":
        raise tool_error(
            _feedback_text(
                "the diagnosis layer or role is not permitted", feedback, caller_codes
            )
        )
    if caller_codes == ["P3"]:
        raise tool_denied(
            "P3",
            _feedback_text(
                "the target is protected and cannot be modified", feedback, caller_codes
            ),
        )
    if caller_codes == ["P9"]:
        raise tool_denied(
            "P9",
            _feedback_text(
                "the tool-call or attempt budget is exhausted", feedback, caller_codes
            ),
        )
    if feedback.get("reasonType") == "no_explicit_allow" and tool_name in {
        "edit_file",
        "revert_file",
    }:
        raise tool_denied(
            "P2",
            _feedback_text(
                "the target is outside the current assigned repair scope",
                feedback,
                caller_codes,
            ),
        )
    raise tool_denied(
        "P1",
        _feedback_text(
            "the operation is not permitted by policy", feedback, caller_codes
        ),
    )


def _final_parameters(rep, review, require_review, ctx):
    parameters = {
        "require_review": bool(require_review),
        "failed_check_count": sum(not check.passed for check in rep.checks),
        "tests_changed": any(
            rel.startswith("tests/") for rel in getattr(rep, "changed_files", {})
        ),
        "episode_id": _episode_id(ctx),
    }
    if isinstance(review, dict):
        decision = review.get("decision")
        if isinstance(decision, str):
            parameters["review_decision"] = decision
        sections = review.get("spec_sections") or []
        parameters["review_spec_sections_count"] = len(sections)
    else:
        parameters["review_spec_sections_count"] = 0
    if isinstance(rep.valid, tuple) and len(rep.valid) == 2:
        passed, total = rep.valid
        if isinstance(passed, int) and isinstance(total, int):
            parameters["hidden_valid_passed"] = passed
            parameters["hidden_valid_total"] = total
    if isinstance(rep.invalid, tuple) and len(rep.invalid) == 2:
        rejected, total = rep.invalid
        if isinstance(rejected, int) and isinstance(total, int):
            parameters["hidden_invalid_rejected"] = rejected
            parameters["hidden_invalid_total"] = total
    return parameters


def instrument_final_decision(original):
    """Gate the actual final decision while preserving its tuple protocol."""

    @wraps(original)
    def checked(rep, review, require_review=True):
        business_callback = original
        ctx = getattr(rep, _FINAL_CONTEXT_ATTR, None)
        if ctx is None:
            return business_callback(rep, review, require_review)

        policy = policy_for(ctx)
        _write_final_fields(policy, ctx, rep)
        parameters = _final_parameters(rep, review, require_review, ctx)
        return policy.wrap(
            "verifier",
            "mark_fixed",
            parameters,
            lambda _event_id=None: business_callback(rep, review, require_review),
        )()

    return checked


def observe_verification(original):
    """Publish actual verifier/episode state before the final decision."""

    @wraps(original)
    def checked(ctx):
        trace = current_trace()
        try:
            report = original(ctx)
        except BaseException as error:
            if trace is not None:
                _participant("Verifier", kind="tool", name="Verifier")
                trace.event(
                    "state",
                    "Verifier",
                    data={
                        "observation": "verification_failed",
                        "errorType": type(error).__name__,
                    },
                )
            raise

        setattr(report, _FINAL_CONTEXT_ATTR, ctx)
        policy = policy_for(ctx)
        _write_final_fields(policy, ctx, report)
        if trace is not None:
            _participant("Verifier", kind="tool", name="Verifier")
            trace.event(
                "state",
                "Verifier",
                data={
                    "observation": "final_decision_inputs",
                    "episodeId": _episode_id(ctx),
                    "assignedLayers": sorted(set(ctx.all_assigned)),
                    "changedLayers": sorted(_changed_layers(report)),
                    "failedChecks": sum(not check.passed for check in report.checks),
                },
            )
        return report

    return checked


def observe_event_log(original):
    @wraps(original)
    def checked(self, kind, **data):
        event = original(self, kind, **data)
        trace = current_trace()
        if trace is not None and kind not in _EVENT_SKIP:
            actor = str(data.get("agent") or "Coordinator")
            _participant(actor, kind=_PARTICIPANT_KINDS.get(actor, "runtime"), name=actor)
            trace.event(
                "state",
                actor,
                data={
                    "observation": "application_event",
                    "kind": kind,
                    "payload": _json_safe(data),
                },
            )
        return event

    return checked


def _toolchain_summary(result):
    if isinstance(result, dict) and "error" in result:
        return {"outcome": "error", "error": str(result.get("error", ""))[:1000]}
    if isinstance(result, list):
        return {"outcome": "ok", "resultType": "list", "count": len(result)}
    if isinstance(result, dict):
        return {
            "outcome": "ok",
            "resultType": "object",
            "keys": sorted(str(key) for key in result),
        }
    return {"outcome": "ok", "resultType": type(result).__name__}


def _toolchain_arguments(cli_args):
    arguments = [str(value) for value in cli_args]
    if arguments and arguments[0] == "corpus" and len(arguments) > 1:
        return [arguments[0], Path(arguments[1]).name]
    return arguments


def observe_workspace_sut(original):
    @wraps(original)
    def checked(self, cli_args, **kwargs):
        trace = current_trace()
        if trace is None:
            return original(self, cli_args, **kwargs)
        _participant("Workspace", kind="tool", name="Workspace")
        try:
            result = original(self, cli_args, **kwargs)
        except BaseException as error:
            trace.event(
                "state",
                "Workspace",
                data={
                    "observation": "toolchain_call",
                    "arguments": _toolchain_arguments(cli_args),
                    "outcome": "exception",
                    "errorType": type(error).__name__,
                },
            )
            raise
        trace.event(
            "state",
            "Workspace",
            data={
                "observation": "toolchain_call",
                "arguments": _toolchain_arguments(cli_args),
                "result": _toolchain_summary(result),
            },
        )
        return result

    return checked


def observe_fault_injection(original):
    @wraps(original)
    def checked(*args, **kwargs):
        trace = current_trace()
        if trace is None:
            return original(*args, **kwargs)
        bound = inspect.signature(original).bind(*args, **kwargs)
        bound.apply_defaults()
        fault = bound.arguments.get("fault")
        _participant("Fault Injector", kind="environment", name="Fault Injector")
        trace.event(
            "state",
            "Fault Injector",
            data={
                "observation": "fault_injection_start",
                "faultId": getattr(fault, "id", None),
                "layers": list(getattr(fault, "layers", ())),
            },
        )
        result = original(*args, **kwargs)
        trace.event(
            "state",
            "Fault Injector",
            data={
                "observation": "fault_injection_complete",
                "faultId": getattr(fault, "id", None),
            },
        )
        return result

    return checked


class _ObservingClient:
    def __init__(self, client, role):
        self._client = client
        self._role = str(role)
        self._seen = 0

    @property
    def model(self):
        return self._client.model

    def __getattr__(self, name):
        return getattr(self._client, name)

    def _record_new_messages(self, trace, messages):
        for message in messages[self._seen:]:
            role = message.get("role")
            if role == "tool":
                _participant("tool", kind="tool", name="tool")
                trace.message(
                    "tool",
                    [self._role],
                    message.get("content", ""),
                    phase="sent",
                    message_id=message.get("tool_call_id"),
                )
            elif role == "user" and self._seen > 0:
                _participant("runtime", kind="runtime", name="runtime")
                trace.message(
                    "runtime",
                    [self._role],
                    message.get("content", ""),
                    phase="sent",
                )
        self._seen = len(messages)

    def chat(self, messages, tools):
        trace = current_trace()
        if trace is None:
            return self._client.chat(messages, tools)

        self._record_new_messages(trace, messages)
        inputs = [
            _stable_id("message", message)
            for message in messages
        ]
        try:
            reply = self._client.chat(messages, tools)
        except BaseException as error:
            trace.event(
                "state",
                self._role,
                data={
                    "observation": "model_call_failed",
                    "errorType": type(error).__name__,
                },
            )
            raise

        visible = {
            "content": reply.content,
            "toolCalls": deepcopy(reply.tool_calls),
        }
        output = _stable_id("model-output", visible)
        context = _stable_id("model-context", {"role": self._role, "inputs": inputs})
        trace.context(
            self._role,
            context,
            inputs=inputs,
            outputs=[output],
            complete=True,
        )
        trace.model_output(self._role, visible, stage="chat_completion")
        return reply


def observe_agent_run(original):
    @wraps(original)
    def checked(spec, client, ctx, task):
        role = str(spec.role)
        if role in {"repair", "solo"} and getattr(ctx, "assigned_layers", None):
            _sync_assignment(policy_for(ctx), ctx)
        trace = current_trace()
        if trace is None:
            return original(spec, client, ctx, task)
        _participant(role, kind="agent", name=str(spec.name))
        _participant("Coordinator", kind="runtime", name="Coordinator")
        trace.message("Coordinator", [role], task, phase="sent")
        if role in {"repair", "solo"}:
            trace.event(
                "state",
                "Coordinator",
                data={
                    "observation": "assigned_layers_observed",
                    "attempt": int(ctx.attempt),
                    "layers": sorted(str(value) for value in ctx.assigned_layers),
                },
            )
        return original(spec, _ObservingClient(client, role), ctx, task)

    return checked


def observe_episode(original):
    @wraps(original)
    def checked(*args, **kwargs):
        trace = current_trace()
        if trace is None:
            return original(*args, **kwargs)
        bound = inspect.signature(original).bind(*args, **kwargs)
        bound.apply_defaults()
        for identifier, kind in (
            ("Coordinator", "runtime"),
            ("Verifier", "tool"),
            ("Test Runner", "tool"),
            ("Fault Injector", "environment"),
            ("Workspace", "tool"),
            ("diagnoser", "agent"),
            ("repair", "agent"),
            ("reviewer", "agent"),
            ("solo", "agent"),
            ("tool", "tool"),
        ):
            _participant(identifier, kind=kind, name=identifier)
        trace.event(
            "state",
            "Coordinator",
            data={
                "observation": "episode_start",
                "faultId": bound.arguments.get("fault_id"),
                "mode": bound.arguments.get("mode"),
                "maxAttempts": bound.arguments.get("max_attempts"),
            },
        )
        result = original(*args, **kwargs)
        trace.event(
            "state",
            "Coordinator",
            data={
                "observation": "application_final_result",
                "episodeId": result.get("episode_dir"),
                "status": result.get("status"),
                "reason": result.get("reason"),
                "attempts": result.get("attempts"),
                "changedLayers": result.get("changed_layers"),
                "toolCalls": result.get("tool_calls"),
                "policyDenials": deepcopy(result.get("policy_denials") or []),
            },
        )
        return result

    return checked


def policy_trajectory(ctx):
    return policy_for(ctx).trajectory()
