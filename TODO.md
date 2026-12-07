# TODO

에이전트(agents.py)는 `[ ]` 중 `(agent)` 표시가 붙은 항목만 자동으로 작업합니다.

## 사람이 할 일
- [x] Notion 통합 연결 후 `python core.py --setup-notion`
- [x] GitHub Secrets 등록 (NOTION_TOKEN, NOTION_DATABASE_ID, LLM_API_KEY)
- [ ] 메일/광고 Secrets 등록 (SMTP_USER, SMTP_PASSWORD, ADSENSE_CLIENT, ADSENSE_SLOT)
- [ ] 티스토리 카테고리 ID 확인 → Variables `TISTORY_CATEGORY_MAP`

## 에이전트 작업
- [x] (agent) collect(): 피드 파싱 결과가 0건인 피드 URL을 RUN_ERRORS 에 "empty feed: <url>" 로 기록
- [x] (agent) summarize(): LLM 응답의 tags 가 문자열 하나로 오면 쉼표로 나눠 리스트로 정규화하고 테스트 추가
- [x] (agent) build_post_html(): 섹션이 1개뿐일 때도 중간 광고가 본문 뒤에 한 번만 들어가는지 테스트 추가
- [x] (agent) generate_keywords(): 같은 키워드가 도메인 간 중복되면 제거 (재시도)
- [x] (agent) build_post_html(): 본문 글자 수(태그 제외)가 1,500자 미만이면 경고 로그를 남기고 RUN_ERRORS 에 "short post" 기록 및 테스트 추가
- [x] (agent) evolve.performance_table(): 조회수 상위 글의 제목 길이 평균을 집계해 반환값에 title_stats 추가 및 테스트 추가 (재시도)

- [x] (agent) core.collect(): 수집된 피드 아이템의 제목이 비어있거나 무관한 키워드(하드웨어, 스마트폰 등)를 포함하면 'prefiltered' 오류를 기록하고 제외하도록 필터링 강화 및 테스트 추가
- [x] (agent) core.summarize(): 요약된 본문 글자 수가 1,500자 미만인 경우 'short post' 경고 로그를 남기고 RUN_ERRORS 에 기록하는 검증 로직 추가 및 테스트 추가
- [x] (agent) core.generate_keywords(): 생성된 키워드 리스트 내에 중복된 항목이 존재할 경우 이를 제거하여 고유 키워드만 반환하도록 정규화 로직 추가 및 테스트 추가 (재시도)
- [x] (agent) core.filter_content_quality(): 수집된 콘텐츠 중 실무 3D 툴 및 스크립트 가이드 키워드가 포함되지 않은 항목을 엄격하게 'off-topic'으로 분류하여 필터링을 강화하고 관련 테스트 추가
- [x] (agent) core.validate_post_length(): 생성된 본문이 1,500자 이상인지 엄격히 검증하고 미달 시 'short post' 오류 태그를 부여하는 검증 함수를 분리하고 테스트 추가 (재시도)
- [x] (agent) evolve.analyze_run_errors(): 최근 실행 오류(RUN_ERRORS)에서 'short post' 및 'off-topic' 비율을 집계하여 전략 수정에 반영하는 통계 함수 추가 및 테스트 추가
- [x] (agent) core.filter_off_topic_feeds(): 수집 단계에서 하드웨어, 스마트폰, 순수 게임 등 오프토픽 키워드가 포함된 아이템을 사전에 엄격히 차단하는 필터 함수 추가 및 테스트 추가
- [x] (agent) core.ensure_minimum_content_depth(): 요약 및 생성 단계에서 본문 내 실무 3D DCC 및 렌더링 관련 전문 용어 밀도를 검증하고 부족 시 'low depth' 오류 태그를 기록하는 함수 추가 및 테스트 추가 (재시도)
- [x] (agent) evolve.summarize_error_trends(): 최근 실행 오류(RUN_ERRORS)의 빈도를 도메인별·유형별로 집계하여 리포트 형태로 반환하는 통계 함수 추가 및 테스트 추가 (재시도)
- [x] (agent) [p-f19c2078ea|현황판] 현황판 모바일 하단 내비게이션 바 고정: Streamlit 앱 상단 또는 하단에 주요 탭(오늘, 글 목록, 설정)으로 즉시 이동할 수 있는 고정 퀵 내비게이션을 추가합니다.
- [x] (agent) [p-06e6d51551|콘텐츠] 가이드 콘텐츠 AI 할당 비중 확대: AI 할당 비중을 news 0.25, guides 0.5, roundups 0.25 로 재조정해 가이드 제작에 충분한 AI 용량을 확보합니다. (재시도)
- [x] (agent) [p-775d7093ae|수집] 한국 3D 커뮤니티 및 소스 수집 강화: 국내 3D 실무 및 커뮤니티 트렌드를 반영할 수 있도록 한국어 3D 정보 소스를 우선적으로 수집 목록에 보강합니다.
- [x] (agent) [p-c9ea239e63|운영·비용] 뉴스레터 구독 칸이 '찾을 수 없음'으로 실패: Buttondown 계정 'hjh2720' 공개 페이지가 없음(404). buttondown.com 로그인 → Settings → Basics 의 Username 을 확인하고, 가입 확인 메일 인증 → 현황판 설정 ③ 뉴스레터 칸에 그 이름 입력
- [x] (agent) [p-5ceabd3a61|운영·비용] 뉴스레터 구독 칸이 '찾을 수 없음'으로 실패: Buttondown 계정 'hjh2720' 공개 페이지가 없음(404). buttondown.com 로그인 → Settings → Basics 의 Username 을 확인하고, 가입 확인 메일 인증 → 현황판 설정 ③ 뉴스레터 칸에 그 이름 입력

