"""Anchorline 的本机协作助手。默认只读，检查语句不写入记录。"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from .book import Book, DEFAULT_PATH, INTENTS, Stale
from .portable import restore_copy
from .rules import route
from .comparison import compare
from .asof import screen
from .methods import inspect_methods, install_missing, refine

def audit(book):
    data=book.snapshot()
    # 这些表达与经验条目内的正反例分开维护，防止只测记住的例句。
    cases=[
        ('关于这个做法你有什么想法','讨论'),('先聊聊有哪些办法','讨论'),
        ('能不能做得像参考图那么自然','讨论'),('我有点累，想放松一下','讨论'),
        ('他对我说「你可以开始制作了」','讨论'),('假如我请你帮我写报告呢','讨论'),
        ('我认同这一点，你可以开始设计制作了','执行'),('就按这个方案做吧','执行'),
        ('不必暂停，按方案做吧','执行'),('继续任务','执行'),
        ('请指出我的错误','判断'),('我不同意，你确定吗','判断'),
        ('你为什么这么判断','判断'),('先给我评估一下','判断'),
        ('我说的是改个错字','纠偏'),('这次的方向错了','纠偏'),
        ('你理解反了','纠偏'),('怎么越改越丑了','纠偏'),
        ('先不要制作报告我还没审核呢','暂停'),('我没让你动手','暂停'),
        ('这个先放一放','暂停'),('先聊方法，暂时不拍','暂停')
    ]
    failures=[dict(text=t,expected=e,actual=route(t)) for t,e in cases if route(t)!=e]
    lessons=[r for r in data['records'] if r['kind']=='经验' and r['status']=='使用中']
    missed=[r['id'] for r in lessons if not r['tests']['pass']]
    extra=inspect_methods({r['id']:r for r in data['records']})
    return dict(revision=data['revision'],intentCases=len(cases),failedCases=failures,
                lessonPairs=len(lessons),failedPairs=missed,**extra,
                ok=not failures and not missed and not extra['failedScenarios'])

def main(args=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',type=Path,default=DEFAULT_PATH,help='另用独立协作库，例如隔离验收用的文件')
    cmd=p.add_subparsers(dest='cmd')
    cmd.add_parser('brief',help='只读概览')
    cmd.add_parser('list',help='查看编号及状态')
    cmd.add_parser('selftest',help='检查边界说法和正反例')
    sub=cmd.add_parser('show',help='查看某条记忆或项目的版本记录')
    sub.add_argument('id')
    sub=cmd.add_parser('check',help='核对一句话，不保存输入')
    sub.add_argument('text')
    sub.add_argument('--scope',default='')
    sub.add_argument('--project',default='')
    sub.add_argument('--intent',default='自动',choices=INTENTS)
    sub.add_argument('--external',action='store_true',help='涉及外发、付款等动作')
    sub.add_argument('--decline',action='store_true',help='出现质量退步')
    sub=cmd.add_parser('compare',help='核对不同起点的改前、改后和可接受范围，不保存')
    sub.add_argument('file',help='UTF-8 JSON 路径或 - 读取标准输入')
    sub=cmd.add_parser('asof',help='按截止日核对所用版本和同源材料，不保存')
    sub.add_argument('file',help='UTF-8 JSON 路径或 - 读取标准输入')
    sub=cmd.add_parser('refine',help='预演助手方法的新增和修订，默认不写入')
    source=sub.add_mutually_exclusive_group(required=True)
    source.add_argument('file',nargs='?',help='UTF-8 JSON 修订计划或 - 读取标准输入')
    source.add_argument('--defaults',action='store_true',help='给旧库补装缺少的默认方法')
    sub.add_argument('--revision',type=int,help='提交默认方法时提供预览版本号')
    sub.add_argument('--commit',action='store_true',help='核对并提交全部改动')
    sub=cmd.add_parser('apply',help='提交一项明确的改动，必须提供读到的 revision')
    sub.add_argument('file',help='UTF-8 JSON 路径或 - 读取标准输入')
    sub=cmd.add_parser('export',help='导出完整 JSON，包含历史')
    sub.add_argument('--out',type=Path,help='新文件，拒绝覆盖')
    sub=cmd.add_parser('restore-copy',help='核验并恢复到独立副本')
    sub.add_argument('file',type=Path)
    sub.add_argument('dest',type=Path)
    a=p.parse_args(args)
    book=Book(a.db)
    if not a.cmd or a.cmd=='brief':return book.report()
    if a.cmd=='list':
        data=book.snapshot()
        return dict(revision=data['revision'],records=[dict(id=r['id'],rev=r['rev'],title=r['title'],
                    kind=r['kind'],scope=r['scope'],status=r['blocked'] or '使用中') for r in data['records']],
                    projects=[{k:r[k] for k in ('id','rev','project','state')} for r in data['projects']],
                    withdrawn=data['withdrawn'])
    if a.cmd=='check':return book.trial(vars(a))
    if a.cmd=='selftest':return audit(book)
    if a.cmd=='show':return book.history(a.id)
    if a.cmd=='refine' and a.defaults:
        return install_missing(book,commit=a.commit,revision=a.revision)
    if a.cmd=='refine' and a.revision is not None:
        raise ValueError('修订计划请使用文件中的 revision。')
    if a.cmd in ('apply','compare','asof','refine'):
        raw=sys.stdin.buffer.read().decode('utf-8-sig') if a.file=='-' else Path(a.file).read_text(encoding='utf-8-sig')
        if a.cmd=='compare':return compare(json.loads(raw))
        if a.cmd=='asof':return screen(json.loads(raw))
        if a.cmd=='refine':return refine(book,json.loads(raw),a.commit)
        return book.event(json.loads(raw))
    if a.cmd=='export':
        data=book.export()
        if not a.out:return data
        with a.out.open('x',encoding='utf-8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
        return dict(revision=data['revision'],file=a.out.name)
    if a.cmd=='restore-copy':return restore_copy(a.file,a.dest)

def cli():
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        result=main()
        print(json.dumps(result,ensure_ascii=False,indent=2))
        return 1 if result.get('ok') is False else 0
    except (KeyError,TypeError,ValueError,OSError,sqlite3.Error,Stale,RecursionError) as exc:
        print(json.dumps({'error':str(exc)},ensure_ascii=False))
        return 2

if __name__=='__main__':
    raise SystemExit(cli())
