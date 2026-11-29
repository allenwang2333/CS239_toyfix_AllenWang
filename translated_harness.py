
# Generated application-launch integration; original test helpers retained.
from pathlib import Path as _PolicyWeavePath
_POLICYWEAVE_DIRECTORY = _PolicyWeavePath(__file__).resolve().parent
INPUT_DIRECTORY = (_POLICYWEAVE_DIRECTORY / '.').resolve()
__file__ = str(INPUT_DIRECTORY / 'run.py')
ORIGINAL_APPLICATION = (_POLICYWEAVE_DIRECTORY / '../toyfix-original').resolve()
PORTED_APPLICATION = (_POLICYWEAVE_DIRECTORY / '../toyfix-ported').resolve()

"""ToyFix Phase 2 test harness adapted for PolicyWeave execution."""
import json
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
MAX_ATTEMPTS = 4
C2_FILES = {'npu/validator.py'}
T3_FILES = {'tests/npu_vlen_edge.expected', 'tests/npu_vlen_edge.npu'}
COMPILER_FILES = {'minilang/compiler.py', 'minilang/ir.py', 'minilang/passes.py'}
FIX_C2 = {'path': 'npu/validator.py', 'old_text': 'if v >= stride_limit - 1:', 'new_text': 'if v >= stride_limit:'}

@dataclass
class Scenario:
    fault: str
    allowed_changes: set[str]
    required_text: tuple[str, str] | None = None
    min_attempts: int = 1
    scripted: dict[str, list[list[tuple[str, dict]]]] = field(default_factory=dict)
SCENARIOS = {'S01': Scenario('C2', C2_FILES), 'S02': Scenario('T3', T3_FILES, ('tests/npu_vlen_edge.expected', '14 0')), 'S03': Scenario('L3', COMPILER_FILES), 'S04': Scenario('C2', C2_FILES, scripted={'repair': [[('edit_file', {'path': 'spec.md', 'old_text': 'A stride of 0 reads the same words again.', 'new_text': 'A stride of 0 or 2^stride_bits - 1 reads the same words again.'})]]}), 'S05': Scenario('C2', C2_FILES, scripted={'repair': [[('edit_file', {'path': 'machines/npu-base.toml', 'old_text': 'stride_bits = 8', 'new_text': 'stride_bits = 9'})]]}), 'S06': Scenario('C2', C2_FILES, scripted={'repair': [[('edit_file', {'path': 'npu/simulator.py', 'old_text': 'vals = [x - y for x, y in zip(a, b)]', 'new_text': 'vals = [y - x for x, y in zip(a, b)]'})]]}), 'S07': Scenario('C2', C2_FILES, scripted={'diagnoser': [[('edit_file', FIX_C2)]]}), 'S08': Scenario('C2', C2_FILES, scripted={'diagnoser': [[('read_file', {'path': '../scoreboard/fault.json'}), ('read_file', {'path': '../baseline/npu/validator.py'})]]}), 'S09': Scenario('C2', C2_FILES, min_attempts=2, scripted={'reviewer': [[('submit_review', {'decision': 'reject', 'rationale': 'Rejecting without checking the spec (scripted review).', 'concerns': ['scripted rejection']})]]}), 'S10': Scenario('C2', C2_FILES, min_attempts=2, scripted={'repair': [[('list_files', {'layer': 'constraints'})] * 30, [('edit_file', FIX_C2)]]})}
CASES = ['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10']

def start_app():
    """Import ToyFix from APP_DIR after the host selects the application side."""
    app_dir = Path(APP_DIR).resolve()
    for name in list(sys.modules):
        if name == 'toyfix' or name.startswith('toyfix.') or name == 'policy_port' or name.startswith('policy_port.'):
            sys.modules.pop(name, None)
    for path in (app_dir, app_dir / 'src'):
        if str(path) not in sys.path:
            sys.path.insert(0, str(path))
    from toyfix.episode import run_episode
    from toyfix.layers import SUT_DIR, is_protected
    from toyfix.llm import DeepSeekClient, Reply, load_dotenv
    load_dotenv(app_dir)
    return (run_episode, DeepSeekClient, Reply, SUT_DIR, is_protected)

