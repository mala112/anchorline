"""追加式协作记录。正式工作台数据库和协作经验从不共用写事务。"""
import contextlib
import json
import re
import sqlite3
import uuid
from decimal import Decimal
from pathlib import Path

from .rules import (KINDS, ORIGINS, STATES, INTENTS, activatable, check, clean_memory,
                    evaluate, pair_check, plain, preview, stamp, today)

HERE=Path(__file__).resolve().parent
BASE=HERE/'seed-v1.json'
METHODS=HERE/'methods-v1.json'
DEFAULT_PATH=Path.cwd()/'anchorline.sqlite3'
OUTCOMES=('观察中','已验证','没有改善','效果变差','方向偏离','主动暂停')
ACTIONS={'revise':'修订','verify':'核实启用','challenge':'质疑','disable':'停用','restore':'回退','archive':'归档'}
class Stale(Exception):
    pass

def encode(item):
    return json.dumps(item,ensure_ascii=False,allow_nan=False,separators=(',',':'))

def default_methods():
    return json.loads(METHODS.read_text(encoding='utf-8-sig'))

def method_item(item):
    check(isinstance(item,dict) and set(item)=={
        'title','body','source','tags','avoid','when','except','positive','negative'},
        '方法仅包含来源、做法、适用范围和例句，不能指定身份或状态。')
    return dict(item,kind='经验',scope='通用',origin='助手推断')

def seeds():
    data=[]
    for row in json.loads(BASE.read_text(encoding='utf-8-sig')):
        key=row.pop('id')
        default_status='已归档' if row.get('kind')=='历史' else '候选' if row.get('kind')=='假设' else '使用中'
        status=row.pop('status',default_status)
        item=clean_memory(row)
        data.append(dict(item,id=key,rev=1,seq=0,at='2026-12-23',status=status,
                         action='初始整理',reason=item['source']))
    # 已有事件的库从自己的快照读取，版本升级不注入新的默认记录。
    for row in default_methods():
        item=clean_memory(method_item(row['item']))
        data.append(dict(item,id=row['id'],rev=1,seq=0,at='2026-12-24',status='使用中',
                         action='初始整理',reason=row['reason']))
    return data

def cents(value):
    x=str(value)
    check(re.fullmatch(r'\d{1,8}(\.\d{1,2})?',x),'金额须为非负数，最多两位小数。')
    return int(Decimal(x)*100)

def count(value):
    check(type(value) is int and 0<=value<=100000,'次数和分钟数需要填写非负整数。')
    return value

def project_entry(raw,prev):
    check(isinstance(raw,dict),'检查记录格式。')
    p=prev or {}
    entry={k:plain(raw.get(k,''),n,k in ('project','goal','outcome','criterion','result'))
           for k,n in [('project',60),('goal',260),('criterion',300),('result',500),('outcome',16),
                       ('evidence',400),('good',240),('change',360),('judgment',400),
                       ('against',400),('reconsider',400)]}
    check(entry['outcome'] in OUTCOMES,'请选择本次结果。')
    check(not p or p['project']==entry['project'],'已有项目名称不可直接改写。')
    check(not entry['judgment'] or (entry['against'] and entry['reconsider']),
          '保存独立判断时，请写下最强反面证据或证据缺口，以及改变判断的条件。')
    cost=cents(raw.get('cost','0'))
    budget=raw.get('budget',None)
    if budget is None:
        ceiling=p.get('ceiling')
    elif budget=='':
        ceiling=None
    else:
        ceiling=cents(budget)
    was=p.get('ceiling')
    if p and was is not None and (ceiling is None or ceiling>was):
        check(bool(entry['change']),'提高或移除预算上限要记录原因。')
    spent=p.get('spent',0)+cost
    entry.update(cost=cost,spent=spent,ceiling=ceiling)
    for k in ['repeats','minutes','redo']:
        value=raw.get(k)
        entry[k]=None if value is None else count(value)
        old=p.get(k+'Total')
        entry[k+'Total']=old if value is None else (old or 0)+entry[k]
    if entry['outcome']=='已验证':
        check(entry['evidence'] and entry['good'],'通过验证时，请留下核对依据和可用版本的位置或描述。')
    else:
        entry['good']=p.get('good','')
    reasons=[]
    if entry['outcome'] in ('效果变差','方向偏离','主动暂停'):
        reasons.append(entry['outcome']+'，保留上次可用结果，先核对方向。')
    if entry['outcome']=='没有改善' and not (entry['change'] and entry['evidence']):
        reasons.append('原路线没有改善，先说明要改变什么、怎样核实。')
    if ceiling is not None and spent>=ceiling:
        reasons.append('已达到记录的费用上限，暂停新增支出。')
    if p.get('state')=='暂停' and not (entry['change'] and entry['evidence']):
        reasons.append('上次已暂停。重新开始前补充调整理由和验证依据。')
    if p and (entry['goal']!=p['goal'] or entry['criterion']!=p['criterion']):
        check(entry['change'],'目标或验收条件改变了，请写明原因。')
    entry.update(state='暂停' if reasons else '可继续',reasons=reasons)
    return entry

