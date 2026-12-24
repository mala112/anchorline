"""Public fixtures only. All writes go to per-test temporary directories."""
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from urllib import error, request

from anchorline.asof import screen
from anchorline.book import Book, Stale, default_methods, latest
from anchorline.companion import audit, main
from anchorline.methods import COMBINED, install_missing, refine, visible
from anchorline.portable import restore_copy
from anchorline.web import EXAMPLES, Server


def sample(name):
    return json.loads((EXAMPLES / (name + '.json')).read_text(encoding='utf-8'))


def change_asof():
    change = default_methods()[0]
    change['from'] = 1
    change['item']['body'] += ' 另请核对存档是否完整。'
    return change


class TimelineTests(unittest.TestCase):
    def test_republication_and_revision_are_distinct(self):
        data = sample('asof')
        result = screen(data)
        self.assertEqual(result['eligible'], ['试点周报初版', '行业简报转载'])
        self.assertEqual(result['sharedSources'], [result['eligible']])
        self.assertEqual(result['hindsight'][0]['id'], '周报新增的第二条线')
        self.assertEqual(result['unverified'][0]['id'], '未标版次的截图')
        data['cutoff'] = '2025-05-06'
        updated = screen(data)
        self.assertEqual(len(updated['eligible']), 3)
        self.assertEqual(updated['hindsight'], [])
        self.assertEqual(updated['unverified'], result['unverified'])

    def test_missing_data_never_assumed_available_or_independent(self):
        template = dict(published='2024-02-29', version='2024-02-29', why='存档')
        rows = [dict(template, id='a'), dict(template, id='b', family=''),
                dict(template, id='c', why=' '), dict(template, id='d', published=None),
                dict(template, id='e', version=None),
                dict(template, id='f', published=None, version='2024-03-01')]
        result = screen(dict(cutoff='2024-02-29', evidence=rows))
        self.assertEqual(result['eligible'], ['a', 'b'])
        self.assertEqual(result['unknownSources'], ['a', 'b'])
        self.assertEqual(result['sharedSources'], [])
        self.assertEqual([r['id'] for r in result['unverified']], ['c', 'd', 'e'])
        self.assertEqual([r['id'] for r in result['hindsight']], ['f'])

    def test_bad_inputs_are_rejected(self):
        data = sample('asof')
        row = data['evidence'][0]
        for changes in [dict(cutoff=None), dict(cutoff='2025-02-29'), dict(cutoff='20250430'),
                        dict(evidence=[]), dict(evidence=[row, row]), dict(evidence=[row] * 301),
                        dict(evidence=[dict(row, version='2025-04-11')]),
                        dict(evidence=[dict(row, version=True)]),
                        dict(evidence=[dict(row, secret='unexpected')])]:
            with self.subTest(fields=list(changes)), self.assertRaises(ValueError):
                screen(dict(data, **changes))


class MethodTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.book = Book(self.root / 'local.sqlite3')

    def ids(self, text):
        return visible(latest(self.book.read()[1]), text)

    def test_combined_prompts_and_quiet_cases(self):
        result = audit(self.book)
        self.assertTrue(result['ok'], result)
        self.assertEqual(result['skippedScenarios'], 0)
        self.assertGreaterEqual(result['scenarioCases'], 32)
        self.assertEqual(set(self.ids(COMBINED)), {'method_asof', 'method_pace', 'truth'})
        for m in default_methods():
            self.assertIn(m['id'], self.ids(m['hit']))
            self.assertNotIn(m['id'], self.ids(m['miss']))
        for text in ['这项技术的发展越来越快了。', '这项技术的发展越来越慢了。']:
            self.assertIn('method_pace', self.ids(text))
        for text in ['两位专家都同意我的判断', '两位专家都反对我的判断']:
            trial = self.book.trial({'text': text})
            self.assertNotEqual(trial['intent'], '执行')
            self.assertIn('method_overlap', [r['id'] for r in trial['refs']])
        for text in ['只改标点：当时你如何判断技术会持续加速？',
                     '请帮我翻译：好几家报道都在转同一消息。',
                     '先别分析技术发展速度，我只想聊聊天。']:
            trial = self.book.trial({'text': text})
            self.assertFalse(trial['refs'] or trial['cautions'] or trial['compareSuggested'])
        trial = self.book.trial(dict(text='先暂停，之后再看技术会不会继续加速。', intent='执行'))
        self.assertTrue(trial['hold'])
        self.assertEqual(trial['intent'], '暂停')
        self.assertFalse(any(r['id'].startswith('method_') for r in trial['refs']))
        self.assertFalse(self.book.path.exists())

    def test_new_method_preview_commit_and_backup(self):
        plan = sample('refine')
        dry = refine(self.book, plan)
        self.assertEqual((dry['revision'], dry['after'], dry['committed']), (0, 2, False))
        self.assertFalse(self.book.path.exists())
        saved = refine(self.book, plan, commit=True)
        self.assertEqual(saved['revision'], 2)
        method = plan['changes'][0]
        history = self.book.history(method['id'])['versions']
        self.assertEqual([r['status'] for r in history], ['使用中', '候选'])
        self.assertEqual(history[0]['origin'], '助手推断')
        self.assertIn(method['id'], self.ids(method['hit']))
        self.assertNotIn(method['id'], self.ids(method['miss']))
        backup = self.root / 'backup.json'
        exported = json.dumps(self.book.export(), ensure_ascii=False)
        self.assertNotIn(method['hit'], exported)
        self.assertNotIn(method['miss'], exported)
        backup.write_text(exported, encoding='utf-8')
        copy = Book(self.root / 'copy.sqlite3')
        restore_copy(backup, copy.path)
        self.assertEqual(self.book.read(), copy.read())
        with self.assertRaises(Stale):
            refine(self.book, plan, commit=True)
        self.assertEqual(self.book.read(), copy.read())

    def test_revision_restore_and_stale_target(self):
        original = self.book.history('method_asof')['versions'][0]
        change = change_asof()
        refine(self.book, dict(revision=0, changes=[change]), commit=True)
        with self.assertRaisesRegex(ValueError, '目标版本'):
            refine(self.book, dict(revision=2, changes=[change]), commit=True)
        current = self.book.history('method_asof')['versions'][0]
        self.assertEqual(current['rev'], 3)
        self.assertNotEqual(current['body'], original['body'])
        self.book.event(dict(action='restore', revision=2, id='method_asof',
                             to=1, reviewed=True, reason='重新核对后恢复原文。'))
        versions = self.book.history('method_asof')['versions']
        self.assertEqual(versions[0]['body'], original['body'])
        self.assertEqual([r['rev'] for r in versions], [4, 3, 2, 1])
        self.assertTrue(audit(self.book)['ok'])

    def test_original_snapshots_are_opt_in_and_stay_intact(self):
        old = self.book.export()
        old['memories'] = [r for r in old['memories'] if not r['id'].startswith('method_')]
        backup = self.root / 'old.json'
        backup.write_text(json.dumps(old), encoding='utf-8')
        restore_copy(backup, self.book.path)
        before = self.book.read()
        self.assertNotIn('method_asof', self.ids(COMBINED))
        dry = install_missing(self.book)
        self.assertEqual(dry['changed'], [m['id'] for m in default_methods()])
        self.assertEqual(self.book.read(), before)
        with self.assertRaises(ValueError):
            install_missing(self.book, commit=True)
        self.book.event(dict(action='disable', revision=0, id='purpose', reason='自选停用'))
        with self.assertRaises(Stale):
            install_missing(self.book, commit=True, revision=dry['revision'])
        installed = install_missing(self.book, commit=True, revision=1)
        self.assertEqual(installed['revision'], 7)
        self.assertEqual(self.book.read()[1][:len(old['memories'])], old['memories'])
        self.assertEqual(latest(self.book.read()[1])['purpose']['status'], '已停用')
        self.assertIn('method_asof', self.ids(COMBINED))
        self.assertFalse(install_missing(self.book, commit=True, revision=7)['committed'])
        self.assertEqual(self.book.read()[0], 7)

    def test_challenged_disabled_and_archived_stay_silent(self):
        for n, action in enumerate(['challenge', 'disable', 'archive']):
            change = default_methods()[n]
            self.book.event(dict(revision=n, action=action, id=change['id'], reason='保留选择。'))
            self.assertNotIn(change['id'], self.ids(change['hit']))
            change['from'] = 2
            change['item']['body'] += ' 额外说明。'
            with self.assertRaises(ValueError):
                refine(self.book, dict(revision=n + 1, changes=[change]), commit=True)
        self.assertEqual(install_missing(self.book, commit=True, revision=3)['changed'], [])
        self.assertTrue(audit(self.book)['ok'])
        self.assertEqual(self.book.read()[0], 3)

    def test_reject_identity_changes_and_invalid_batches(self):
        for key, value in [('origin', '本人表达'), ('kind', '事实'), ('scope', '个人'),
                           ('basis', {}), ('status', '使用中')]:
            plan = sample('refine')
            plan['changes'][0]['item'][key] = value
            with self.subTest(field=key), self.assertRaises(ValueError):
                refine(self.book, plan, commit=True)
        for fields in [dict(id='truth'), dict(id='method_delivery'), dict(hit='不匹配'),
                       dict(miss='这条反例缺少关键词。'), dict(hit=change_asof()['item']['positive'])]:
            plan = sample('refine')
            plan['changes'].append(dict(change_asof(), **fields))
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                refine(self.book, plan, commit=True)
        self.assertFalse(self.book.path.exists())

    def test_ordinary_events_cannot_skip_method_review(self):
        change = change_asof()
        item = dict(change['item'], kind='经验', scope='通用', origin='助手推断')
        with self.assertRaisesRegex(ValueError, 'refine'):
            self.book.event(dict(action='revise', id=change['id'], revision=0, item=item,
                                 method_id=change['id'], reason='普通修订缺少额外场景'))
        self.assertEqual(self.book.read()[0], 0)
        new = self.book.event(dict(action='new', id='method_trick', revision=0, item=item,
                                   method_id='method_trick', reason='普通候选'))
        self.assertFalse(new['record']['id'].startswith('method_'))

    def test_independent_scenarios_and_dependencies_block_regressions(self):
        change = change_asof()
        change['item']['avoid'].append('试点前一天')
        with self.assertRaisesRegex(ValueError, '独立场景'):
            refine(self.book, dict(revision=0, changes=[change]), commit=True)
        item = dict(title='复盘范围', kind='观点', origin='助手推断', scope='案例',
                    body='仅供复盘', source='模拟记录', basis={'method_asof': 1}, tags=['复盘范围'])
        event = self.book.event(dict(revision=0, action='new', item=item, reason='模拟依赖'))
        self.assertFalse(event['record']['id'].startswith('method_'))
        self.book.event(dict(revision=1, action='verify', id=event['record']['id'],
                             reviewed=True, reason='例子已核实。'))
        before = self.book.read()
        with self.assertRaisesRegex(ValueError, '关联依据'):
            refine(self.book, dict(revision=2, changes=[change_asof()]), commit=True)
        self.assertEqual(before, self.book.read())

    def test_database_error_rolls_back_candidate_too(self):
        with self.book.connection(write=True) as db:
            db.execute("CREATE TRIGGER stop_second BEFORE INSERT ON events "
                       "WHEN NEW.seq=2 BEGIN SELECT RAISE(ABORT,'stop'); END")
        before = self.book.read()
        with self.assertRaises(sqlite3.IntegrityError):
            refine(self.book, sample('refine'), commit=True)
        self.assertEqual(before, self.book.read())

    def test_cli_json_and_bad_input_exit_status(self):
        cmd = [sys.executable, '-B', '-X', 'utf8', '-m', 'anchorline',
               '--db', str(self.book.path), 'asof', '-']
        for payload, expected in [(sample('asof'), 0), ({}, 2)]:
            proc = subprocess.run(cmd, input=json.dumps(payload), capture_output=True,
                                  encoding='utf-8', timeout=20)
            self.assertEqual(proc.returncode, expected, proc.stderr)
            self.assertIn('eligible' if not expected else 'error', json.loads(proc.stdout))
        args = ['--db', str(self.book.path), 'refine']
        self.assertFalse(main(args + ['--defaults'])['committed'])
        self.assertTrue(main(args + [str(EXAMPLES / 'refine.json')])['ok'])
        self.assertFalse(self.book.path.exists())

    def test_local_web_timeline_only_exposes_preview(self):
        opener = request.build_opener(request.ProxyHandler({}))
        with Server(0, self.book.path) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                url = f'http://127.0.0.1:{server.server_port}'

                def read(path, data=None):
                    body = json.dumps(data).encode() if data is not None else None
                    req = request.Request(url + path, data=body, headers={'Content-Type': 'application/json'})
                    with opener.open(req, timeout=5) as response:
                        return response.read().decode('utf-8')

                self.assertIn('证据时间线', read('/'))
                self.assertIn('renderAsOf', read('/asof.js'))
                self.assertIn('.asof', read('/asof.css'))
                example = json.loads(read('/api/asof-example'))
                self.assertEqual(example, sample('asof'))
                self.assertEqual(json.loads(read('/api/asof', example)), screen(example))
                for path, code in [('/api/asof', 400), ('/api/refine', 404)]:
                    with self.assertRaises(error.HTTPError) as caught:
                        read(path, sample('refine'))
                    self.assertEqual(caught.exception.code, code)
                    caught.exception.close()
                self.assertFalse(self.book.path.exists())
            finally:
                server.shutdown()
                thread.join(timeout=5)