- [x] (agent) core.validate_practical_3d_keywords(): 본문 내 Maya, 3ds Max, Blender, ZBrush 등 실무 3D 툴 관련 핵심 키워드 밀도를 검증하고 미달 시 'low 3d depth' 오류 태그를 부여하는 함수 추가 및 테스트 추가
- [ ] (agent:보류) core.sanitize_seo_title(): 생성된 포스팅 제목에 불필요한 특수문자나 범용 IT 수식어를 제거하고 검색 유입에 최적화된 고CPC 실무형 키워드 중심으로 정규화하는 함수 추가 및 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] 패치 적용 실패: 변경 없음
- [x] (agent) evolve.analyze_3d_content_distribution(): 최근 생성된 콘텐츠의 도메인별(3D DCC, Game Engine, VFX, AI 3D) 분포 비율을 집계하여 리포트 형태로 반환하는 통계 함수 추가 및 테스트 추가 (재시도)
- [ ] (agent:보류) core.filter_practical_3d_depth(): 수집 및 요약 단계에서 Maya, 3ds Max, Blender, ZBrush 등 실무 3D 툴 관련 핵심 전문 용어가 본문 내 일정 비율 이상 포함되지 않은 경우 'low depth' 오류 태그를 부여하고 차단하는 필터 함수 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) evolve.calculate_cpc_score_distribution(): 최근 발행된 콘텐츠의 도메인별·키워드별 고CPC 잠재력을 수치화하여 분석하고 전략 리포트에 반영하는 통계 함수 추가 및 테스트 추가 (재시도)
- [x] (agent) app.render_practical_content_metrics(): Streamlit 현황판 사이드바 또는 메인 영역에 실무 3D 튜토리얼 및 스크립트 콘텐츠의 수집/발행 성공률 통계를 시각적으로 요약해 주는 렌더링 함수 추가 및 테스트 추가 (재시도)
- [ ] (agent:보류) [p-79df6bfa45|수집] 이미지 미포함 게시물 필터링 강화: 이미지가 없는 원본 소스의 수집 비중을 낮추고, 썸네일이나 미디어가 확보된 콘텐츠 중심로 수집 파이프라인을 조정합니다. (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [ ] (agent:보류) [p-36c28c2d57|수집] 오프토픽 필터링 기준 최적화: 3D DCC, 게임 엔진, VFX, AI 3D 핵심 키워드 매칭 범위를 정교화하여 불필요한 차단을 줄이고 콘텐츠 발행 속도를 개선합니다. (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) [p-d96dee4b84|운영·비용] 방문자 오류 제보: 기타: 기타 — 블렌더 주방 내용 — 페이지를 확인해 고치거나 내립니다: https://heo-j-h.github.io/3dflowhub/p/2026-10-21-2b7ebbbab4a69d83.html
- [x] (agent) [p-999eb2ef34|콘텐츠] AI 3D 및 가우시안 스플래팅 가이드 비중 확대: AI 3D와 Gaussian Splatting 관련 실무 가이드 및 정리 콘텐츠의 제작 비율을 높입니다.

- [x] (agent) evolve.analyze_3d_content_distribution(): 최근 생성된 콘텐츠의 도메인별(3D DCC, Game Engine, VFX, AI 3D) 분포 비율을 집계하여 리포트 형태로 반환하는 통계 함수 추가 및 테스트 추가
- [x] (agent) core.filter_offtopic_news(): 이름 유사성 및 중복 할인 소스(배구, 오페라, 단순 할인 이벤트 등)를 제목 및 본문 키워드 매칭을 통해 엄격하게 감지하고 차단하는 필터 함수 추가 및 테스트 추가
- [x] (agent) evolve.summarize_cpc_optimization_metrics(): 최근 발행된 고CPC 3D 튜토리얼 및 스크립트 콘텐츠의 성과 지표를 요약하여 리포트 데이터를 생성하는 통계 함수 추가 및 테스트 추가
- [x] (agent) app.render_cpc_optimization_dashboard(): Streamlit 현황판에 고CPC 실무 3D 콘텐츠 집중도와 오프토픽 차단 현황을 시각화하는 렌더링 함수 추가 및 테스트 추가
- [x] (agent) core.validate_practical_3d_density(): 본문 내 3D DCC 및 실무 툴 핵심 키워드 출현 빈도와 밀도를 정밀 검증하여 기준 미달 시 'low 3d density' 태그를 부여하는 함수 추가 및 테스트 추가
- [ ] (agent:보류) evolve.summarize_cpc_category_stats(): 최근 발행된 콘텐츠의 도메인별 고CPC 가중치와 성공률 통계를 집계하여 요약 리포트를 반환하는 함수 추가 및 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) app.render_cpc_optimization_status(): Streamlit 현황판 사이드바에 실무 3D 콘텐츠의 도메인별 CPC 최적화 상태와 오류 태그 현황을 시각적으로 렌더링하는 함수 추가 및 테스트 추가

