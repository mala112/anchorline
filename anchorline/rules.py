"""可从命令行和工作台复用的纯函数。检索提示永远不构成授权。"""
import datetime as dt
import re
import unicodedata

KINDS = ('原则', '目标', '事实', '观点', '假设', '经验', '历史')
ORIGINS = ('本人表达', '实际记录', '公开资料', '助手推断')
STATES = ('候选', '使用中', '待复核', '已停用', '已归档')
INTENTS = ('自动', '讨论', '判断', '执行', '纠偏', '暂停')
FIELDS = {'title':56, 'scope':32, 'body':900, 'source':360, 'when':300, 'except':300,
          'positive':240, 'negative':240, 'expires':10, 'kind':8, 'origin':10}
TODAY = dt.timezone(dt.timedelta(hours=8))

def today():
    return dt.datetime.now(TODAY).date().isoformat()

def stamp():
    return dt.datetime.now(TODAY).isoformat(timespec='seconds')

def check(condition, message):
    if not condition:
        raise ValueError(message)

def plain(x, n=500, required=False):
    check(isinstance(x,str) and len(x)<=n and not re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]',x), f'内容需为不超过 {n} 字的文字。')
    x=x.strip()
    check(not required or x, '请补全必要信息。')
    return x

def norm(s):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', s)).casefold()

def string_list(x):
    check(isinstance(x,list) and len(x)<=16, '每组最多 16 个关键词。')
    return list(dict.fromkeys(plain(v,40,True) for v in x))

def clean_memory(raw):
    check(isinstance(raw,dict), '记录格式无效。')
    check(not set(raw).difference(FIELDS, ('tags','avoid','basis')), '请检查记录字段。')
    rec={key:plain(raw.get(key,''),n) for key,n in FIELDS.items()}
    check(rec['kind'] in KINDS and rec['origin'] in ORIGINS, '选择记录类型与来源。')
    for k,name in [('title','名称'),('scope','范围'),('body','内容'),('source','依据')]:
        check(rec[k], '请填写'+name+'。')
    rec['tags']=string_list(raw.get('tags',[]))
    rec['avoid']=string_list(raw.get('avoid',[]))
    check(not set(map(norm,rec['tags'])).intersection(map(norm,rec['avoid'])), '触发词和排除词不能相同。')
    check(all(len(norm(k))>=2 for k in rec['tags']), '触发词至少写两个字，减少无关提醒。')
    if rec['expires']:
        try: date=dt.date.fromisoformat(rec['expires'])
        except ValueError as err: raise ValueError('日期格式应为年-月-日。') from err
        check(date.isoformat()==rec['expires'], '日期格式应为年-月-日。')
    basis=raw.get('basis',{})
    check(isinstance(basis,dict) and len(basis)<=12 and all(
        re.fullmatch('[a-zA-Z0-9_-]{1,55}',k) and type(v) is int and v>0 for k,v in basis.items()),
        '请检查引用的记录和版本。')
    rec['basis']=basis.copy()
    return rec

def match(r,text):
    """明确的排除条件优先。完整查询可留在内存中，无需持久化。"""
    if r.get('id')=='baseline':
        if not adjustment_context(text):return []
        query=_unquoted(text)
    elif r.get('id','').startswith('method_'):
        if edit_only(text) or no_analysis(text):return []
        query=_unquoted(text)
        context=METHOD_CONTEXTS.get(r['id'])
        if context and not context(query):return []
    else:
        query=norm(text)
    if any(norm(s) in query for s in r['avoid']):
        return []
    return [s for s in r['tags'] if norm(s) in query]

def pair_check(r):
    if r['kind']!='经验':
        return None
    p,n=r['positive'],r['negative']
    pos=bool(p and match(r,p))
    neg=bool(n and not match(r,n))
    near=any(norm(t) in norm(n) for t in r['tags'])
    return {'pass':pos and neg and near,'positive':pos,'negative':neg,'near':near}

