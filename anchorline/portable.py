"""离线迁移。只允许恢复到新的文件，不替换正在使用的协作记录。"""
import datetime as dt
import json
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

from .book import Book, OUTCOMES, encode, latest
from .rules import FIELDS, STATES, check, plain, clean_memory, activatable

def unpack(data):
    check(isinstance(data,dict) and data.get('format')=='zhixu.collab.1','备份格式不匹配。')
    rows,logs=data.get('memories'),data.get('projects')
    check(isinstance(rows,list) and rows and isinstance(logs,list),'缺少完整记录。')
    n=data.get('revision')
    check(type(n) is int and 0<=n<=len(rows)+len(logs),'备份版本号不符。')
    initial=[]
    events={}
    seen={}
    for group,items in [('memory',rows),('project',logs)]:
        last=0
        for r in items:
            check(isinstance(r,dict),'记录格式错误。')
            key=plain(r.get('id'),55,True)
            check(re.fullmatch('[a-zA-Z0-9_-]+',key),'记录编号错误。')
            rev,seq=r.get('rev'),r.get('seq')
            check(type(rev) is int and type(seq) is int and last<=seq<=n,'版本顺序有误。')
            last=seq
            prev=seen.get(key)
            check(rev==(prev['rev']+1 if prev else 1) and (not prev or ('kind' in prev)==(group=='memory')),'版本号有缺失。')
            for k in ['action','reason','at']:plain(r.get(k),560,True)
            day=dt.date.fromisoformat(r['at'][:10]).isoformat()
            if group=='memory':
                x=clean_memory({k:r.get(k) for k in (*FIELDS,'tags','avoid','basis')})
                check(all(r[k]==v for k,v in x.items()),'记录内容不完整。')
                check(r['status'] in STATES and (not prev or r['kind']==prev['kind']),'记录类别或状态损坏。')
                check(not set(r).difference(x,('seq','id','at','action','rev','status','reason')),'含有无法识别的字段。')
                if r['status']=='使用中':activatable(r,{k:v for k,v in seen.items() if 'kind' in v},day)
            else:
                plain(r.get('project'),60,True)
                check(r.get('state') in ('可继续','暂停','已撤回'),'项目状态有误。')
                check(type(r.get('parent')) is int and 0<=r['parent']<rev,'缺少项目版本。')
                if r['state']!='已撤回':
                    for k in ('goal','criterion','result','evidence','good','change','judgment','against','reconsider'):
                        plain(r.get(k),500,k in ('goal','criterion','result'))
                    check(r.get('outcome') in OUTCOMES,'缺少进展。')
                    for k in ('cost','spent','ceiling','repeats','minutes','redo','repeatsTotal','minutesTotal','redoTotal'):
                        v=r[k]
                        check((v is None and k not in ('cost','spent')) or type(v) is int and v>=0,'数值记录有误。')
                    check(isinstance(r.get('reasons'),list) and all(plain(s,500) for s in r['reasons']),'缺少判断依据。')
            seen[key]=r
            if seq==0:
                check(group=='memory' and not prev,'起始版本错误。')
                initial.append(r)
            else:
                check(seq not in events,'发现重复版本。')
                events[seq]=(seq,group,encode(r))
    check(initial and len(events)==n,'备份不完整。')
    return [(0,'seed',encode(initial))]+[events[i] for i in range(1,n+1)]

def restore_copy(source,dest):
    dest=Path(dest)
    check(dest.suffix.lower()=='.sqlite3','恢复副本的文件名须以 .sqlite3 结尾。')
    check(not dest.exists(),'目标文件已存在。为保护原记录，请指定新文件名。')
    data=json.loads(Path(source).read_text(encoding='utf-8-sig'))
    events=unpack(data)
    # 先在内存中逐项校验，所有校验成功才创建磁盘副本。
    with closing(sqlite3.connect(':memory:')) as scratch, scratch:
        scratch.execute('CREATE TABLE events(seq INTEGER PRIMARY KEY, family TEXT NOT NULL, payload TEXT NOT NULL)')
        scratch.executemany('INSERT INTO events VALUES (?,?,?)',events)
        scratch.commit()
        os.close(os.open(dest,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
        with closing(sqlite3.connect(dest)) as out:scratch.backup(out)
    copy=Book(dest)
    result=copy.export()
    check(all(result[k]==data[k] for k in ('revision','memories','projects')),'恢复后核对不一致，请保留原文件。')
    return copy.report()