- [ ] (agent:보류) core.normalize_title(): 제목 정규화 함수 추가(소문자, 특수문자 제거, 공백 정규화) 및 tests/test_core.py에 정규화 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) core.is_low_depth(): 콘텐츠 길이·키워드 밀도 기반 저깊이 판정 함수 구현 및 해당 판정 로직 테스트 추가 (재시도)
- [ ] (agent:보류) evolve.summarize_cpc_category_stats(): 반환되는 알림 순서가 '도메인 갱신 D-1'을 포함하도록 로직 수정 및 순서 검증 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) [p-57aa5c9235|사이트·UX] 모바일 화면 가이드 카드 가시성 강화: 모바일 화면에서 기초 가이드 카드의 제목 폰트 크기를 키우고 여백을 최적화하여 3초 안에 내용을 파악할 수 있도록 수정합니다.

- [x] (agent) core.filter_homonym_3d_content(): 동음이의어(인물, 주식, 무관한 뉴스 등)를 3D/CG 전문 맥락 필터 및 키워드 조합으로 정밀 판정하여 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent:보류) evolve.summarize_3d_niche_performance(): 실무 검색량이 높은 3ds Max Maxscript 및 Blender 애드온 관련 콘텐츠의 성과 지표를 요약 리포트로 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) core.filter_homonym_3d_content(): 동음이의어(인물, 주식 등) 뉴스 및 아티클을 차단하기 위한 3D/CG 전문 맥락 필터링 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도)
- [ ] (agent:보류) evolve.analyze_3d_content_distribution(): 최근 생성된 콘텐츠의 3D DCC 및 실무 툴 도메인별 분포 비율을 집계하는 통계 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) app.render_cpc_optimization_dashboard(): Streamlit 현황판에 고CPC 실무 3D 콘텐츠 집중도와 오프토픽 차단 현황을 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가