def evaluate(records, on=None):
    """依赖变化使所有下游记录退出检索，不改写旧数据。"""
    day=on or today()
    done={}
    def visit(k,seen):
        if k in done:return done[k]
        r=records.get(k)
        if not r:return '依据缺失'
        if k in seen:return '循环引用'
        if len(seen)>60:return '引用过深'
        block=''
        if r['status']!='使用中':block=r['status']
        elif r['kind'] in ('假设','历史'):block='仅供查阅'
        elif r['expires'] and r['expires']<day:block='已过期'
        elif r['kind']=='经验' and not pair_check(r)['pass']:block='对照未通过'
        else:
            for ref,version in r['basis'].items():
                parent=records.get(ref)
                if not parent or parent['rev']!=version or visit(ref,seen|{k}):
                    block='依据变化'
                    break
        done[k]=block
        return block
    for k in records:visit(k,set())
    return done

def conflict(r, other):
    if r['id']==other['id'] or norm(r['scope'])!=norm(other['scope']):return False
    return (r['kind']==other['kind']=='目标' or norm(r['title'])==norm(other['title']))

def activatable(r,records,day=None):
    check(r['kind'] not in ('历史','假设'), '历史和假设只能查阅。核实后另建事实，保留原来的假设。')
    check(r['origin']=='本人表达' or r['kind'] not in ('原则','目标'), '个人原则和目标需要本人明确表达。')
    check(r['kind']!='事实' or r['origin']!='助手推断','助手推断不能直接列为事实。')
    check(bool(r['tags']), '至少需要一个能区分场景的触发词。')
    check(not r['expires'] or r['expires']>=(day or today()), '这条记录已过期，核对适用期后再试。')
    if r['kind']=='经验':
        check(r['when'] and r['except'], '经验要同时写清适用和例外条件。')
        check(pair_check(r)['pass'], '请先通过对照。正例应命中，反例应含触发词且被排除。')
    check(r['id'] not in r['basis'],'不能引用自己。')
    blocked=evaluate(records,day)
    for key,rev in r['basis'].items():
        check(key in records and records[key]['rev']==rev and not blocked[key], '关联的依据有变化或未启用，请先核实。')
        check(records[key]['kind']!='观点' or r['kind']=='观点','观点只能作为其他观点的关联依据。')
    for other in records.values():
        if not blocked[other['id']] and conflict(r,other):
            raise ValueError('同范围已有「'+other['title']+'」。请先核对原记录，不自动覆盖。')

def relevance(records,text,scope='',limit=3,*,skip=()):
    blocked=evaluate(records)
    matches=[]
    for key,r in records.items():
        if key in skip or blocked[key] or (scope and r['scope']!='通用' and norm(scope)!=norm(r['scope'])):continue
        words=match(r,text)
        if not words:continue
        # 只有已启用、满足上下文且命中关键词的方法才参与排序。保留用户指定范围的优先级。
        score=(int(bool(scope) and norm(scope)==norm(r['scope'])),int(key in METHOD_CONTEXTS),
               int(key=='method_asof'),int(key=='truth' and '反驳' in words),len(words),max(map(len,words)),r['seq'])
        brief={k:r[k] for k in ('id','title','body','kind','origin','scope','when','except','rev','source')}
        matches.append((score,dict(brief,hits=words)))
    return [v for _,v in sorted(matches,key=lambda p:p[0],reverse=True)[:limit]]

def _unquoted(text):
    return norm(re.sub('「[^」]*」|“[^”]*”|『[^』]*』|"[^"]*"|‘[^’]*’',' ',text))

def edit_only(text):
    """只做文字处理时，不用待处理的原文推断意图。单独的纠偏、复合请求仍照常处理。"""
    s=_unquoted(text)
    if re.search(r'(再|还要|也要|同时|顺便|然后|并且|以及|还请|并)(请你|帮我)?(判断|分析|评估|复盘|反驳|核实|核查|查证|推演)',s):
        return False
    return bool(re.match(r'^(?:请|麻烦|这次|这一段|这句话|帮我|你|先)*'
                         r'(?:(?:只|仅)(?:需|需要|要|做|帮我)?|请|帮我)'
                         r'(?:改[个下]?错[别]?字|改标点|改格式|排版|翻译|转写|校对|润色|原样转述)',s))


