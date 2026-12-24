# Mousepad 일반 텍스트

호스트에서 Sky 사용이 지원되는 경우에만 현재 Computer Use 세션에서 아래 함수를 참고한다. 선택한 빈 새 문서의 창 객체를 target으로 지정하고 입력 직전 상태를 확인한다. 안내는 guide, 실행은 write를 사용한다. 반환된 verified는 입력값 일치만 의미한다. 실제 파일 저장은 별도로 확인한다. 민감 정보에 사용하지 않는다.

```js
// Codex CUA 세션에서 사용하는 일반 텍스트 입력 도우미
async function fillDraft(sky, target, goal, mode = 'guide') {
  if (!['guide','write'].includes(mode) || typeof goal !== 'string' || !goal)
    throw Error('모드와 목표 문장을 확인하세요');
  async function observe() {
    const w = (await sky.list_windows()).find(x => x.id === target.id &&
      x.app === target.app && x.focused && !x.modal);
    if (!w) throw Error('창 전환 감지');
    const {ax_tree} = await sky.get_window_state({window:w});
    function fields(n) {
      return n.role === 'text' && ['focused','editable','showing'].every(s=>n.states?.includes(s))
        ? [n] : (n.children || []).flatMap(fields);
    }
    const found = fields(ax_tree);
    if (found.length !== 1) throw Error('입력란 확인 필요');
    return {title:w.title, value:found[0].value ?? '', id:found[0].native_id};
  }
  let current = await observe();
  if (mode === 'guide') return {title:current.title,length:current.value.length};
  if (current.value === goal) return {verified:true, attempts:0};
  if (current.value || !current.id || current.title !== target.title)
    throw Error('빈 초안이 아닙니다');
  const id = current.id;
  for (let attempts=1; attempts<=2; attempts++) {
    await sky.type_text({text:goal.slice(current.value.length)});
    const next = await observe();
    if (next.id !== id || next.title.replace(/^\*/, '') !== target.title.replace(/^\*/, ''))
      throw Error('문서 전환 감지');
    if (next.value === goal) return {verified:true, attempts, title:next.title};
    if (!goal.startsWith(next.value) || next.value.length <= current.value.length) break;
    current = next;
  }
  throw Error('일치하지 않아 입력 중단');
}

```
