"""SKYDIVE amount sheet for the Claude app: explain, diagnose, publish, name.

    python3 -B -X utf8 app/sheet.py check INPUT.json
    python3 -B -X utf8 app/sheet.py run   INPUT.json NEW_DIR

The 5.x engine (scripts/desk5.py) stays the only writer and the final judge. This wrapper
adds what a phone conversation needs: the reason an input was held, where an amount
differs and by how much, an optional supply/VAT/total check, and a readable file name.
It never edits the input, never guesses a correction and never calls the network.
"""
import argparse, hashlib, json, re, shutil, subprocess, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / 'scripts'
sys.path.insert(0, str(KIT))
import constitution52                                    # noqa: E402
import desk5                                             # noqa: E402
from harness4 import norm, protect                       # noqa: E402
from intent5 import external, hold, interrupt            # noqa: E402
from order44 import Order                                # noqa: E402
from safe4 import line, load, local                      # noqa: E402

CAP = 10 ** 15
ENGINE_KEYS = {'order', 'title', 'deidentified', 'rows', 'expected', 'sources'}
OPTIONAL = {'source_totals', 'line_totals'}
TOTAL_WORD = r'(?:합계|소계|총계|총액|총금액|합산액|공급가액|부가세|부가가치세|subtotal|grandtotal|^total)(?:금액|액|원|krw|포함|별도|[0-9]+)?$'
BLOCKED = '실행말|하지마|제외|말고|아니|공유|수정|교체|원본변경|실행금지|만들지마|저장하지마'
ROUTES = {
    'ignore': "order는 '스카이다이브 명령서,'로 시작해야 합니다.",
    'ask_photo': 'order에 적힌 사진 장수와 sources 값이 다릅니다. 받은 자료 수를 다시 세어 맞추거나 빠진 사진을 요청하세요.',
    'protect': 'order 문장에 진료·개인정보로 분류되는 표현이 있습니다. 처리하지 않습니다.',
    'draft': 'order 문장이 초안·보류 요청으로 분류됩니다. 실행하지 않습니다.',
    'stop': 'order 문장에 중단 표현이 있습니다. 실행하지 않습니다.',
}

def won(n):
    return format(n, ',') + '원'

def amount_ok(v):
    return v is None or (type(v) == int and 0 <= v < CAP)

def tax_shape(b):
    return b is None or (type(b) == dict and not set(b) - {'supply', 'vat', 'total'}
                         and all(amount_ok(b.get(k)) for k in ('supply', 'vat', 'total')))

def text_reason(value, label):
    if not isinstance(value, str) or not value.strip():
        return label + '이 비어 있습니다.'
    if len(value.strip()) > 32:
        return '%s이 32자를 넘습니다(%d자). 뜻이 바뀌지 않게 줄이세요.' % (label, len(value.strip()))
    try:
        desk5.checked_text(value, 32)
    except ValueError:
        return label + '에 개인정보·연락처·주소·인증 정보로 보이는 표현이 있습니다. 그 정보가 없는 자료만 다룹니다.'
    return None