def no_analysis(text):
    return bool(re.search(r'(?:先别|先不|别再|暂时不|不要|不用|无需)(?:给我|替我|帮我|再|做)?(?:分析|推演|辩论|反驳)|(?:我|今天|现在)(?:就|只|只是|就只)想(?:聊聊天|随便聊|吐槽|说说感受)',_unquoted(text)))


def asof_context(s):
    # 复原一个先前可作的判断需要两个信号。单独出现日期、新闻标题或“当时”不够。
    if re.search(r'(?:明年|下个月|下周|将来).{0,10}(?:[日号]|之前)',s) and not re.search('回到|当时|事后',s):
        return False
    past=re.search(r'当时|那时|那天|那会儿|彼时|事前|当初|之前|以前|原先|上周|上个月|去年|当年|回到|拨回|回溯|倒回|截至|事后|后来|今天.{0,8}(?:拿掉|剔除)|[0-9]{1,2}月[0-9]{1,2}[日号]|[0-9]{4}-[0-9]{2}-[0-9]{2}',s)
    judge=re.search(r'怎么反驳|如何反驳|会.{0,8}反驳|会.{0,8}(?:回答|回复|建议|怎么说|怎么看|说什么|怎么想|同意|支持)|看法|判断|预测|预见|推演|预判|怎么看|下结论|依据.{0,10}(?:成立|充分)|看得出|能否看出|能看出|该怎么选|能知道|后见之明|事后诸葛|看好|看空',s)
    frame=re.search(r'站在|回到|拨回|倒回|回溯|当时|那时|那天|那会儿|彼时|当初|事前|事后|截至|假如|如果|假设|要是|当年|那时候|仅凭|只用|只看|原先|在.{0,12}之前|以前的预测|(?:别用|去掉|剔除|排除).{0,8}后来|今天.{0,8}(?:拿掉|剔除)',s)
    return bool(past and judge and frame)


def pace_context(s):
    research=re.search(r'研发|科研|研究进展|技术|突破|新药|产业|自动化|机器人|芯片|模型|算法|自我迭代|自我递归|人工智能|(?<![a-z])ai(?![a-z])|gpt',s)
    rate=re.search(r'越来越快|(?:持续|继续|没有|并未|没|不再|在|是否|能否)加速|指数(?:级)?(?:加速|增长)|进步.{0,5}(快|慢)'
                   r'|自我(?:强化|迭代|递归|增强)|递归改进|迭代速度|发展速度|发展.{0,3}(快|慢)|重大突破|很大的突破'
                   r'|加速发展|加速了|增速|进展放缓|陷入停滞|越来越慢|碰到瓶颈|已到极限|见顶|维持现状',s)
    if re.search(r'(?:只|仅)(?:想|用|要|需|是)?(?:查日期|列标题|讲概念|解释名词|改标点|看参数|翻译|讨论概念)|什么意思|怎么翻译|怎么拼|怎么读|定义是什么|写小说|写进小说|虚构设定|举个例句|参数怎么调|怎么调参',s):
        return False
    return bool(research and rate)


def overlap_context(s):
    """同意、反对和重复报道都可能来自同一条信息。避开随口说的同频和技术术语。"""
    if re.search(r'同频干扰|同频信号|同频共振|射频|同频组网|播放频率|同一首歌|口味|穿搭|聊天很同频',s):
        return False
    comparison=re.search(r'同频|不谋而合|重合|想到一[块起]|想的[都完]*一样|观点一致|意见一致|独立得出|都这么说|也这么说|都同意|都反对|也反对|意见相反|也这么想|多家报道|好几家.{0,4}报道|都在转',s)
    meaning=re.search(r'判断|预测|推测|观点|看法|激进|空想|猜想|设想|认知|可信|证据|对不对|错了|我对了|证明|支持|反驳|技术|产业|专家|学者|研究者|消息源|同一消息|独立.{0,4}(?:来源|佐证|验证)',s)
    return bool(comparison and meaning)