def latest(rows):
    return {r['id']:r for r in rows}

def memory_event(data,rc,*,method_id=None):
    action=data.get('action')
    reason=plain(data.get('reason',''),500,True)
    if action=='new':
        item=clean_memory(data.get('item'))
        # 普通事件不能提供固定编号。具名方法仅由本机修订流程传入。
        key=method_id or 'm'+uuid.uuid4().hex[:12]
        check(key not in rc,'该记录已经存在。')
        item.update(id=key,rev=1,status='已归档' if item['kind']=='历史' else '候选',action='新增')
    else:
        key=plain(data.get('id',''),55,True)
        check(action in ACTIONS and key in rc,'记录或操作不存在。')
        prev=rc[key]
        item=dict(prev)
        if action=='revise':
            check(not key.startswith('method_') or method_id==key,
                  '修订具名助手方法请使用 refine，先核对额外场景。')
            normalized=clean_memory(data.get('item'))
            check(normalized['kind']==prev['kind'],'不能通过修改类型把观点或假设升级成事实。')
            check(any(prev[k]!=v for k,v in normalized.items()),'还没有任何修改。')
            item.update(normalized)
            item['status']='已归档' if item['kind']=='历史' else '候选'
        if action=='verify':
            check(item['status'] in ('候选','待复核','已停用'),'只对候选、待复核或停用记录进行核实。')
            check(data.get('reviewed') is True,'请先核对来源、适用范围和反例。')
            item['status']='使用中'
        if action=='challenge':
            check(item['status']!='已归档','已归档记录不会被采用。')
            item['status']='待复核'
        if action=='disable':item['status']='已停用'
        if action=='archive':item['status']='已归档'
        if action=='restore':
            old=data.get('to')
            check(type(old) is int and 0<old<prev['rev'],'请选择较早的版本。')
            restored=data.get('_snapshot')
            check(restored and restored['id']==key and restored['rev']==old,'找不到该版本。')
            item=dict(restored)
            if item['status']=='使用中':
                check(data.get('reviewed') is True,'回退至生效版本之前，请重新核对适用范围。')
            reason='恢复第 '+str(old)+' 版。'+reason
        item.update(rev=prev['rev']+1,action=ACTIONS[action])
    check(item['id'] not in item['basis'],'不能把自己列作依据。')
    for ref,rev in item['basis'].items():
        check(ref in rc and rev<=rc[ref]['rev'],'找不到关联依据的版本。')
    if item['status']=='使用中':activatable(item,rc)
    return dict(item,reason=reason)

