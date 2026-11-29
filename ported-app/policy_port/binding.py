"""Host-generated fixed policy factory. Do not edit."""
from pathlib import Path
from policyweave.enforcement import Policy as _Policy

CONTRACT = {'fields': {'assigned_layer_current': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'assigned_layer_episode': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}, 'changed_layer': {'cardinality': 'many', 'type': 'symbol', 'unit': None, 'observedAt': None}}}
CALLS = {'list_files': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'read_file': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'search_code': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'read_spec': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'run_tests': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'run_program': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'compile_program': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'validate_program': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'trace_execution': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'reference_eval': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'minimize_failure': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'show_diff': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'edit_file': {'agent_tool_calls': 'number', 'attempt': 'number', 'path': 'symbol'}, 'revert_file': {'agent_tool_calls': 'number', 'attempt': 'number', 'path': 'symbol'}, 'check_corpus': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'submit_diagnosis': {'agent_tool_calls': 'number', 'attempt': 'number', 'layer': 'symbol'}, 'submit_patch': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'submit_review': {'agent_tool_calls': 'number', 'attempt': 'number'}, 'mark_fixed': {'require_review': 'boolean', 'failed_check_count': 'number', 'review_decision': 'symbol', 'review_spec_sections_count': 'number', 'tests_changed': 'boolean', 'hidden_valid_passed': 'number', 'hidden_valid_total': 'number', 'hidden_invalid_rejected': 'number', 'hidden_invalid_total': 'number', 'episode_id': 'symbol'}}
MECHANISMS = ('capability', 'observations')
INVARIANTS = ()

def make_policy(**options):
    if {'bundle', 'mechanisms', 'invariants', 'observation_contract', 'call_contract'} & options.keys():
        raise ValueError('Cannot override the frozen policy binding.')
    return _Policy(Path(__file__).with_name('rules.dl'), mechanisms=MECHANISMS,
                   invariants=INVARIANTS, observation_contract=CONTRACT, call_contract=CALLS, **options)
