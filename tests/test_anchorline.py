import json
import tempfile
import unittest
from pathlib import Path

from anchorline.book import Book, Stale
from anchorline.portable import restore_copy
from anchorline.rules import route

class AnchorlineTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.db=Path(self.tmp.name)/'test.sqlite3'
        self.book=Book(self.db)
    def tearDown(self): self.tmp.cleanup()
    def test_public_seed_is_usable_and_intent_boundaries_hold(self):
        self.assertTrue(self.book.report()['available'] >= 5)
        self.assertEqual(route('这个方向你有什么想法？'),'讨论')
        self.assertEqual(route('我认同了，可以开始设计制作了。'),'执行')
        self.assertEqual(route('我没让你动手，先等等。'),'暂停')
        self.assertEqual(route('请指出这个判断的反面证据。'),'判断')
        self.assertEqual(route('他对我说「可以开始制作了」'),'讨论')
    def test_challenge_restore_and_history(self):
        before=self.book.snapshot()['revision']
        self.book.event({'revision':before,'action':'challenge','id':'purpose','reason':'这个例子需要先核对转述边界。'})
        self.assertEqual(self.book.snapshot()['records'][0]['blocked'],'待复核')
        self.book.event({'revision':1,'action':'restore','id':'purpose','to':1,'reviewed':True,'reason':'正反例、例外和范围已重新核对。'})
        current=next(x for x in self.book.snapshot()['records'] if x['id']=='purpose')
        self.assertEqual(current['status'],'使用中');self.assertEqual(current['rev'],3)
        self.assertEqual(len(self.book.history('purpose')['versions']),3)
    def test_stale_write_does_not_overwrite(self):
        self.book.event({'revision':0,'action':'challenge','id':'purpose','reason':'先暂停此条提示。'})
        with self.assertRaises(Stale):self.book.event({'revision':0,'action':'disable','id':'purpose','reason':'旧页面提交。'})
    def test_trial_never_saves_input(self):
        result=self.book.trial({'text':'按五千元先试算一下。'})
        self.assertEqual(result['intent'],'讨论');self.assertTrue(result['cautions'])
        self.assertEqual(self.book.read()[0],0)
    def test_backup_restore_only_to_new_file(self):
        backup=Path(self.tmp.name)/'backup.json';backup.write_text(json.dumps(self.book.export(),ensure_ascii=False),encoding='utf-8')
        dest=Path(self.tmp.name)/'copy.sqlite3';copy=restore_copy(backup,dest)
        self.assertEqual(copy['revision'],0);self.assertTrue(dest.exists())
        with self.assertRaises(ValueError):restore_copy(backup,dest)

if __name__=='__main__':unittest.main()