METHOD_CONTEXTS={'method_asof':asof_context,'method_pace':pace_context,'method_overlap':overlap_context}


def adjustment_context(text):
    """参数取舍的上下文，不从词句推断已经测量过或需要暂停。"""
    s = _unquoted(text)
    if re.search(r'只(?:要|是|需)?(?:翻译|排版|改错字|换算|改格式)|单位换算|等比缩放图片', s):
        return False
    target = re.search(r'耗时|时长|等待|排队|节奏|延迟|间隔|重试|积累|产量|阈值|速率|吞吐|倍率|效率|冷却|超时|负载|速度|压缩率', s)
    change = re.search(r'优化|缩短|延长|调整|调节|调快|调慢|改成|提高|降低|加速|减半|翻倍|压缩|一刀切|统一|分段|[0-9.]+倍|调参|调优|太快|太慢', s)
    return bool(target and change)


def route(text):
    # 只提供建议，不能从引号里的例句、他人转述或条件句中推定授权。
    s=_unquoted(text)
    s=re.sub('(不用|无需|不必|不要|别)(再)?(暂停|停下来|停下)','',s)
    if re.search('没(有)?(说要|让你|同意|授权|叫你|要你)(现在|去|就|直接)?(开工|动手|改|发|做|制作|删|开始|执行|提交)|暂缓|停一(下|停)|先撤回|取消(这|刚|本|执行|操作)',s):return '暂停'
    if re.search('先停|到此为止|不用再做|停下来|暂停|不要继续|别再做|先放一放|先放着|先到这|先不发|先等等|先不动|先别继续|(不要|别|暂时不|暂不|先不|不用)(再|去|急着|开始)?(制[作做]|做|改|写|执行|动手|拍|发[送布]?|提交|转账|上传|生成|动|删)|^停[。.!！]*$',s):return '暂停'
    if edit_only(text) and not re.search(r'行吗|好吗|能否|可以吗|要不要|是否',s):return '执行'
    if re.search('偏了|不对劲|理解错|舍本逐末|方向(不对|有误|错|偏)|搞错|越来越(差|丑)|越改越|又错了|我纠正|改错字|搞反了|重来之前|说错了|你误会|我说的(是|不是)|理解反了|答非所问|跑题',s):return '纠偏'
    if no_analysis(text) and not re.search(r'开始|按.{1,18}(?:做|执行|落实)|帮我|请(?:制作|执行|实现)|直接(?:做|写|改)',s):return '讨论'
    if asof_context(s) and re.search(r'你会怎么反驳|你会如何反驳|你会怎么判断|你如何判断',s):return '判断'
    if re.search('先聊|先讨论|只聊|只讨论|聊聊|听听.*(意见|看法)|设想一下|打个比方|假如|假设|能不能先|是否可以|能不能做|能做到吗|举个例子|如果.*(让你|请你|帮我|开始)|别人(说|让我)|他(问|说|让我)|要不要.*(做|改|开始)|可以.*(做|开始|动手).*吗',s):return '讨论'
    if re.search('请指出|先分析|怎么看|分析一下|判断一下|评估一下|是否值得|你认为|你觉得|反驳|你同意|为什么|证据|对吗|值得吗|你确定|不同意|你错了|不认同|再给你.*机会',s):return '判断'
    if re.search('开始(设计|制作|实现|做|修改|写|执行|动手)|动手吧|帮我(做|写|画|查|改|整理|生成)|请(制作|实现|执行)|照这个做|按.{1,18}(制作|执行|来做|做吧|开工|落实|开始|实施|改吧)|继续任务|可以开工|动手做|直接(做|改|写|生成|制作)|制定.*(计划|安排)|确认开始|现在(去|就)?(做|开工|动手)|就这么做',s):return '执行'
    if re.search('判断|评估|怎么看待|可行吗|靠谱吗|说说.*不足|你的观点|你的看法|你的意见',s):return '判断'
    if re.fullmatch(r'(请)?帮我把[^,。?!;]{1,56}(减半|翻倍|调快|调慢|缩短|延长)[。!]*',s):
        if re.search(r'是否|能否|要不要|可不可以|能不能|需不需要|该不该|可否',s):return '讨论'
        if re.search(r'不要|别|不必|不想|不需|不用|暂不|先不|不能|无需|禁止',s):return '暂停'
        return '执行'
    return '讨论'

