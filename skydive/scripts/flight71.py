"""SKYDIVE 7.1 fast flight: lint one planned computer_batch and score a run.

Reads only the JSON it is given. No device, network or screen access, and it
grants nothing: a clean result means the batch follows the batching rules, not
that the user approved it.
"""
import json
import re
import sys
from pathlib import Path

LIMIT = 25
WAIT_BUDGET = 40.0
ACTIONS = {"key", "type", "mouse_move", "left_click", "left_click_drag", "right_click",
           "middle_click", "double_click", "triple_click", "scroll", "hold_key",
           "screenshot", "zoom", "cursor_position", "left_mouse_down", "left_mouse_up", "wait"}
VIEW = {"screenshot", "zoom", "cursor_position"}
QUIET = VIEW | {"mouse_move", "scroll", "wait"}
POINT = {"left_click", "right_click", "middle_click", "double_click", "triple_click",
         "left_click_drag", "left_mouse_down", "left_mouse_up", "mouse_move"}
MOVES = {"scroll", "double_click", "right_click", "left_click_drag"}
USER_ONLY = re.compile(r"비밀번호|암호|인증\s*코드|인증번호|로그인|결제|송금|이체|"
                       r"password|passcode|log ?in|sign ?in|pay|transfer", re.I)
GATE = re.compile(r"보내|전송|발송|게시|삭제|덮어쓰|설정\s*변경|"
                  r"send|publish|delete|overwrite", re.I)
GATE_KEYS = {"ctrl+return", "ctrl+enter", "shift+delete"}
OPENERS = re.compile(r"^(return|enter|escape|esc|f1|f[3-9]|f1[0-2]|alt\+.+|.*win.*|.*super.*|.*cmd.*|"
                     r"ctrl\+[onwspfhg]|ctrl\+shift\+[sn]|ctrl\+(home|end|pagedown|pageup)|"
                     r"pagedown|pageup)$")


def chord(text):
    return re.sub(r"\s+", "", str(text or "")).lower()


def lint(batch, confirmed=False):
    errors, warnings = [], []

    def err(rule, at=None):
        errors.append({"rule": rule} if at is None else {"rule": rule, "at": at})

    def warn(rule, at=None):
        warnings.append({"rule": rule} if at is None else {"rule": rule, "at": at})

    if not isinstance(batch, list) or not batch or not all(isinstance(a, dict) for a in batch):
        return {"ok": False, "errors": [{"rule": "shape"}], "warnings": [], "actions": 0, "acting": 0}
    if len(batch) > LIMIT:
        err("too_long")
    moved = None
    waits = 0.0
    views = 0
    acting = []
    gates = []
    previous = None
    for i, a in enumerate(batch, 1):
        kind = a.get("action")
        if kind not in ACTIONS:
            err("unknown_action", i)
            continue
        if kind in VIEW:
            views += kind != "cursor_position"
        if kind == "wait":
            d = a.get("duration", 0)
            if not isinstance(d, (int, float)) or isinstance(d, bool) or d < 0:
                err("bad_wait", i)
            else:
                waits += d
                if d > 5:
                    warn("long_wait", i)
        if kind not in QUIET:
            acting.append(i)
            summary = a.get("action_summary")
            if not isinstance(summary, str) or not summary.strip():
                err("no_summary", i)
                summary = ""
            key = chord(a.get("text")) if kind in ("key", "hold_key") else ""
            if USER_ONLY.search(summary):
                err("user_only", i)
            elif GATE.search(summary) or key in GATE_KEYS:
                gates.append(i)
            elif key == "delete":
                warn("delete_key", i)
        if kind in POINT and kind != "mouse_move":
            if moved is not None:
                err("stale_coordinate", i)
            elif previous == "left_click" and kind == "left_click":
                warn("click_chain", i)
        if kind in MOVES or (kind in ("key", "hold_key") and OPENERS.match(chord(a.get("text")))):
            if moved is None:
                moved = i
        if kind not in ("wait", "screenshot", "zoom", "cursor_position"):
            previous = kind
    if waits > WAIT_BUDGET:
        err("timeout_risk")
    if acting and batch[-1].get("action") != "screenshot":
        err("no_final_view")
    if views > 3:
        warn("many_views")
    if gates:
        if not confirmed:
            for i in gates:
                err("gate_in_batch", i)
        elif len(gates) > 1 or len(acting) > 1:
            err("gate_not_alone", gates[0])
    return {"ok": not errors, "errors": errors, "warnings": warnings,
            "actions": len(batch), "acting": len(acting)}


def score(actions, calls):
    if not (isinstance(actions, int) and isinstance(calls, int) and actions > 0 and calls > 0):
        raise ValueError("actions and calls must be positive integers")
    stepwise = 2 * actions + 1
    return {"actions": actions, "calls": calls, "per_call": round(actions / calls, 2),
            "stepwise_calls": stepwise, "calls_saved": max(0, stepwise - calls),
            "ratio": round(stepwise / calls, 1)}


def _k(text, summary="단축키"):
    return {"action": "key", "text": text, "action_summary": summary}