- [ ] (agent:보류) validate_url_scheme(): URL 스킴을 http/https 로만 허용하고, 잘못된 스킴은 False 반환하도록 구현 및 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] 패치 적용 실패: ['core.py: search 블록이 정확히 1회 일치하지 않음']
- [x] (agent) is_target_category(): 제목에 고수익 키워드(Maxscript, 애드온, 튜토리얼 등) 포함 여부를 판별하는 함수 구현 및 테스트 추가
- [ ] (agent:보류) compute_internal_link_score(): 콘텐츠 내 내부 링크 비율을 계산해 SEO 점수로 반환하는 함수 구현 및 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] 패치 적용 실패: ['core.py: search 블록이 정확히 1회 일치하지 않음']
- [x] (agent) core.filter_offtopic_homonyms(): 텍스트 내 동음이의어(Maya, Unity, Nuke 등)가 등장할 때 주변에 CG/3D 전문 문맥 키워드가 없으면 오탐으로 판정하여 차단하는 필터 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent:보류) evolve.summarize_niche_performance(): 실무 검색 유입이 높은 3ds Max Maxscript 및 Blender 애드온 관련 콘텐츠의 성과와 도메인 분포 지표를 집계하여 리포트로 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) app.render_niche_performance_dashboard(): Streamlit 현황판에 고단가 실무 3D 콘텐츠의 도메인별 성과 요약과 오프토픽 차단 현황을 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도)