ADVICE={
    '讨论':'先回应想法，留住还没想清的部分。不要把设想登记成决定。',
    '判断':'先给独立判断，说明最强的反面依据，以及什么会让判断改变。',
    '执行':'核对交付目的和验收方式，先验证最容易走错的一步，保留上次可用结果。',
    '纠偏':'先暂停偏离的部分。回看本人原话和上次认可的结果，找出多加的前提，只修受影响的部分。',
    '暂停':'暂停相关动作，保留现有结果。不要把暂缓理解为永久放弃。'
}

def preview(records,raw,project=None):
    text=plain(raw.get('text',''),2500,True)
    scope=plain(raw.get('scope',''),32)
    mode=raw.get('intent','自动')
    check(mode in INTENTS,'请选择这次要做的事。')
    inferred=route(text)
    intent=inferred if mode=='自动' else mode
    # 手动选执行也不盖过当前的明确停止或纠偏。
    if inferred in ('暂停','纠偏'):intent=inferred
    reasons=[]
    if mode=='执行' and inferred in ('讨论','判断'):
        intent=inferred
        reasons.append('文字里没有清楚的行动指令。选项不能代替本人当下的意思。')
    if intent in ('纠偏','暂停'):reasons.append(ADVICE[intent])
    if project and project['state']=='暂停':reasons.extend(project['reasons'])
    if raw.get('external') is True:reasons.append('涉及外发、付款或不可逆动作。另核对授权、对象和内容。')
    if raw.get('decline') is True:reasons.append('结果变差，先保留上一版，检查目标和办法。')
    caution=[]
    prompt='' if edit_only(text) or no_analysis(text) else _unquoted(text)
    if re.search('假设|假如|按照.*算|比方|举例|姑且|假定|算作|暂按|试算|按.{0,15}算[一算下吧。？]?$',prompt):
        caution.append('出现假设或举例，不能据此更新真实情况。')
    if re.search('你.*(错|不懂)|我不(同意|认同)|我反对|再给你.*机会|你确定|你同意',prompt):
        caution.append('质疑不代表事实改变。对照原有证据和反例，说明保留或改变判断的理由。')
    # 与普通经验一样，停用、质疑、引用过期或反例不通过时，这条经验必须退出提醒。
    # 这里不补写旧库；已有记录和版本历史由用户保管。
    # 上下文筛选放在展示层，不让新版本改变旧库中自定义经验正反例的含义。
    skip=set()
    if intent=='暂停':
        skip.update(k for k in records if k.startswith('method_'))
        skip.add('baseline')
    if pace_context(prompt) and not re.search(r'调参|调优|帮我把|请把|怎么调|优化参数|设为|改成',prompt):
        skip.add('baseline')
    refs=relevance(records,text,scope,skip=skip) if prompt else []
    suggest=any(r['id']=='baseline' for r in refs)
    if prompt and 'baseline' not in records and 'baseline' not in skip:
        suggest=adjustment_context(text)
    if any(r['kind'] in ('目标','观点') for r in refs):
        caution.append('相关记录中有旧目标或观点，只用来理解背景。以这次表达为准。')
    return dict(intent=intent,suggestion=ADVICE[intent],hold=bool(reasons),reasons=reasons,cautions=caution,
                refs=refs,checkpoint=project['good'] if project else '',compareSuggested=suggest,
                limitation='本地规则只作提示，不代表授权，不保存输入。')
