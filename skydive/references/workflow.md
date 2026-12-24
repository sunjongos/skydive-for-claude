# 작업 기록과 일괄 생성

이 스킬의 scripts 폴더를 기준으로 스크립트 경로를 해석한다. Python 3.9 이상이 사용 가능한 경우에만 호출한다. 로컬 파일을 만들 수 없거나 사용자가 원치 않으면 대화에서 단계별로 확인하고 다른 대화에서 복구할 수 있다고 주장하지 않는다. 안내·미리보기에는 작업 기록 파일을 만들지 않는다.

## 단계 기록

작업공간의 전용 작업 폴더에 새 작업마다 별도 계획과 장부를 둔다. 계획은 UTF-8 JSON이다. id에는 일반적인 동작명과 순번만 사용한다. 환자명, 계정, URL, 경로, 원문, 인증 정보는 넣지 않는다. 장부는 작업 상태를 저장한다. 실제 조작은 연결된 도구로 수행한다. 장부 자체는 실행 지시나 허가가 아니다.

```json
{"target":"workspace","steps":[{"id":"inspect","kind":"read"},{"id":"draft","kind":"file"}]}
```

target은 windows, cloud, mac, browser, workspace, connected_app 중 주 대상이다. 앱이 여러 개면 단계마다 대상을 다시 확인한다. 예시는 scripts 경로와 파일명을 실제 환경의 절대 경로로 바꿔 실행한다.

```text
python -B flight.py preview --plan plan.json
python -B flight.py init --plan plan.json --db run.sqlite
python -B flight.py begin --db run.sqlite --rev 0 --step inspect
python -B flight.py finish --db run.sqlite --rev 1 --step inspect --proof view_checked
python -B flight.py begin --db run.sqlite --rev 2 --step draft
python -B flight.py finish --db run.sqlite --rev 3 --step draft --proof saved --artifact note.txt
python -B flight.py check --db run.sqlite --step draft --artifact note.txt
python -B flight.py status --db run.sqlite
python -B flight.py history --db run.sqlite
```

- 항상 실제 응답의 rev와 next.id를 사용한다. begin이 성공한 뒤에만 해당 단계를 수행한다. 동시 실행 충돌이면 status를 새로 읽는다. finish는 실제 결과를 관찰한 뒤에만 기록한다. read는 url_checked, view_checked, test_passed 중 하나다. edit는 value_checked, saved, test_passed 중 하나다. commit은 외부 효과가 있는 작업으로 receipt_checked가 필요하다. file은 saved와 일반 파일 경로가 필요하며 SHA-256과 바이트 수만 남긴다.
- 아래 변경 명령도 --db, --rev, --step을 붙인다. ready에서 pause 후 resume할 수 있다. revise --plan 수정본.json은 대상과 완료 단계를 유지하고 남은 계획만 교체한다. 명시적 중단 시 더 조작하지 않는다.
- 복구 시 status부터 읽는다. running은 이전 동작이 이미 일어났을 수 있다. 결과 불명은 hold --proof uncertain, 창 변경은 hold --proof focus_changed로 review 상태에 둔다. 실제 완료가 확인되면 finish한다. 실행되지 않았다는 근거가 있을 때만 reset --proof not_applied로 paused에 놓고 재개 요청 범위에서 resume한다. 불명확하면 반복하지 않는다. complete는 재실행하지 않는다. 파일은 check하고 실제 형식과 내용도 다시 확인한다.
- 증빙 코드는 작업자가 관찰한 사실을 기록한다. 장부가 외부 서비스의 성공 여부를 자동으로 증명하지 않는다. 다른 환경으로 자동 복제되지 않는다.

## CSV → TXT 초안

사용자가 지정한 UTF-8 CSV와 템플릿만 사용한다. 예를 들어 CSV 열이 ‘업무,기한’이면 템플릿은 ‘{{업무}} 마감은 {{기한}}입니다.’다. 단순 문자열 치환만 하며 수식이나 코드를 실행하지 않는다. 한 번에 500행, 입력 파일당 2MB, 출력 총 25MB 이하다.

```text
python -B batch.py preview list.csv template.txt drafts
python -B batch.py create list.csv template.txt drafts
python -B batch.py check list.csv template.txt drafts
```

preview에서 필드와 수량을 확인한다. 실행 요청일 때만 새 전용 폴더에 create한다. 중단 복구는 동일한 원본과 전용 폴더를 확인하고 create 대신 resume한다. 기존 파일이 다르면 중단한다. check에서 개수와 해시를 확인한다. 초안을 발송하지 않는다.
