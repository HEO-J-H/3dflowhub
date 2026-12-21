---
name: check-live-before-report
description: 3dflowhub 자동 실행(auto curation) 결과·숫자(보강 수, 판정, 색인, strategy.json 시각)를 사장님께 말하기 전에 항상 쓴다. 서버 최신을 받아 보고, 방금 넣은 수정이 아직 안 돌았으면 다음 실행 시각을 알려 준다.
---

# 보고 전 서버 최신 확인

12/21 로컬 사본(하루 전)을 보고 "보강 0개"라고 잘못 보고한 일에서 나온 규칙.

## 순서

1. `git fetch -q` 후 `git log origin/main -3`으로 최신 자동 커밋 시각 확인.
2. 로컬 memory/ 가 바뀌어 pull이 막히면 `git checkout -q -- memory/ && git pull -q --rebase`. **pull 오류를 `2>/dev/null`로 숨기지 않는다.** 실패하면 `git show origin/main:memory/strategy.json`으로 직접 읽는다.
3. 숫자를 본다. 각 작업 마지막 시각은 strategy.json의 `*_at`(예: `improve_at` 1.5시간, `fix_errcheck_at` 6시간).
4. 방금 푸시한 수정의 효과를 볼 때: 커밋 시각(`git log -1 --format=%cI <해시>`)과 마지막 실행 시각을 비교. 실행이 커밋보다 이르면 "아직 안 돌았음 + 다음 실행 예상 시각(한국 시간)"만 말하고 멈춘다.
5. 자동 실행 자체가 의심되면 `gh run list -R HEO-J-H/3dflowhub -L 4`로 성공 여부 확인.

## 잘못 말했을 때

다음 답변 첫머리에 무엇을 왜 잘못 봤는지 한 줄로 정정한다.