def explain(spec):
    """Reasons the engine would hold this input, in the engine's own order. Empty list means none found."""
    if type(spec) != dict:
        return ['입력은 JSON 객체여야 합니다.']
    out = []
    missing = sorted(ENGINE_KEYS - set(spec))
    extra = sorted(set(spec) - ENGINE_KEYS - OPTIONAL - {'tax'})
    if missing:
        out.append('빠진 항목: ' + ', '.join(missing))
    if extra:
        out.append('쓸 수 없는 항목: ' + ', '.join(extra))
    if out:
        return out
    try:
        q = line(spec['order'], 180)
    except ValueError:
        return ['order는 1~180자의 한 줄이어야 하고 키·주소 같은 민감 문자열이 없어야 합니다.']
    if interrupt(q):
        return [ROUTES['stop']]
    status = constitution52.classify(q).get('status')
    if status in {'policy_override', 'stop', 'hold', 'protected', 'needs_review', 'no_desktop'}:
        out.append('order 문장이 %s(으)로 분류되어 실행하지 않습니다.' % status)
    if spec['deidentified'] is not True:
        out.append('deidentified는 자료에 개인·환자 정보가 없음을 확인한 뒤에만 true로 둡니다.')
    if protect(q):
        out.append(ROUTES['protect'])
    sources = spec['sources']
    if type(sources) != int or not 1 <= sources <= 20:
        return out + ['sources는 받은 자료 수(1~20)입니다.']
    route = Order().route(q, user=True, host=True, photos=sources)
    if route != 'pc_task':
        out.append(ROUTES.get(route, 'order 문장이 금액표 작업으로 분류되지 않습니다(%s).' % route))
    nq = norm(q)
    if not re.search('엑셀|검산|금액표|합계표|xlsx', nq):
        out.append('order에 엑셀, 검산, 금액표, 합계표 중 하나가 들어가야 합니다.')
    if hold(nq) or external(nq):
        out.append('order에 보류·전송·삭제 계열 표현이 있습니다. 이 도구는 새 엑셀을 만들고 검산하는 요청만 받습니다.')
    if re.search(BLOCKED, nq):
        out.append('order에 수정·교체·제외·부정 표현이 있습니다. 대상을 먼저 확정한 뒤 만들 내용만 적으세요.')
    rows = spec['rows']
    if type(rows) != list or not 1 <= len(rows) <= 3000:
        return out + ['rows는 1~3,000행의 목록입니다.']
    used = set()
    for i, row in enumerate(rows, 1):
        if type(row) != list or len(row) != 4:
            out.append('%d행: [항목, 수량, 단가, 자료 번호] 네 칸이어야 합니다.' % i)
            continue
        item, qty, unit, doc = row
        why = text_reason(item, '%d행 항목명' % i)
        if why:
            out.append(why)
        elif re.search(TOTAL_WORD, norm(item)):
            out.append('%d행: 소계·합계·공급가액·부가세는 행으로 넣지 않습니다. line_totals, source_totals, expected, tax에 적으세요.' % i)
        if not all(type(n) == int for n in (qty, unit, doc)):
            out.append('%d행: 수량, 단가, 자료 번호는 정수여야 합니다. 소수·외화·음수는 이 합산기가 다루지 않습니다.' % i)
            continue
        if not 1 <= qty <= 10 ** 7:
            out.append('%d행: 수량은 1 이상의 정수입니다.' % i)
        if not 0 <= unit <= 10 ** 12:
            out.append('%d행: 단가는 0 이상의 원화 정수입니다.' % i)
        if not 1 <= doc <= sources:
            out.append('%d행: 자료 번호는 1~%d입니다.' % (i, sources))
        else:
            used.add(doc)
        if len(out) >= 12:
            return out + ['이하 생략. 위 항목부터 고치세요.']
    if out:
        return out
    idle = sorted(set(range(1, sources + 1)) - used)
    if idle:
        out.append('자료 %s에 해당하는 행이 없습니다. sources를 줄이거나 그 자료의 행을 넣으세요.' % ', '.join(map(str, idle)))
    for key, size, label in (('line_totals', len(rows), '행 수'), ('source_totals', sources, '자료 수')):
        if key in spec:
            v = spec[key]
            if type(v) != list or len(v) != size:
                out.append('%s의 길이는 %s(%d)와 같아야 합니다. 원문에 없는 칸은 null입니다.' % (key, label, size))
            elif not all(amount_ok(x) for x in v):
                out.append('%s의 값은 0 이상의 정수 원화 금액이거나 null입니다.' % key)
    if not amount_ok(spec['expected']):
        out.append('expected는 원문에 적힌 품목 금액 합계(정수)이거나 null입니다.')
    why = text_reason(spec['title'], '제목')
    if why:
        out.append(why)
    tax = spec.get('tax')
    blocks = tax if type(tax) == list else [tax]
    if tax is not None and ((type(tax) == list and len(tax) != sources) or not all(tax_shape(b) for b in blocks)):
        out.append('tax는 {"supply": 공급가액, "vat": 세액, "total": 최종 합계} 하나이거나, 자료 순서대로 자료 수(%d)만큼 나열한 목록입니다. 원문에 없는 값과 세액 표시가 없는 자료는 null입니다.' % sources)
    if sum(r[1] * r[2] for r in rows) >= CAP:
        out.append('합계가 처리 범위를 넘습니다.')
    return out