def _t(text="가나다", summary="글자 입력"):
    return {"action": "type", "text": text, "action_summary": summary}


def _c(summary="칸 선택", kind="left_click"):
    return {"action": kind, "coordinate": [100, 100], "action_summary": summary}


_S = {"action": "screenshot", "scale": 0.5}
_W = {"action": "wait", "duration": 0.5}


def fixtures():
    return [
        ([_c(), _t(), _k("Tab"), _t(), _S], False, set()),
        ([_k("ctrl+s", "저장 창 열기"), _W, _t("새 이름.xlsx", "파일 이름 입력"), _k("Return", "새 이름으로 저장"), _W, _S], False, set()),
        ([_k("ctrl+s", "저장 창 열기"), _W, _c("저장 버튼 누르기"), _S], False, {"stale_coordinate"}),
        ([_c("메뉴 열기", "right_click"), _c("항목 고르기"), _S], False, {"stale_coordinate"}),
        ([{"action": "scroll", "coordinate": [5, 5], "scroll_direction": "down", "scroll_amount": 3}, _c(), _S], False, {"stale_coordinate"}),
        ([_c("파일 열기", "double_click"), _W, _c("본문 누르기"), _S], False, {"stale_coordinate"}),
        ([_c(), _t()], False, {"no_final_view"}),
        ([_c(), _t(), {"action": "zoom", "region": [0, 0, 10, 10]}], False, {"no_final_view"}),
        ([_S], False, set()),
        ([{"action": "zoom", "region": [0, 0, 10, 10]}], False, set()),
        ([_t()] * 25 + [_S], False, {"too_long"}),
        ([_t()] * 24 + [_S], False, set()),
        ([{"action": "type", "text": "x"}, _S], False, {"no_summary"}),
        ([{"action": "fly"}, _S], False, {"unknown_action"}),
        ([], False, {"shape"}),
        ("left_click", False, {"shape"}),
        ([_c("메일 보내기 버튼 누르기"), _S], False, {"gate_in_batch"}),
        ([_c("메일 보내기 버튼 누르기"), _S], True, set()),
        ([_t("안녕하세요", "본문 입력"), _c("메일 보내기 버튼 누르기"), _S], True, {"gate_not_alone"}),
        ([_k("ctrl+Return", "작성 완료"), _S], False, {"gate_in_batch"}),
        ([_k("shift+Delete", "항목 정리"), _S], False, {"gate_in_batch"}),
        ([_c("파일 삭제 확인"), _S], False, {"gate_in_batch"}),
        ([_c("기존 파일 덮어쓰기 확인"), _S], False, {"gate_in_batch"}),
        ([_t("1234", "비밀번호 입력"), _S], False, {"user_only"}),
        ([_t("1234", "비밀번호 입력"), _S], True, {"user_only"}),
        ([_c("결제 버튼 누르기"), _S], True, {"user_only"}),
        ([_c("Send the reply"), _S], False, {"gate_in_batch"}),
        ([_c("Sign in"), _S], False, {"user_only"}),
        ([{"action": "wait", "duration": 30}, {"action": "wait", "duration": 15}, _S], False, {"timeout_risk"}),
        ([{"action": "wait", "duration": -1}, _S], False, {"bad_wait"}),
        ([_k("F2", "이름 바꾸기 시작"), _t("새 이름", "이름 입력"), _k("Tab", "다음 칸"), _c(), _S], False, set()),
        ([_k("alt+h", "홈 탭 열기"), _c("굵게 누르기"), _S], False, {"stale_coordinate"}),
    ]


def check():
    passed = 0
    for batch, confirmed, want in fixtures():
        got = {e["rule"] for e in lint(batch, confirmed)["errors"]}
        if got != want:
            raise AssertionError("fixture %d: %s != %s" % (passed + 1, sorted(got), sorted(want)))
        passed += 1
    warned = lint([_c(), _c(), _S])["warnings"]
    if [w["rule"] for w in warned] != ["click_chain"]:
        raise AssertionError("click_chain")
    if score(14, 3) != {"actions": 14, "calls": 3, "per_call": 4.67, "stepwise_calls": 29,
                        "calls_saved": 26, "ratio": 9.7}:
        raise AssertionError("score")
    return passed + 2


def main(argv):
    try:
        if not argv:
            print(check())
            return 0
        if argv[0] == "check" and len(argv) in (2, 3) and argv[2:] in ([], ["--confirmed"]):
            raw = json.loads(Path(argv[1]).read_text(encoding="utf-8-sig"))
            if isinstance(raw, dict):
                raw = raw.get("actions")
            out = lint(raw, confirmed=len(argv) == 3)
            print(json.dumps(out, ensure_ascii=False))
            return 0 if out["ok"] else 1
        if argv[0] == "score" and len(argv) == 3:
            print(json.dumps(score(int(argv[1]), int(argv[2]))))
            return 0
        raise ValueError("usage: flight71.py | check BATCH.json [--confirmed] | score ACTIONS CALLS")
    except (ValueError, OSError) as exc:
        print(json.dumps({"error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