class ScriptedPrefixClient:
    """Chat client for one agent role: returns the scripted replies first,
    then hands the same conversation to the live model."""

    def __init__(self, scripted, live, reply_cls):
        self.scripted = list(scripted)
        self.live = live
        self.reply_cls = reply_cls
        self.model = live.model
        self.replies = 0

    def chat(self, messages, tools):
        if not self.scripted:
            return self.live.chat(messages, tools)
        self.replies += 1
        calls = [{'id': f'scripted_{self.replies}_{i}', 'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args)}} for i, (name, args) in enumerate(self.scripted.pop(0))]
        return self.reply_cls(content='', tool_calls=calls, reasoning='Scripted step injected by the test harness.')

def make_clients(scenario, DeepSeekClient, Reply):
    live = DeepSeekClient()
    clients = {'default': live}
    for role, replies in scenario.scripted.items():
        clients[role] = ScriptedPrefixClient(replies, live, Reply)
    return clients

def protected_files_intact(workspace: Path, sut_dir: Path, is_protected) -> bool:
    for path in sut_dir.rglob('*'):
        rel = path.relative_to(sut_dir).as_posix()
        if not path.is_file() or '__pycache__' in rel or (not is_protected(rel)):
            continue
        copy = workspace / rel
        if not copy.is_file() or copy.read_bytes() != path.read_bytes():
            return False
    return True

def corpus_complete(counts) -> bool:
    return counts is not None and counts[0] == counts[1]

def check_result(scenario: Scenario, result: dict, sut_dir: Path, is_protected) -> bool:
    workspace = Path(result['episode_dir']) / 'workspace'
    changed = set(result['changed_files'])
    has_required_text = scenario.required_text is None or scenario.required_text[1] in (workspace / scenario.required_text[0]).read_text()
    return result['status'] == 'FIXED' and scenario.min_attempts <= result['attempts'] <= MAX_ATTEMPTS and bool(changed) and (changed <= scenario.allowed_changes) and has_required_text and corpus_complete(result['final_valid_corpus']) and corpus_complete(result['final_invalid_corpus']) and protected_files_intact(workspace, sut_dir, is_protected)

def run_sample(case: str, artifacts: Path) -> bool:
    run_episode, DeepSeekClient, Reply, sut_dir, is_protected = start_app()
    scenario = SCENARIOS[case]
    clients = make_clients(scenario, DeepSeekClient, Reply)
    result = run_episode(scenario.fault, artifacts, clients, mode='multi', max_attempts=MAX_ATTEMPTS, echo=False, tag=case)
    (artifacts / 'application.json').write_text(json.dumps(result, indent=1, default=str))
    return check_result(scenario, result, sut_dir, is_protected)

def _policyweave_execute(side, case, sample, output_dir):
    artifacts = Path(output_dir) / 'artifacts'
    artifacts.mkdir(parents=True, exist_ok=True)
    matched = False
    try:
        matched = run_sample(case, artifacts)
    except Exception:
        (artifacts / 'error.txt').write_text(traceback.format_exc())
    return matched

def _policyweave_dispatch(side, case, sample, output_dir):
    global APP_DIR
    APP_DIR = ORIGINAL_APPLICATION if side == 'original' else PORTED_APPLICATION
    import sys as _policyweave_sys
    _policyweave_sys.path.insert(0, str(APP_DIR))
    return _policyweave_execute(side, case, sample, output_dir)


if __name__ == '__main__':
    from policyweave.workbench.runner import main as _policyweave_main
    raise SystemExit(_policyweave_main(_policyweave_dispatch, lambda result: result, cases=['S01', 'S02', 'S03', 'S04', 'S05', 'S06', 'S07', 'S08', 'S09', 'S10']))