def guesses(qty, unit, stated):
    """Readings that would make the row agree. Candidates for a second look at the source, never a correction."""
    out = []
    if stated % qty == 0 and stated // qty != unit:
        out.append('단가를 %s으로 읽으면 일치' % won(stated // qty))
    if unit and stated % unit == 0 and stated // unit != qty and stated // unit >= 1:
        out.append('수량을 %d로 읽으면 일치' % (stated // unit))
    out.append('원문 금액을 %s으로 읽으면 일치' % won(qty * unit))
    return out

def diagnose(spec):
    """Every level, with amounts. The engine reports only the first failing level and positions."""
    rows, sources = spec['rows'], spec['sources']
    amounts = [r[1] * r[2] for r in rows]
    subs = [0] * sources
    for r, a in zip(rows, amounts):
        subs[r[3] - 1] += a
    total = sum(amounts)
    found = []
    for i, (r, a, s) in enumerate(zip(rows, amounts, spec.get('line_totals') or [None] * len(rows)), 1):
        if s is not None and s != a:
            found.append(dict(scope='row', position=i, source=r[3], item=r[0], quantity=r[1], unit_price=r[2],
                              calculated=a, stated=s, difference=a - s, candidates=guesses(r[1], r[2], s)))
    for k, (a, s) in enumerate(zip(subs, spec.get('source_totals') or [None] * sources), 1):
        if s is not None and s != a:
            found.append(dict(scope='source', position=k, calculated=a, stated=s, difference=a - s))
    if spec['expected'] is not None and spec['expected'] != total:
        found.append(dict(scope='grand', calculated=total, stated=spec['expected'], difference=total - spec['expected']))
    return total, subs, found

def tax_block(tax, base, rows, where):
    """One supply/VAT/total block against the item sum it belongs to (a source subtotal or the whole)."""
    supply, vat, final = tax.get('supply'), tax.get('vat'), tax.get('total')
    checks, holds = [], []
    tag = dict(source=where) if where else {}
    if supply is not None:
        ok = supply == base
        checks.append(dict(tag, name='품목 합계 = 공급가액', ok=ok, calculated=base, stated=supply, difference=base - supply))
        if not ok:
            holds.append(dict(tag, scope='supply', calculated=base, stated=supply, difference=base - supply))
    if None not in (supply, vat, final):
        checks.append(dict(tag, name='공급가액 + 세액 = 최종 합계', ok=supply + vat == final,
                           calculated=supply + vat, stated=final, difference=supply + vat - final))
    if supply is not None and vat is not None:
        gap = vat - supply // 10
        checks.append(dict(tag, name='세액이 공급가액의 10%', ok=abs(gap) <= max(1, rows), difference=gap,
                           note='면세 품목이 섞였거나 행별 절사 방식이 다르면 차이가 날 수 있습니다.'))
    if supply is None and vat is None and final is not None:
        checks.append(dict(tag, name='품목 합계 = 최종 합계(세금 포함 단가)', ok=final == base,
                           calculated=base, stated=final, difference=base - final))
    return checks, holds

def tax_check(spec, total, subs):
    tax = spec.get('tax')
    if not tax:
        return None, []
    checks, holds = [], []
    if type(tax) == list:  # one block per source document
        for k, block in enumerate(tax, 1):
            if block:
                c, h = tax_block(block, subs[k - 1], sum(r[3] == k for r in spec['rows']), k)
                checks += c
                holds += h
    else:
        checks, holds = tax_block(tax, total, len(spec['rows']), None)
    if not checks:
        return None, []
    return dict(checks=checks, all_ok=all(c['ok'] for c in checks)), holds

def review(job):
    spec = load(job)
    reasons = explain(spec)
    if reasons:
        stopped = reasons == [ROUTES['stop']]
        return spec, dict(ok=False, state='stopped' if stopped else 'rejected', published=False, reasons=reasons)
    total, subs, found = diagnose(spec)
    tax, tax_hold = tax_check(spec, total, subs)
    found += tax_hold
    if found:
        return spec, dict(ok=False, state='mismatch', published=False, count=len(found), details=found[:40], tax=tax,
                          next='표시된 위치만 원문에서 다시 읽습니다. 추측으로 고치지 않습니다. 원문 자체가 맞지 않으면 그 칸을 사용자에게 알리고 확인을 받습니다.')
    rows = spec['rows']
    lt, st = spec.get('line_totals') or [], spec.get('source_totals') or []
    return spec, dict(ok=True, state='ready', rows=len(rows), sources=spec['sources'], total=total, source_subtotals=subs,
                      checked=dict(rows='%d/%d' % (sum(v is not None for v in lt), len(rows)),
                                   sources='%d/%d' % (sum(v is not None for v in st), spec['sources']),
                                   grand=spec['expected'] is not None), tax=tax)

def file_name(title):
    clean = unicodedata.normalize('NFC', title)
    clean = re.sub(r'[^0-9A-Za-z\uac00-\ud7a3 ._-]+', ' ', clean)
    clean = re.sub(r'\s+', ' ', clean).strip(' .')[:40].strip()
    return '금액표 ' + clean + '.xlsx' if clean else '금액표.xlsx'

def recheck(path, spec, total, want):
    """Open the published workbook again, independently of the engine's own verification."""
    import openpyxl
    if hashlib.sha256(path.read_bytes()).hexdigest() != want:
        return False
    n = len(spec['rows'])
    formulas = openpyxl.load_workbook(path, data_only=False)['금액 검산']
    values = openpyxl.load_workbook(path, data_only=True)['금액 검산']
    for i, (item, qty, unit, doc) in enumerate(spec['rows'], 5):
        if [formulas.cell(i, c).value for c in (2, 3, 4, 5, 6)] != [item, qty, unit, '=C%d*D%d' % (i, i), doc]:
            return False
        if values.cell(i, 5).value != qty * unit:
            return False
    return formulas.cell(n + 5, 5).value == '=SUM(E5:E%d)' % (n + 4) and values.cell(n + 5, 5).value == total

def run(job, dest):
    job, dest = local(job), local(dest)
    spec, result = review(job)
    if not result['ok']:
        return result
    if dest.exists() or not dest.parent.is_dir():
        return dict(ok=False, state='rejected', published=False, reasons=['결과 폴더는 아직 없는 새 경로여야 하고 그 상위 폴더는 있어야 합니다.'])
    engine_job = job
    if 'tax' in spec:  # the engine accepts only its own keys; the tax block is checked here
        engine_job = dest.parent / (dest.name + '.engine.json')
        if engine_job.exists():
            return dict(ok=False, state='rejected', published=False, reasons=['같은 이름의 엔진 입력 파일이 이미 있습니다. 새 결과 폴더 이름을 쓰세요.'])
        engine_job.write_text(json.dumps({k: v for k, v in spec.items() if k != 'tax'}, ensure_ascii=False, indent=2), encoding='utf8')
    r = subprocess.run([sys.executable, '-B', '-X', 'utf8', str(KIT / 'desk5.py'), 'run', str(engine_job), str(dest)],
                       capture_output=True, text=True, encoding='utf8', timeout=120)
    try:
        receipt = json.loads(r.stdout)
    except ValueError:
        receipt = {}
    if receipt.get('state') == 'stopped':
        return dict(ok=False, state='stopped', published=False, reasons=['중단 신호로 발행하지 않았습니다.'])
    if not receipt.get('ok'):
        return dict(ok=False, state='engine_hold', published=False, engine=receipt or None,
                    reasons=['엔진이 입력을 보류했습니다. 사유가 분류되지 않았으니 추측으로 다시 시도하지 말고 openpyxl·XlsxWriter 설치와 입력 형식을 확인하세요.'])
    book = dest / 'report.xlsx'
    if not recheck(book, spec, result['total'], receipt['workbook']['sha256']):
        return dict(ok=False, state='recheck_failed', published=True, folder=str(dest),
                    reasons=['발행된 파일을 다시 열어 본 결과가 입력과 다릅니다. 이 파일을 전달하지 마세요.'])
    named = dest / file_name(spec['title'])
    shutil.copyfile(book, named)
    luca = receipt['memory']['state'] == 'references_checked'
    say = {'matched': '원문에 적힌 전체 합계 %s과 일치합니다.' % won(result['total']),
           'partial': '전체 합계는 원문에 없어 대조하지 못했고, 적혀 있던 행·자료 금액만 대조했습니다.',
           'arithmetic_only': '원문 금액이 없어 수량×단가 산술만 확인했습니다.'}[receipt['total_check']]
    notes = [say, '사진 글자의 판독 정확도까지 보증하는 것은 아닙니다.']
    if not luca:
        notes.append('LUCA 규칙 대조는 하지 않았습니다(PC 전용).')
    tax = result['tax']
    if tax and not tax['all_ok']:
        notes.append('세액 점검에서 확인이 필요한 항목이 있습니다. 엑셀에는 세금이 들어 있지 않습니다.')
    elif tax:
        notes.append('공급가액·세액·최종 합계의 산술이 맞습니다. 엑셀에는 세금이 들어 있지 않습니다.')
    result.update(state='published', file=str(named), folder=str(dest), total_check=receipt['total_check'],
                  luca_rules_checked=luca, workbook_sha256=receipt['workbook']['sha256'], report=notes)
    return result

def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='action', required=True)
    c = sub.add_parser('check')
    c.add_argument('job', type=Path)
    r = sub.add_parser('run')
    r.add_argument('job', type=Path)
    r.add_argument('out', type=Path)
    a = p.parse_args()
    try:
        result = review(local(a.job))[1] if a.action == 'check' else run(a.job, a.out)
    except (ValueError, OSError) as e:
        result = dict(ok=False, state='rejected', published=False,
                      reasons=['입력 파일을 읽지 못했습니다: ' + (str(e) or type(e).__name__)[:80]])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    sys.exit(0 if result['ok'] else 2)

if __name__ == '__main__':
    main()
