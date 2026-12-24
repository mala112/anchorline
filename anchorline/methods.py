"""本机助手方法的试改和核验。只改具名的助手经验，不提供网页写入口。"""
import re

from .book import Stale, default_methods, encode, latest, memory_event, method_item
from .rules import check, evaluate, match, norm, pair_check, plain, preview, stamp


# 与方法库里的例句分开。用最终显示给人的前三条做断言，避免匹配正确却被挤掉。
EXAMPLES = {
    'method_asof': (
        ('回到试点前一天，你的看法会有什么不同？', True),
        ('当时的测试能支持这个预测吗？', True),
        ('只用当初公开的数据推演下一步。', True),
        ('别用后来才修订的数据，你会怎么判断？', True),
        ('如果明年3月1号启动，你会怎么建议？', False),
        ('当时的会议有录像吗？', False),
        ('他问“回到当时会怎么判断”，帮我翻译。', False),
        ('请提取这份报告的预测值。', False),
        ('先暂停，当时的判断以后再谈。', False),
    ),
    'method_pace': (
        ('自动化技术正在持续加速吗？', True),
        ('自动化技术没有加速，我想听听理由。', True),
        ('新模型的进步越来越慢了吗？', True),
        ('这个产业未来几年会维持现状吗？', True),
        ('检测算法的能力已经见顶了吗？', True),
        ('现在的系统设置维持现状。', False),
        ('给渲染参数加个迭代次数上限。', False),
        ('模型自我迭代是什么意思？', False),
        ('先别分析技术发展速度，我就想聊聊天。', False),
        ('先暂停，晚点再说研发是否加速。', False),
    ),
    'method_overlap': (
        ('不少专家都同意这项判断，可信度会增加吗？', True),
        ('不少专家都反对这项判断，可信度会降低吗？', True),
        ('我的设想与另一组的结果不谋而合，这说明什么？', True),
        ('多家报道会让结论更可信吗？', True),
        ('同频信号干扰怎么判断？', False),
        ('我们最近聊天很同频。', False),
        ('请翻译：两位研究者的观点一致。', False),
        ('先暂停，以后再分析为什么专家都反对。', False),
    ),
}
COMBINED='假如在试验当时就预测技术会持续加速，你会怎么反驳？'
ONLY_EDIT='只改标点：我不同意当时对产业发展速度的判断。'
GUARDS=(
    (ONLY_EDIT,'执行',False),
    (COMBINED,'判断',False),
    ('假如请你现在就开始制作呢？','讨论',False),
    ('你理解反了，刚才说的是一个例子。','纠偏',True),
    ('这个先放一放，下次再继续。','暂停',True),
)


def visible(records, text):
    return [r['id'] for r in preview(records, {'text':text})['refs']]


def inspect_methods(records):
    """缺少未安装的可选方法、明确停用和方法失效分别显示。停用后不能从旁路重现。"""
    blocked=evaluate(records)
    outcomes={}
    failed=[]
    count=skipped=0
    for key,examples in EXAMPLES.items():
        state=blocked.get(key,'未安装') or '使用中'
        outcomes[key]=state
        if state=='未安装':
            skipped+=len(examples)
            continue
        for text,expected in examples:
            count+=1
            found=key in visible(records,text)
            if found!=(expected and state=='使用中'):
                failed.append({'id':key,'case':text,'shown':found})
    for text,mode,hold in GUARDS:
        count+=1
        result=preview(records,{'text':text})
        if result['intent']!=mode or result['hold']!=hold or (
                text == ONLY_EDIT and (result['refs'] or result['cautions'])):
            failed.append({'case':text,'intent':result['intent']})
        if text == COMBINED:
            expected={k for k in ('method_asof','method_pace') if blocked.get(k)==''}
            if blocked.get('truth')=='' and match(records['truth'],text):
                expected.add('truth')
            if not expected.issubset({r['id'] for r in result['refs']}):
                failed.append({'case':text,'missing':'反事实、快慢与独立判断应该一起可见'})
    return dict(methods=outcomes,scenarioCases=count,skippedScenarios=skipped,failedScenarios=failed)


