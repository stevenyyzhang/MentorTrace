"""Offline regression and timing fixture for the public Expression corpus."""
import hashlib
import json
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import expression_runtime as runtime
import expression_routing as routing
import writing_transfer as writing

LIB = ROOT / 'corpus/advisor-expression-v1'


def fixture(folder, count):
    library = folder / 'inputs/expression'
    shutil.copytree(LIB, library)
    records = runtime.read(library / 'records.json')
    items = [{'id': str(i), 'title': r['title'], 'gap': r['section_task']}
             for i, r in enumerate(records[::13][:count])]
    assert len(items) == count
    final = dict(findings=items, candidate_reviews=[
        dict(candidate_id='optional', status='optional', question='compare baseline performance')])
    protocol = dict(expression_version=1, expression_mode='advisor_and_draft', expression_routing=2,
                    advisor_role_division=1)
    def read(path):
        if path.name == 'protocol.json':
            return protocol
        if path.name == 'response.json':
            return final
        return runtime.read(path)

    workflow = SimpleNamespace(read=read,
                               goodpaper_enabled=lambda _: False, all_runtime_cards=lambda _: [],
                               branch_stages=lambda _: [], sha=lambda _: 'fixture')
    return workflow


def digest(packet):
    return hashlib.sha256(json.dumps(packet, sort_keys=True).encode()).hexdigest()


class Regression(unittest.TestCase):
    def test_packet(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            packet = writing.packet(run, fixture(run, 100))
            self.assertEqual(len(packet['draft_expression_links']), 101)
            self.assertEqual(digest(packet), '304e09ebc3a01cc118961c3dd238ae218696b7bd2c1506d3b5b8e0534de0fc1c')

    def test_draft_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            workflow = fixture(run, 5)
            workflow.read(Path('protocol.json'))['expression_mode'] = 'draft_only'
            self.assertEqual(digest(writing.packet(run, workflow)), '048829b698fa9ca8901b6f85d713550f79e6d40a5ee66316e4c1babb26968ee6')

    def test_overlay(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            fixture(run, 1)
            lib = run / 'inputs/expression'
            source = runtime.ExpressionLibrary(lib)
            record = next(r for r in runtime.view(source, source.by_id)['records']
                          if r['concern_ids'] and any(map(routing.eligible, r['language_features'])))
            cid = record['concern_ids'][0]
            def selected():
                return routing.route(lib, [{'id': 'x'}], concern_links={'x': [cid]},
                                     top_k=2000)[0]['expression_ids']
            self.assertIn(record['id'], selected())
            overlay = lib.parent / 'expression_concern_links.json'
            table = {'corpus_sha256': {'corpus/advisor-expression-v1/records.json':
                                       runtime.sha(lib / 'records.json')},
                     'links': [dict(expression_id=record['id'], concern_id=cid, kind='historical')]}
            overlay.write_text(json.dumps(table))
            self.assertNotIn(record['id'], selected())
            (lib / 'records.json').write_bytes(b'[]')
            with self.assertRaisesRegex(ValueError, 'overlay'):
                selected()

    def test_duplicate_targets(self):
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            routing.route(LIB, [{'id': 'x'}] * 2)


if __name__ == '__main__':
    if '--benchmark' in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp)
            workflow = fixture(run, 100)
            times = []
            for _ in range(5):
                start = time.perf_counter()
                packet = writing.packet(run, workflow)
                times.append(time.perf_counter() - start)
            print(statistics.median(times), digest(packet))
    else:
        unittest.main()