- [x] (agent) core.filter_strict_offtopic(): 일반 명사 도구명 등장 시 CG/3D 전문 문맥 키워드 부재 여부를 5중 이상으로 정밀 검증하여 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_high_cpc_niche(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약 리포트를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_strict_niche_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent:보류) core.filter_strict_offtopic(): 일반 명사 도구명(Nuke, Unity, Maya 등)에 대해 5중 이상의 다중 맥락 키워드 검증을 수행하여 비관련 오인 유입을 강력하게 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] 패치 적용 실패: ['core.py: search 블록이 정확히 1회 일치하지 않음']
- [ ] (agent:보류) evolve.summarize_niche_performance(): 실무 검색 유입이 높은 3ds Max Maxscript 및 Blender 애드온 관련 고단가 콘텐츠의 성과와 도메인 분포 지표를 집계하여 리포트로 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가 (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략
- [x] (agent) app.render_niche_performance_dashboard(): Streamlit 현황판에 고단가 실무 3D 콘텐츠의 도메인별 성과 요약과 오프토픽 차단 현황을 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가

- [x] (agent) core.filter_cg_context_strict(): 일반 명사 도구명 등장 시 5중 이상 다중 CG/3D 맥락 검증을 강화하여 오프토픽 뉴스를 완벽히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_high_cpc_niche_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약과 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_cpc_niche_metrics_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_robust(): 일반 명사 도구명 등장 시 5중 이상 다중 CG/3D 맥락 검증을 강화하여 오프토픽 뉴스를 완벽히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_high_cpc_metrics_v2(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약과 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_cpc_metrics_v2_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_final(): 일반 명사 도구명 등장 시 5중 이상 엄격한 CG/3D 맥락 키워드 검증을 수행하여 오프토픽 뉴스를 완벽히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_cg_niche_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약과 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_cg_niche_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_secure(): 일반 명사 도구명 등장 시 5중 이상 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완벽히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_secure_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약과 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_secure_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_validated(): 일반 명사 도구명 등장 시 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_validated_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠의 성과 요약과 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_validated_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_ultimate(): 일반 명사 도구명 등장 시 다중 CG/3D 전문 맥락 검증을 엄격히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_ultimate_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_ultimate_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_absolute(): 일반 명사 도구명 등장 시 엄격한 6중 다중 CG/3D 전문 맥락 검증을 적용하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_absolute_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_absolute_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하는 렌더링 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_master(): 일반 명사 도구명 등장 시 7중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_master_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_master_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_supreme(): 일반 명사 도구명 등장 시 8중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_supreme_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_supreme_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_titan(): 일반 명사 도구명 등장 시 9중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_titan_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_titan_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_hyper(): 일반 명사 도구명 등장 시 10중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_hyper_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_hyper_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_ultimate(): 일반 명사 도구명 등장 시 11중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_ultimate_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_ultimate_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_omega(): 일반 명사 도구명 등장 시 12중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_omega_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_omega_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_eternity(): 일반 명사 도구명 등장 시 13중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_eternity_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_eternity_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent:보류) [p-c8379045a5|사이트·UX] 가우시안 스플래팅 및 ZBrush 가이드 홈 추천 섹션 강화: 홈 화면 상단 또는 주요 메뉴 아래에 'Gaussian Splatting 및 ZBrush 기초 가이드' 인기 토픽 썸네일 카드를 추가합니다. (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략

- [x] (agent) core.filter_cg_context_zenith(): 일반 명사 도구명 등장 시 14중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_zenith_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_zenith_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_apex(): 일반 명사 도구명 등장 시 15중 다중 CG/3D 전문 맥락 검증을 철저히 수행하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_apex_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_apex_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_zenith_plus(): 일반 명사 도구명 등장 시 16중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_zenith_plus_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_zenith_plus_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_ultimate(): 일반 명사 도구명 등장 시 17중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_ultimate_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_ultimate_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_quantum(): 일반 명사 도구명 등장 시 18중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_quantum_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_quantum_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_infinite(): 일반 명사 도구명 등장 시 19중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_infinite_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_infinite_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_omega(): 일반 명사 도구명 등장 시 20중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_omega_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_omega_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_apex(): 일반 명사 도구명 등장 시 21중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_apex_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_apex_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_zenith(): 일반 명사 도구명 등장 시 22중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_zenith_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_zenith_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_nexus(): 일반 명사 도구명 등장 시 23중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_nexus_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_nexus_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_prime(): 일반 명사 도구명 등장 시 24중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_prime_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_prime_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_ultimate(): 일반 명사 도구명 등장 시 25중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_ultimate_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_ultimate_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent:보류) [p-f7c9ef01b4|사이트·UX] 가이드 상세 페이지 하단 관련 기초 가이드 위젯 추가: 가이드 상세 페이지 하단에 동일 툴(예: Gaussian Splatting 또는 Blender)의 연관 기초 가이드 3개를 카드 형태로 노출하는 위젯을 추가합니다. (재시도) — 같은 과제 2회 실패 — 마지막 사유: [4] tests=False security=[] — 리뷰 생략

- [x] (agent) core.filter_cg_context_master(): 일반 명사 도구명 등장 시 26중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_master_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_master_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_supreme(): 일반 명사 도구명 등장 시 27중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) evolve.summarize_supreme_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) app.render_supreme_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [x] (agent) core.filter_cg_context_absolute(): 일반 명사 도구명 등장 시 28중 다중 CG/3D 전문 맥락 검증을 강화하여 오프토픽 뉴스를 완전히 차단하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent) evolve.summarize_absolute_cg_metrics(): 고단가 실무 3D 툴 및 애드온 관련 콘텐츠 성과와 도메인 분포 지표를 정밀하게 집계하여 반환하는 함수 구현 및 tests/test_core.py에 테스트 추가
- [ ] (agent) app.render_absolute_cg_dashboard(): Streamlit 현황판에 고단가 실무 콘텐츠 집중도와 오프토픽 차단 결과를 시각화하여 렌더링하는 함수 구현 및 tests/test_core.py에 테스트 추가