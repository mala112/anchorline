"""对比候选改动。只核对使用者提供的样本，不评判证据真伪，也不保存输入。"""
import re
from decimal import Decimal, InvalidOperation

from .rules import check, plain


def _quantity(value, label):
    # 网页使用十进制文本，避免先转 JS 浮点数而改变边界。
    check(type(value) in (str, int, float), label + '应为数值。')
    text = str(value).strip()
    check(re.fullmatch(r'[+-]?[0-9]{1,16}(?:\.[0-9]{1,12})?', text),
          label + '请用十进制数，整数最多 16 位，小数最多 12 位。')
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(label + '格式无效。') from exc


def compare(raw):
    """一组输入对应同一对象、版本和指标，各样本可有不同的验收区间。"""
    check(isinstance(raw, dict), '请提交一组对照。')
    check(set(raw) <= {'subject', 'metric', 'source', 'mode', 'cases'}, '请检查对照字段。')
    subject = plain(raw.get('subject', ''), 160)
    metric = plain(raw.get('metric', ''), 64, True)
    source = plain(raw.get('source', ''), 300)
    mode = raw.get('mode', '试算')
    check(mode in ('试算', '实测'), '请选择试算或实测。')
    cases = raw.get('cases')
    check(isinstance(cases, list) and 1 <= len(cases) <= 24, '请提供 1 到 24 个对照样本。')
    seen, rows, baselines = set(), [], set()
    for i, case in enumerate(cases, 1):
        label = f'样本 {i} '
        check(isinstance(case, dict) and set(case) <= {'name', 'before', 'after', 'min', 'max'},
              label + '字段无效。')
        name = plain(case.get('name', ''), 60, True)
        check(name not in seen, '请用不同名称区分样本。')
        seen.add(name)
        numbers = {}
        for key, what in [('before', '改前'), ('after', '改后'), ('min', '下限'), ('max', '上限')]:
            value = case.get(key)
            numbers[key] = None if value is None or value == '' else _quantity(value, label + what)
        lo, hi = numbers['min'], numbers['max']
        check(lo is None or hi is None or lo <= hi, label + '下限不能高于上限。')
        before, after = numbers['before'], numbers['after']
        if before is not None:
            baselines.add(before)
        missing = []
        if before is None:
            missing.append('改前值')
        if after is None:
            missing.append('改后值')
        if lo is None and hi is None:
            missing.append('验收范围')
        if missing:
            status = '待补'
            note = '缺' + '、'.join(missing)
        elif lo is not None and after < lo:
            status, note = '低于下限', f'{after} < {lo}'
        elif hi is not None and after > hi:
            status, note = '高于上限', f'{after} > {hi}'
        else:
            status, note = '范围内', f'{before} → {after}'
        rows.append({'name': name, 'status': status, 'note': note})

    gaps = []
    if not subject:
        gaps.append('标明具体对象和版本或条件。')
    if not source:
        gaps.append('补充原始依据和测量方法。')
    if len(baselines) < 2:
        gaps.append('只有一种起点，尚不能比较不同起点受影响的程度。')
    outside = [r['name'] for r in rows if r['status'] in ('低于下限', '高于上限')]
    pending = [r['name'] for r in rows if r['status'] == '待补']
    if outside:
        summary = '有样本超出范围，先看具体偏差。'
    elif pending or gaps:
        summary = '对照还不完整，先补缺项。'
    elif mode == '试算':
        summary = '试算样本在范围内，仍需在实际对象上复核。'
    else:
        summary = '所填实测样本均在范围内，结论只覆盖这些条件。'
    return {'mode': mode, 'metric': metric, 'summary': summary, 'rows': rows,
            'gaps': gaps, 'outside': outside, 'pending': pending,
            'limitation': '本地对照不核实来源，不自动修改参数、授权操作或写入记忆。'}