def _stage(seq, rows, plan):
    """先在内存中组装所有候选及核验版本，核对其他经验和最终预览。"""
    check(isinstance(plan,dict) and set(plan)=={'revision','changes'},'需要完整的修订计划和版本号。')
    check(type(plan['revision']) is int and plan['revision']>=0,'请核对版本号。')
    if plan['revision']!=seq:raise Stale('协作库已有变化，重新核对后再试。')
    changes=plan['changes']
    check(isinstance(changes,list) and 0<len(changes)<=6,'一次核验一至六条助手方法。')
    before=latest(rows)
    current=dict(before)
    pending=[]
    probes={}
    for change in changes:
        check(isinstance(change,dict) and set(change)=={'id','from','reason','item','hit','miss'},
              '每条改动要写当前版、原因、经验和额外正反例。')
        key=plain(change['id'],55,True)
        check(re.fullmatch(r'method_[a-z][a-z0-9_]{1,44}',key) and key not in probes,
              '只能维护不重复的 method_ 助手经验。')
        old=before.get(key)
        check(type(change['from']) is int and change['from']==(old['rev'] if old else 0),
              '目标版本已变化，不能覆盖。')
        if old:
            check(old['kind']=='经验' and old['origin']=='助手推断' and old['scope']=='通用'
                  and not evaluate(before)[key] and not old['basis'] and not old['expires'],
                  '不能改动个人记录、停用、待复核或受其他条件限制的经验。')
        item=change['item']
        item=method_item(item)
        reason=plain(change['reason'],500,True)
        candidate=memory_event(dict(action='revise' if old else 'new',id=key,item=item,reason=reason),
                               current,method_id=key)
        probes[key]=(plain(change['hit'],240,True),plain(change['miss'],240,True))
        samples=[candidate['positive'],candidate['negative'],*probes[key]]
        check(len(set(map(norm,samples)))==4,'额外正反例不能照抄原有的两句。')
        check(any(norm(tag) in norm(probes[key][1]) for tag in candidate['tags']),
              '第二个反例也要包含容易误触的词。')
        for verifying in (False,True):
            item=memory_event(dict(action='verify',id=key,reviewed=True,reason=reason),current) if verifying else candidate
            item.update(seq=seq+len(pending)+1,at=stamp())
            current[key]=item
            pending.append(item)
    prior=evaluate(before)
    after=evaluate(current)
    check(all(prior[key]==after[key] for key in before if key not in probes),
          '其他记录的可用性会改变，保留原版，先核对关联依据。')
    for key,(hit,miss) in probes.items():
        check(key in visible(current,hit) and key not in visible(current,miss)
              and key in visible(current,current[key]['positive'])
              and key not in visible(current,current[key]['negative']),
              '额外场景未通过，保留原版。')
    for key,r in before.items():
        if key in probes or prior[key] or r['kind']!='经验':continue
        for text in (r['positive'],r['negative']):
            if key in visible(before,text):
                check(key in visible(current,text),'新方法挤掉了原有的有效提醒。')
    tested=inspect_methods(current)
    check(not tested['failedScenarios'],'独立场景未通过，保留原版。')
    check(all(pair_check(r)['pass'] for r in current.values()
              if r['kind']=='经验' and r['status']=='使用中'),'已有经验对照未通过，保留原版。')
    return pending,dict(before=seq,after=seq+len(pending),changed=list(probes),
                        extraCases=2*len(probes),**tested)


def refine(book,plan,commit=False):
    """不写入试句。只有显式提交才在同一事务中追加候选和启用版本。"""
    check(type(commit) is bool,'必须明确是否提交。')
    if commit and not book.path.exists():
        seq,rows,_=book.read()
        _stage(seq,rows,plan)
    with book.connection(write=commit) as db:
        seq,rows,_=book._read(db)
        pending,report=_stage(seq,rows,plan)
        if commit:
            db.executemany('INSERT INTO events VALUES (?,?,?)',
                           [(r['seq'],'memory',encode(r)) for r in pending])
            checked,live,_=book._read(db)
            check(checked==report['after'] and live[-len(pending):]==pending,'复读结果不一致，已取消本次写入。')
    return dict(report,committed=commit,revision=report['after'] if commit else seq,ok=True)


def install_missing(book, *, commit=False, revision=None):
    """只为旧库补全缺少的编号。质疑、停用、归档、手动修订都保留。"""
    seq,rows,_=book.read()
    if commit or revision is not None:
        check(type(revision) is int and revision>=0,'提交默认方法需要 --revision 和预览时的版本号。')
        if revision!=seq:raise Stale('协作库已有变化，先重新预览。')
    records=latest(rows)
    changes=[dict(m, **{'from':0}) for m in default_methods() if m['id'] not in records]
    if not changes:
        result=inspect_methods(records)
        return dict(revision=seq,changed=[],committed=False,ok=not result['failedScenarios'],**result)
    return refine(book,dict(revision=seq,changes=changes),commit)
