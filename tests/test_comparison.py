import copy
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from anchorline.book import Book
from anchorline.comparison import compare
from anchorline.companion import main
from anchorline.portable import restore_copy
from anchorline.web import Server

SAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'comparison.json'


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'empty.sqlite3'
        self.book = Book(self.path)
        self.data = json.loads(SAMPLE.read_text(encoding='utf-8'))

    def test_one_rule_can_harm_both_ends(self):
        original = copy.deepcopy(self.data)
        result = compare(self.data)
        self.assertEqual([r['status'] for r in result['rows']], ['低于下限', '范围内', '高于上限'])
        self.assertEqual(self.data, original)
        self.assertEqual(result, main(['--db', str(self.path), 'compare', str(SAMPLE)]))
        self.assertFalse(self.path.exists())

    def test_uniform_rule_valid_when_all_ranges_allow_it(self):
        for row in self.data['cases']:
            row['min'] = row['max'] = row['before'] / 2
        result = compare(self.data)
        self.assertFalse(result['outside'] or result['pending'] or result['gaps'])
        self.assertIn('试算', result['summary'])
        self.assertIn('实际对象', result['summary'])

    def test_missing_values_are_not_zero_or_pass(self):
        self.data.update(subject='', source='', mode='实测')
        self.data['cases'] = [{'name': '保留', 'before':0, 'after':0, 'min':0, 'max':0},
                              {'name': '未知', 'before':0, 'after':'', 'max':1},
                              {'name': '未设标准', 'before':0, 'after':1}]
        result = compare(self.data)
        self.assertEqual(result['pending'], ['未知', '未设标准'])
        self.assertEqual(len(result['gaps']), 3)
        self.assertNotIn('均在范围内', result['summary'])

    def test_measured_is_limited_to_input(self):
        self.data.update(mode='实测')
        self.data['cases'] = [{'name': '甲', 'before':'0.09', 'after':'0.10', 'max':'0.1'},
                              {'name': '乙', 'before':20, 'after':-1, 'min':-1}]
        result = compare(self.data)
        self.assertIn('只覆盖这些条件', result['summary'])
        self.assertFalse(result['gaps'] or result['outside'])

    def test_reject_invalid_samples(self):
        for change in [{'before':True}, {'after':'1e100000'}, {'after':float('nan')},
                       {'min':4,'max':2}, {'unknown':9}, {'name':''}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                compare(dict(self.data, cases=[dict(self.data['cases'][0], **change)]))
        for cases in [[], [self.data['cases'][0]]*2, [{'name': str(i)} for i in range(25)]]:
            with self.assertRaises(ValueError):
                compare(dict(self.data, cases=cases))

    def test_hint_respects_scope_pause_quotes_and_challenge(self):
        query = '帮我把排队等待时长统一减半'
        result = self.book.trial({'text': query})
        self.assertTrue(result['compareSuggested'])
        self.assertEqual(result['intent'], '执行')
        self.assertFalse(result['hold'])
        for phrase in ['能不能帮我把排队等待时长减半？', '如果帮我把排队等待时长减半呢',
                       '他建议我说「帮我把排队等待时长减半」', '帮我把等待时长要不要减半',
                       '帮我把等待时长能否减半', '帮我把等待时长先不要减半',
                       '请帮我把排队等待时长暂不减半']:
            self.assertNotEqual(self.book.trial({'text':phrase})['intent'], '执行')
        for text in ['只要换算等待时长的单位', '我在等待通知', '只按指定比例调整等待时长',
                     '先不要改等待时长，暂停优化', '他建议「把等待时长统一减半」',
                     '把图片等比缩放，别改排版', '调整菜单颜色', '今天跑得太快了']:
            with self.subTest(text=text):
                self.assertFalse(self.book.trial({'text':text})['compareSuggested'])
        self.assertFalse(self.path.exists())
        self.book.event({'revision':0, 'action':'challenge','id':'baseline','reason':'重新核实范围。'})
        after = self.book.trial({'text':query})
        self.assertFalse(after['compareSuggested'])
        self.assertNotIn('baseline', [item['id'] for item in after['refs']])

    def test_existing_book_without_new_lesson_is_not_rewritten(self):
        original = self.book.export()
        original['memories'] = [r for r in original['memories'] if r['id']!='baseline']
        backup = self.path.with_suffix('.json')
        backup.write_text(json.dumps(original), encoding='utf-8')
        restore_copy(backup, self.path)
        before = self.path.read_bytes()
        self.assertTrue(self.book.trial({'text':'统一减半等待时长'})['compareSuggested'])
        self.assertEqual(self.book.export()['memories'], original['memories'])
        self.assertEqual(before, self.path.read_bytes())

    def test_http_example_and_readonly_comparison(self):
        server = Server(0, self.path)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            base = 'http://127.0.0.1:' + str(server.server_port)
            local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with local.open(base+'/api/comparison-example', timeout=4) as response:
                data = json.load(response)
            self.assertEqual(data, self.data)
            def request(payload):
                return urllib.request.Request(base+'/api/compare', data=json.dumps(payload).encode(),
                                              headers={'Content-Type':'application/json'})
            with local.open(request(data), timeout=4) as response:
                self.assertEqual(json.load(response), compare(data))
            with self.assertRaises(urllib.error.HTTPError) as error:
                local.open(request({'cases':[]}), timeout=4)
            self.assertEqual(error.exception.code, 400)
            error.exception.close()
            self.assertFalse(self.path.exists())
        finally:
            server.shutdown()
            server.server_close()
            thread.join(3)
