"""只做证据时间筛选。所有日期先换到同一时区，按截止日结束时计算。"""
from datetime import date
from .rules import check, plain


def _day(value):
    if value is None:return None
    try:
        result=date.fromisoformat(value)
    except (ValueError,TypeError) as exc:
        raise ValueError('日期用 YYYY-MM-DD，不确定请填 null。') from exc
    check(result.isoformat()==value,'日期用 YYYY-MM-DD。')
    return result


def screen(raw):
    """published 是首次公开日，version 是实际采用的段落、图表或数据的公开日。"""
    check(isinstance(raw,dict) and set(raw)=={'cutoff','evidence'},'请给出截止日和待核证据。')
    cutoff=_day(raw['cutoff'])
    check(cutoff is not None,'缺少截止日。')
    rows=raw['evidence']
    check(isinstance(rows,list) and 1<=len(rows)<=300,'一次核对 1 至 300 项。')
    then,later,uncertain=[],[],[]
    seen=set()
    groups={}
    unknown=[]
    for item in rows:
        check(isinstance(item,dict) and {'id','published','version'}<=set(item)<={
              'id','published','version','family','why','url'},'证据需有编号、首次公开日和所用版本公开日。')
        key=plain(item['id'],90,True)
        check(key not in seen,'证据编号重复。')
        seen.add(key)
        first=_day(item['published'])
        version=_day(item['version'])
        family=plain(item.get('family',''),90)
        why=plain(item.get('why',''),360)
        plain(item.get('url',''),640)
        check(not first or not version or version>=first,'版本早于首次公开，请核对日期口径。')
        if (first and first>cutoff) or (version and version>cutoff):
            later.append(dict(id=key,reason='首次披露晚于截止日' if first and first>cutoff else '所用版本晚于截止日'))
        elif first is None or version is None or not why:
            uncertain.append(dict(id=key,reason='首发日、所用版本日期或查证依据不全'))
        else:
            then.append(key)
            if family:groups.setdefault(family,[]).append(key)
            else:unknown.append(key)
    return dict(cutoff=raw['cutoff'],eligible=then,hindsight=later,unverified=uncertain,
                sharedSources=[g for g in groups.values() if len(g)>1],unknownSources=unknown,
                limitation='只核对填入的日期和同源标记。能看到不代表当时看过，分组不同也不能证明独立。未核实的材料不参与当时的判断。')