class Book:
    """种子只作原始快照。首次写入后由数据库保管全历史，后续发布不覆盖。"""
    def __init__(self,path=DEFAULT_PATH):
        self.path=Path(path)
    @contextlib.contextmanager
    def connection(self,write=False):
        if not write and not self.path.exists():
            yield None
            return
        if write:self.path.parent.mkdir(parents=True,exist_ok=True)
        uri=self.path.resolve().as_uri()+('?mode=rwc' if write else '?mode=ro')
        with contextlib.closing(sqlite3.connect(uri,uri=True,timeout=4)) as db, db:
            if write:
                db.execute('BEGIN IMMEDIATE')
                db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, family TEXT NOT NULL, payload TEXT NOT NULL)')
                if not db.execute('SELECT 1 FROM events LIMIT 1').fetchone():
                    db.execute("INSERT INTO events VALUES (0,'seed',?)",(encode(seeds()),))
            else:
                db.execute('BEGIN')
            yield db

    def _read(self,db):
        if db is None:return 0,seeds(),[]
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='events'").fetchone():
            return 0,seeds(),[]
        records,projects=[],[]
        seq=0
        for seq,kind,raw in db.execute('SELECT seq,family,payload FROM events ORDER BY seq'):
            item=json.loads(raw)
            if kind=='seed':records.extend(item)
            elif kind=='memory':records.append(item)
            elif kind=='project':projects.append(item)
        check(records,'协作记录缺少起始版本。请检查备份。')
        return seq,records,projects

    def read(self):
        with self.connection() as db:return self._read(db)

    def event(self,data):
        check(isinstance(data,dict),'操作格式错误。')
        data={k:v for k,v in data.items() if not k.startswith('_')}
        expected=data.get('revision')
        check(type(expected) is int and expected>=0,'缺少版本号，请重新加载。')
        action=plain(data.get('action',''),16,True)
        with self.connection(True) as db:
            seq,rows,logs=self._read(db)
            if seq!=expected:raise Stale('已有更新。请保留本次输入，重新加载后核对。')
            kind='memory'
            if action in ('record','undo'):
                kind='project'
                projects=latest(logs)
                key=plain(data.get('id',''),55)
                check(not key or key in projects,'未找到对应项目。')
                prev=projects.get(key)
                if action=='undo':
                    check(prev and prev.get('state')!='已撤回','没有可撤回的项目记录。')
                    why=plain(data.get('reason',''),500,True)
                    # 撤回同一项目的最近一次有效记录，可连续撤回，原始观察仍留在历史里。
                    base=prev.get('parent')
                    old=next((r for r in reversed(logs) if r['id']==key and r['rev']==base),None)
                    item=dict(old) if old else dict(project=prev['project'],state='已撤回',parent=0)
                    item.update(action='撤回',reason=why)
                else:
                    if prev and prev['state']=='已撤回':raise ValueError('原项目已撤回，请新建。')
                    item=project_entry(data.get('item'),prev)
                    check(not any(x['id']!=key and x['state']!='已撤回' and norm_name(x['project'])==norm_name(item['project'])
                                  for x in projects.values()),'已有同名项目，请在原项目内追加。')
                    item.update(action='记录',reason=item['result'],parent=prev['rev'] if prev else 0)
                item.update(id=key or 'p'+uuid.uuid4().hex[:12],rev=(prev['rev']+1 if prev else 1))
            else:
                if action=='restore':
                    data['_snapshot']=next((r for r in rows if r['id']==data.get('id') and r['rev']==data.get('to')),None)
                item=memory_event(data,latest(rows))
            item.update(seq=seq+1,at=stamp())
            db.execute('INSERT INTO events VALUES (?,?,?)',(seq+1,kind,encode(item)))
        return dict(revision=seq+1,record=item)

    def snapshot(self):
        seq,rows,logs=self.read()
        rc=latest(rows)
        blocked=evaluate(rc)
        return dict(revision=seq,day=today(),kinds=KINDS,origins=ORIGINS,states=STATES,intents=INTENTS,outcomes=OUTCOMES,
                    records=[dict(r,blocked=blocked[key],tests=pair_check(r)) for key,r in rc.items()],
                    projects=[p for p in latest(logs).values() if p['state']!='已撤回'],
                    withdrawn=[dict(id=p['id'],project=p['project'],rev=p['rev']) for p in latest(logs).values() if p['state']=='已撤回'])

    def trial(self,raw):
        check(isinstance(raw,dict),'请输入要检查的内容。')
        seq,rows,logs=self.read()
        key=plain(raw.get('project',''),55)
        p=latest(logs).get(key)
        check(not key or p and p['state']!='已撤回','未找到该项目。')
        return dict(preview(latest(rows),raw,p),revision=seq)

    def history(self,key):
        key=plain(key,55,True)
        seq,rows,logs=self.read()
        items=[r for r in rows+logs if r['id']==key]
        check(bool(items),'没有对应的记录。')
        return dict(revision=seq,versions=items[::-1])

    def report(self):
        data=self.snapshot()
        active=[x for x in data['records'] if not x['blocked']]
        return dict(revision=data['revision'],available=len(active),
                    review=sum(x['blocked'] in ('待复核','依据变化','已过期','对照未通过') for x in data['records']),
                    paused=[p['project'] for p in data['projects'] if p['state']=='暂停'],
                    use='仅作提示，按当下的意思行动。需要时用 companion.py check 核对本次话题。')
    def export(self):
        seq,rows,logs=self.read()
        return dict(format='zhixu.collab.1',revision=seq,exportedAt=stamp(),memories=rows,projects=logs)

def norm_name(text):
    return re.sub(r'\s+','',text).casefold()
