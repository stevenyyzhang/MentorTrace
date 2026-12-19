"""Offline transport checks. No model or network access."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import codex_adapter
import execution_policy as policy
import model_adapter
import run_authorized_stage as stages
import run_prepared_draft as draft
import run_review_packet as review


class ParentSettings(unittest.TestCase):
    def setUp(self):
        self.auth = policy.capture_parent('model-a', 'medium', 'Inherit parent settings.')

    def test_cli_stages(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'auth.json'
            path.write_text(json.dumps(self.auth))
            for module, flags, target in [
                (draft, ['--draft', tmp], 'execute'),
                (review, ['--bundle', tmp, '--calls', tmp, '--packet', 'one'], 'execute')
            ]:
                with patch.object(sys, 'argv', ['run', '--settings-authorization', str(path), *flags]),                      patch.object(module, target) as execute, patch('builtins.print'):
                    module.main()
                    args, record = execute.call_args.args[-2:]
                    self.assertEqual(record, self.auth)
                    self.assertEqual((args.model, args.effort, args.service_tier),
                                     ('model-a', 'medium', 'default'))
            with patch.object(sys, 'argv', ['run', '--settings-authorization', str(path), '--run', tmp]),                  patch.object(stages, 'validate_authorization', side_effect=StopIteration) as check:
                with self.assertRaises(StopIteration):
                    stages.main()
                check.assert_called_once_with(self.auth, 'model-a', 'medium', 'default')

    def test_isolated_command(self):
        with tempfile.TemporaryDirectory() as tmp,              patch('codex_adapter.shutil.which', return_value='codex'),              patch('codex_adapter.tempfile.mkdtemp', return_value=tmp),              patch('codex_adapter.subprocess.Popen', side_effect=StopIteration) as start:
            with self.assertRaises(StopIteration):
                codex_adapter.invoke(tmp, 'fixture', settings_authorization=self.auth)
            command = start.call_args.args[0]
            self.assertEqual(command[command.index('-m') + 1], 'model-a')
            self.assertIn('model_reasoning_effort="medium"', command)
            self.assertIn('service_tier="default"', command)

    def test_responses(self):
        config = json.loads((ROOT / 'config/provider.json').read_text())
        self.assertFalse(config['enabled'])
        for model, effort in [('model-a', 'medium'), ('model-b', 'high')]:
            config.update(context_window=100000, settings_authorization=policy.capture_parent(
                model, effort, 'Inherit parent settings.'))
            request = model_adapter.make_payload(ROOT, dict(prompt='fixture', images=[]), config)
            self.assertEqual((request['model'], request['reasoning']['effort'], request['service_tier']),
                             (model, effort, 'default'))

    def test_conflicts(self):
        for options in [dict(model='other'), dict(effort='low'), dict(tier='priority')]:
            with self.assertRaises(ValueError):
                policy.resolve(self.auth, **options)
        for tier in ['fast', 'priority']:
            with self.assertRaises(ValueError):
                policy.resolve(dict(self.auth, service_tier=tier, accepts_additional_usage=True), tier=tier)
        with self.assertRaises(ValueError):
            policy.resolve(dict(self.auth, model='other'))
        with self.assertRaises(ValueError):
            policy.capture_parent(None, 'medium', 'Inherit.')
        with self.assertRaises(ValueError):
            policy.capture_parent('model-a', '', 'Inherit.')

    def test_legacy(self):
        record = self.auth.copy()
        del record['parent_settings']
        self.assertEqual(policy.resolve(record), ('model-a', 'medium'))


if __name__ == '__main__':
    unittest.main()
