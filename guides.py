"""기초 가이드 — DCC 툴의 기본 기능(모디파이어·메뉴·패널·노드)을 '영상 + 단계별 사용법 + 예시'로 정리하는 상시 레퍼런스.

새 소식(시간이 지나면 낡음)과 달리 오래 검색되는 에버그린 콘텐츠. 디자이너는 글보다 영상·이미지를 선호하므로
페이지 맨 위에 튜토리얼 영상(유튜브 임베드)을 두고, 글은 '언제 쓰나 → 따라하기 → 주요 옵션 → 활용 예시 → 자주 하는 실수' 순.

- 영상: 유튜브 검색(키 불필요) → oEmbed 로 임베드 가능 여부·제목·채널 확인 (원본은 유튜브에서 재생, 저작권 안전)
- 근거: 문서 주소를 알 수 있는 툴(Blender·Houdini)은 공식 문서 본문을 AI 에 함께 보여줌, 나머지는 공식 문서 검색 링크
- 생성: 하루 몇 개씩 (AI 한도 여유 있을 때만), content/guides/*.json → build_site 가 /learn/ 페이지로
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests

import core
import gsc

GUIDE_DIR = core.ROOT / "content" / "guides"
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/130 Safari/537.36",
      "Accept-Language": "en-US,en;q=0.9"}

BL = "https://docs.blender.org/manual/en/latest/"
HOU = "https://www.sidefx.com/docs/houdini/nodes/sop/"

# (도구, 분류, 영문 이름, 한국어 제목, 공식 문서 URL 또는 None)
CATALOG: list[tuple[str, str, str, str, str | None]] = [
    # AI 3D 및 가우시안 스플래팅 실무 가이드 비중 확대
    ("AI 3D", "가우시안 스플래팅", "Gaussian Splatting fundamentals", "3D 가우시안 스플래팅(3DGS) 기초와 실무 파이프라인", None),
    ("AI 3D", "가우시안 스플래팅", "Nerfstudio and 3D Gaussian Splatting training", "Nerfstudio로 커스텀 3D 가우시안 스플래팅 학습하기", None),
    ("AI 3D", "신경렌더링", "Instant-NGP and NeRF workflow", "Instant-NGP 기반 실시간 신경 라디언스 필드(NeRF) 구축", None),
    ("AI 3D", "AI 메시 생성", "Tripo3D and MeshAnything", "AI 이미지 투 3D 메시 생성 툴 비교 및 실무 적용", None),
    ("AI 3D", "가우시안 스플래팅", "Splatting to Unreal Engine workflow", "가우시안 스플래팅 데이터를 언리얼 엔진으로 임포트하는 법", None),
    ("AI 3D", "가우시안 스플래팅", "Blender Gaussian Splatting add-ons", "Blender용 가우시안 스플래팅 애드온 활용 가이드", None),
    # 실제 AI 3D 도구 — 공식 저장소·문서를 근거로 (2026-12-11: 막연한 'AI 3D 툴' 가이드 88개를 숨기고 실제 도구로 다시 채움)
    ("AI 3D", "AI 메시 생성", "TRELLIS image-to-3D", "TRELLIS로 이미지 한 장에서 3D 모델(GLB) 만들기", "https://github.com/microsoft/TRELLIS"),
    ("AI 3D", "AI 메시 생성", "Hunyuan3D 2.1", "Hunyuan3D 2.1로 텍스처 있는 3D 모델 만들기", "https://github.com/Tencent-Hunyuan/Hunyuan3D-2.1"),
    ("AI 3D", "AI 메시 생성", "Stable Fast 3D", "Stable Fast 3D — 이미지에서 몇 초 만에 3D 에셋 만들기", "https://github.com/Stability-AI/stable-fast-3d"),
    ("AI 3D", "AI 메시 생성", "TripoSR", "TripoSR — 이미지 한 장으로 빠르게 3D 메시 만들기", "https://github.com/VAST-AI-Research/TripoSR"),
    ("AI 3D", "AI 메시 생성", "Meshy API and web app", "Meshy로 텍스트·이미지에서 3D 모델 만들기", "https://docs.meshy.ai/"),
    ("AI 3D", "가우시안 스플래팅", "Photos to Gaussian Splatting", "사진·영상으로 가우시안 스플래팅 만들기 — 원조 연구 코드와 쉬운 도구 비교", "https://github.com/graphdeco-inria/gaussian-splatting"),
    ("AI 3D", "가우시안 스플래팅", "SuperSplat editor", "SuperSplat으로 가우시안 스플래팅 정리·편집하기", "https://github.com/playcanvas/supersplat"),
    # 2026-12-12 추가 — 별·최근 업데이트·라이선스 확인한 실제 저장소만 (첫 6개 README 대조에서 지어낸 내용 0)
    ("AI 3D", "AI 메시 생성", "TRELLIS.2", "TRELLIS.2로 고품질 3D 에셋 만들기 — TRELLIS와 달라진 점", "https://github.com/microsoft/TRELLIS.2"),
    ("AI 3D", "AI 메시 생성", "TripoSG", "TripoSG — 이미지에서 정밀한 3D 형태 만들기", "https://github.com/VAST-AI-Research/TripoSG"),
    ("AI 3D", "AI 메시 생성", "SPAR3D", "SPAR3D(Stable Point Aware 3D) — 이미지에서 3D 만들고 포인트로 고치기", "https://github.com/Stability-AI/stable-point-aware-3d"),
    ("AI 3D", "가우시안 스플래팅", "Brush", "Brush — 내 PC·브라우저에서 가우시안 스플래팅 학습하기 (상업 사용 가능)", "https://github.com/ArthurBrussee/brush"),
    ("AI 3D", "가우시안 스플래팅", "gsplat", "gsplat — 상업 작업에도 쓸 수 있는 가우시안 스플래팅 라이브러리", "https://github.com/nerfstudio-project/gsplat"),
    ("AI 3D", "사진으로 3D", "VGGT", "VGGT — 사진 여러 장에서 카메라 위치·깊이·점구름 한 번에 얻기", "https://github.com/facebookresearch/vggt"),
    ("AI 3D", "ComfyUI 3D", "ComfyUI-3D-Pack", "ComfyUI-3D-Pack으로 노드 연결해 이미지→3D 만들기", "https://github.com/MrForExample/ComfyUI-3D-Pack"),
    # 2026-12-13 3D 자동화 공정 — 공정 단계별 도구를 폭넓게 (상용·오픈소스), 공식 문서·저장소가 확인된 것만
    ("Pixyz Studio", "Python 자동화", "Pixyz Python API algo functions", "Pixyz Python API로 테셀레이션·최적화 자동화하기", "https://docs.unity.com/en-us/asset-transformer-studio/2026.5.0/api/python/algo_functions"),
    ("3D 자동화 공정", "사진 복원", "RealityScan command line", "RealityScan 명령줄로 사진→3D 자동 처리하기", "https://dev.epicgames.com/documentation/en-us/realityscan/command-line-operations"),
    ("3D 자동화 공정", "사진 복원", "COLMAP tutorial", "COLMAP으로 사진에서 카메라 위치·점구름 만들기", "https://colmap.github.io/tutorial.html"),
    ("3D 자동화 공정", "CAD 테셀레이션", "Open CASCADE mesh", "Open CASCADE로 CAD(STEP)를 정밀하게 메시로 바꾸기", "https://dev.opencascade.org/doc/overview/html/occt_user_guides__mesh.html"),
    ("3D 자동화 공정", "BIM 변환", "IfcOpenShell", "IfcOpenShell로 IFC(BIM)를 3D 메시로 변환하기", "https://github.com/IfcOpenShell/IfcOpenShell"),
    ("3D 자동화 공정", "최적화", "meshoptimizer", "meshoptimizer로 메시 단순화·LOD 자동 만들기", "https://github.com/zeux/meshoptimizer"),
    ("3D 자동화 공정", "최적화", "Instant Meshes", "Instant Meshes로 자동 쿼드 리토폴로지", "https://github.com/wjakob/instant-meshes"),
    ("3D 자동화 공정", "UV", "xatlas", "xatlas로 UV 자동 펴기·패킹", "https://github.com/jpcy/xatlas"),
    ("Blender", "자동화", "Command line baking", "Blender를 화면 없이 실행해 PBR 맵 자동 베이크하기", "https://docs.blender.org/manual/en/latest/render/cycles/baking.html"),
    ("Houdini", "자동화", "PDG TOPs batch processing", "Houdini PDG(TOPs)로 대량 부품 자동 처리 공정 만들기", "https://www.sidefx.com/docs/houdini/tops/index.html"),
    ("AI 3D", "ComfyUI 3D", "ComfyUI Hunyuan3D wrapper", "ComfyUI에서 Hunyuan3D로 3D 모델·텍스처 만들기", "https://github.com/kijai/ComfyUI-Hunyuan3DWrapper"),
    # 3ds Max — 모디파이어
    ("3ds Max", "모디파이어", "Edit Poly modifier", "Edit Poly 모디파이어 — 폴리곤 모델링의 기본", None),
    ("3ds Max", "모디파이어", "TurboSmooth modifier", "TurboSmooth — 부드러운 서브디비전", None),
    ("3ds Max", "모디파이어", "Bend modifier", "Bend — 오브젝트 휘게 하기", None),
    ("3ds Max", "모디파이어", "Twist modifier", "Twist — 비틀기", None),
    ("3ds Max", "모디파이어", "Taper modifier", "Taper — 끝을 좁히거나 넓히기", None),
    ("3ds Max", "모디파이어", "FFD modifier", "FFD — 격자로 자유 변형", None),
    ("3ds Max", "모디파이어", "Shell modifier", "Shell — 두께 만들기", None),
    ("3ds Max", "모디파이어", "Symmetry modifier", "Symmetry — 좌우 대칭 모델링", None),
    ("3ds Max", "모디파이어", "Chamfer modifier", "Chamfer — 모서리 깎기", None),
    ("3ds Max", "모디파이어", "UVW Map modifier", "UVW Map — 기본 UV 매핑", None),
    ("3ds Max", "모디파이어", "Unwrap UVW modifier", "Unwrap UVW — UV 펼치기", None),
    ("3ds Max", "모디파이어", "Sweep modifier", "Sweep — 스플라인 따라 단면 뽑기", None),
    ("3ds Max", "모디파이어", "Noise modifier", "Noise — 표면에 불규칙한 굴곡", None),
    ("3ds Max", "모디파이어", "Skin modifier", "Skin — 본에 메시 연결(스키닝)", None),
    ("3ds Max", "모디파이어", "Morpher modifier", "Morpher — 모프 타깃·표정", None),
    ("3ds Max", "모디파이어", "ProOptimizer modifier", "ProOptimizer — 폴리곤 수 줄이기", None),
    # 3ds Max — 메뉴·패널
    ("3ds Max", "메뉴·패널", "Command Panel and Modifier List", "커맨드 패널과 모디파이어 리스트 사용법", None),
    ("3ds Max", "메뉴·패널", "Modifier Stack", "모디파이어 스택 — 순서·끄기·합치기", None),
    ("3ds Max", "메뉴·패널", "Graphite Modeling Tools ribbon", "Graphite 모델링 툴(리본)", None),
    ("3ds Max", "메뉴·패널", "Slate Material Editor", "Slate 머티리얼 에디터", None),
    ("3ds Max", "메뉴·패널", "Render Setup dialog", "렌더 설정(Render Setup) 창", None),
    ("3ds Max", "메뉴·패널", "Scene Explorer and Layer Explorer", "씬 익스플로러·레이어 관리", None),
    ("3ds Max", "스크립트", "MAXScript Listener basics", "MAXScript 리스너 — 첫 스크립트 실행", None),
    # Blender — 모디파이어·에디터
    ("Blender", "모디파이어", "Subdivision Surface modifier", "Subdivision Surface — 부드러운 서브디비전",
     BL + "modeling/modifiers/generate/subdivision_surface.html"),
    ("Blender", "모디파이어", "Mirror modifier", "Mirror — 대칭 모델링", BL + "modeling/modifiers/generate/mirror.html"),
    ("Blender", "모디파이어", "Array modifier", "Array — 반복 복제", BL + "modeling/modifiers/generate/array.html"),
    ("Blender", "모디파이어", "Bevel modifier", "Bevel — 모서리 둥글게", BL + "modeling/modifiers/generate/bevel.html"),
    ("Blender", "모디파이어", "Solidify modifier", "Solidify — 두께 만들기", BL + "modeling/modifiers/generate/solidify.html"),
    ("Blender", "모디파이어", "Boolean modifier", "Boolean — 합치기·빼기", BL + "modeling/modifiers/generate/booleans.html"),
    ("Blender", "모디파이어", "Simple Deform modifier", "Simple Deform — 휘기·비틀기·테이퍼",
     BL + "modeling/modifiers/deform/simple_deform.html"),
    ("Blender", "모디파이어", "Shrinkwrap modifier", "Shrinkwrap — 표면에 달라붙이기",
     BL + "modeling/modifiers/deform/shrinkwrap.html"),
    ("Blender", "모디파이어", "Decimate modifier", "Decimate — 폴리곤 수 줄이기", BL + "modeling/modifiers/generate/decimate.html"),
    ("Blender", "에디터", "Shader Editor", "셰이더 에디터 — 노드로 재질 만들기", BL + "editors/shader_editor.html"),
    ("Blender", "에디터", "Outliner", "아웃라이너 — 씬 정리", BL + "editors/outliner/index.html"),
    ("Blender", "에디터", "Geometry Nodes basics", "지오메트리 노드 입문", BL + "modeling/geometry_nodes/introduction.html"),
    ("Blender", "에디터", "UV Editor unwrapping", "UV 에디터 — 펼치기 기본", BL + "editors/uv/index.html"),
    # Houdini — SOP 노드
    ("Houdini", "노드", "Scatter SOP", "Scatter — 표면에 점 뿌리기", HOU + "scatter.html"),
    ("Houdini", "노드", "Copy to Points SOP", "Copy to Points — 점마다 복제", HOU + "copytopoints.html"),
    ("Houdini", "노드", "Attribute Wrangle SOP", "Attribute Wrangle — VEX 한 줄로 속성 다루기", HOU + "attribwrangle.html"),
    ("Houdini", "노드", "PolyExtrude SOP", "PolyExtrude — 면 돌출", HOU + "polyextrude.html"),
    ("Houdini", "노드", "Boolean SOP", "Boolean — 합치기·빼기", HOU + "boolean.html"),
    # Unreal Engine
    ("Unreal Engine", "에디터", "Material Editor basics", "머티리얼 에디터 기본", None),
    ("Unreal Engine", "에디터", "Blueprint basics", "블루프린트 입문", None),
    ("Unreal Engine", "렌더링", "Nanite virtualized geometry", "Nanite — 고폴리곤을 그대로", None),
    ("Unreal Engine", "렌더링", "Lumen global illumination", "Lumen — 실시간 GI 설정", None),
    ("Unreal Engine", "에디터", "Sequencer cinematic", "시퀀서 — 시네마틱 만들기", None),
    # ── 2차 주제 (가이드 비중 50% 배분에 맞춰 확충, 문서 주소는 응답 확인함) ──
    ("3ds Max", "모델링", "Line spline and Lathe modifier", "Line·Lathe — 회전체(컵·병) 만들기", None),
    ("3ds Max", "모델링", "Extrude modifier for splines", "Extrude — 스플라인을 입체로", None),
    ("3ds Max", "모델링", "Array tool", "Array — 규칙적으로 복제·배열", None),
    ("3ds Max", "모델링", "Lattice modifier", "Lattice — 철골·와이어 구조 만들기", None),
    ("3ds Max", "메뉴·패널", "Track View Curve Editor", "Track View 커브 에디터 — 애니메이션 다듬기", None),
    ("3ds Max", "렌더링", "Arnold renderer basics in 3ds Max", "Arnold 렌더 기초 설정", None),
    ("Blender", "모델링", "Loop Cut and Slide", "Loop Cut — 엣지 루프 추가", BL + "modeling/meshes/editing/edge/loopcut_slide.html"),
    ("Blender", "모델링", "Proportional Editing", "Proportional Editing — 부드럽게 함께 움직이기",
     BL + "editors/3dview/controls/proportional_editing.html"),
    ("Blender", "모디파이어", "Screw modifier", "Screw — 회전체·나선 만들기", BL + "modeling/modifiers/generate/screw.html"),
    ("Blender", "모디파이어", "Lattice modifier", "Lattice — 격자로 형태 변형", BL + "modeling/modifiers/deform/lattice.html"),
    ("Blender", "모디파이어", "Weld modifier", "Weld — 겹친 정점 합치기", BL + "modeling/modifiers/generate/weld.html"),
    ("Blender", "리깅", "Weight Paint", "Weight Paint — 본 영향 칠하기", BL + "sculpt_paint/weight_paint/index.html"),
    ("Houdini", "노드", "VDB from Polygons SOP", "VDB from Polygons — 볼륨으로 변환", HOU + "vdbfrompolygons.html"),
    ("Houdini", "노드", "Remesh SOP", "Remesh — 고른 폴리곤으로 재구성", HOU + "remesh.html"),
    ("Houdini", "노드", "Sweep SOP", "Sweep — 커브 따라 단면 뽑기", HOU + "sweep.html"),
    ("Houdini", "노드", "Mountain SOP", "Mountain — 노이즈로 지형·변형", HOU + "mountain.html"),
    ("Unreal Engine", "에디터", "Landscape tool basics", "Landscape — 지형 만들기 기초", None),
    ("Unreal Engine", "이펙트", "Niagara particle system basics", "Niagara — 파티클 이펙트 입문", None),
    ("Unreal Engine", "렌더링", "Movie Render Queue", "Movie Render Queue — 고품질 영상 출력", None),
    ("Maya", "모델링", "Extrude and Bevel", "Extrude·Bevel — 폴리곤 모델링 기본기", None),
    ("Maya", "에디터", "Hypershade material editor", "Hypershade — 재질 만들기", None),
    ("ZBrush", "모델링", "DynaMesh", "DynaMesh — 형태를 자유롭게 늘리기", None),
    ("ZBrush", "모델링", "ZRemesher", "ZRemesher — 자동 리토폴로지", None),
    ("Substance 3D", "페인터", "Substance Painter baking mesh maps", "Substance Painter 맵 베이킹", None),
    # Maya · ZBrush · Substance
    ("Maya", "메뉴·패널", "Channel Box and Attribute Editor", "채널 박스·어트리뷰트 에디터", None),
    ("Maya", "모델링", "Multi-Cut tool", "Multi-Cut — 엣지 자르기·루프", None),
    ("ZBrush", "브러시", "ZBrush basic brushes", "ZBrush 기본 브러시", None),
    ("Substance 3D", "페인터", "Substance Painter layers and masks", "Substance Painter 레이어·마스크", None),
    # Blender 실무 기초 — 운영자가 정리해 둔 실무 주제 목록(2026-10)을 가이드로 (내용은 공식 문서 기준으로 새로 작성)
    ("Blender", "모델링", "Inset Faces", "Inset — 면 안쪽으로 면 넣기", BL + "modeling/meshes/editing/face/inset_faces.html"),
    ("Blender", "모델링", "Extrude Individual Faces", "Extrude Individual — 면마다 따로 밀어내기", BL + "modeling/meshes/editing/face/extrude_individual_faces.html"),
    ("Blender", "모델링", "Bevel tool (Ctrl+B)", "Bevel 도구 — 엣지·버텍스 챔퍼", BL + "modeling/meshes/editing/edge/bevel.html"),
    ("Blender", "모델링", "Bridge Edge Loops", "Bridge Edge Loops — 두 구멍 잇기", BL + "modeling/meshes/editing/edge/bridge_edge_loops.html"),
    ("Blender", "모델링", "Merge vertices (M)", "Merge — 버텍스 합치기", BL + "modeling/meshes/editing/mesh/merge.html"),
    ("Blender", "모델링", "Separate (P)", "Separate — 오브젝트 분리(디테치)", BL + "modeling/meshes/editing/mesh/separate.html"),
    ("Blender", "오브젝트", "Join (Ctrl+J)", "Join — 오브젝트 합치기(어태치)", BL + "scene_layout/object/editing/join.html"),
    ("Blender", "모델링", "Recalculate Normals (Shift+N)", "Normals — 면 방향 뒤집기·재계산", BL + "modeling/meshes/editing/mesh/normals.html"),
    ("Blender", "선택", "Select Linked (Ctrl+L)", "Select Linked — 연결된 덩어리(엘리먼트) 선택", BL + "modeling/meshes/selecting/linked.html"),
    ("Blender", "선택", "Checker Deselect", "Checker Deselect — 하나 건너 선택", BL + "modeling/meshes/selecting/checker_deselect.html"),
    ("Blender", "모델링", "Connect Vertex Path (J)", "Connect Vertex Path — 버텍스 사이 엣지 잇기", BL + "modeling/meshes/editing/vertex/connect_vertex_path.html"),
    ("Blender", "모델링", "Knife tool (K)", "Knife — 원하는 곳에 엣지 넣기", None),
    ("Blender", "모델링", "Edge Slide (GG)", "Edge Slide — 엣지 따라 버텍스 이동", BL + "modeling/meshes/editing/edge/edge_slide.html"),
    ("Blender", "오브젝트", "Set Origin", "Set Origin — 원하는 위치로 원점 옮기기", BL + "scene_layout/object/origin.html"),
    ("Blender", "기본 조작", "Snapping", "Snapping — 스냅 설정", BL + "editors/3dview/controls/snapping.html"),
    ("Blender", "기본 조작", "3D Cursor", "3D 커서 — 오브젝트를 원하는 위치로", BL + "editors/3dview/3d_cursor.html"),
    ("Blender", "기본 조작", "Transform Orientations", "Transform Orientation — 기즈모를 로컬·노멀 축으로", BL + "editors/3dview/controls/orientation.html"),
    ("Blender", "오브젝트", "Apply Transforms", "Apply — 스케일·회전 적용(리셋 엑스폼)", BL + "scene_layout/object/editing/apply.html"),
    ("Blender", "오브젝트", "Link/Transfer Data (copy modifiers)", "모디파이어를 다른 오브젝트에 복사", BL + "scene_layout/object/editing/link_transfer/index.html"),
    ("Blender", "기본 조작", "Viewport Overlays statistics", "뷰포트 오버레이 — 폴리곤 수·노멀 표시", BL + "editors/3dview/display/overlays.html"),
    ("Blender", "기본 조작", "Auto Save", "자동 저장 설정", BL + "editors/preferences/save_load.html"),
    ("Blender", "오브젝트", "Show/Hide (H)", "숨기기·보이기 (H / Alt+H)", BL + "scene_layout/object/editing/show_hide.html"),
    ("Blender", "모델링", "To Sphere", "To Sphere — 사각 면을 원형으로", BL + "modeling/meshes/editing/mesh/transform/to_sphere.html"),
    ("Blender", "모델링", "Triangles to Quads", "Tris to Quads — 삼각면을 사각면으로", BL + "modeling/meshes/editing/face/triangles_quads.html"),
    ("Blender", "모델링", "Curve modeling basics", "커브 모델링 기초", BL + "modeling/curves/introduction.html"),
    ("Blender", "텍스처", "Texture Paint brushes", "텍스처 페인트 — 브러시 설정", BL + "sculpt_paint/texture_paint/index.html"),
    ("Blender", "UV", "Export UV Layout", "UV 레이아웃 이미지로 내보내기", BL + "modeling/meshes/uv/editing.html"),
    ("Blender", "기본 조작", "Shade Smooth and Auto Smooth", "스무딩 — Shade Smooth·Auto Smooth(스무딩 그룹)", BL + "scene_layout/object/editing/shading.html"),
    ("Blender", "기본 조작", "Pivot Point (Individual Origins)", "피벗 포인트 — 면·오브젝트별로 각각 스케일", BL + "editors/3dview/controls/pivot_point/index.html"),
    ("Blender", "선택", "X-Ray select through", "X-Ray — 뒤쪽 점·선·면까지 선택", None),
    ("Blender", "기본 조작", "Clip Start and End", "뷰포트 클리핑 — 가까이 가면 잘릴 때", BL + "editors/3dview/sidebar.html"),
]

# 도구마다 100개 이상 — 확장 주제 (영문 이름이 이미 있으면 제외)
import guide_catalog  # noqa: E402

_have = {(t[0], t[2].lower()) for t in CATALOG}
CATALOG += [t for t in guide_catalog.topics() if (t[0], t[2].lower()) not in _have]

DOC_SEARCH = {
    "Blender": "https://docs.blender.org/manual/en/latest/search.html?q={q}",
    "Houdini": "https://www.sidefx.com/search/?q={q}",
    "NVIDIA Omniverse": "https://www.google.com/search?q=site%3Adocs.omniverse.nvidia.com+{q}",
    "3ds Max": "https://help.autodesk.com/view/3DSMAX/2026/ENU/?query={q}",
    "Maya": "https://help.autodesk.com/view/MAYAUL/2026/ENU/?query={q}",
    "Unreal Engine": "https://dev.epicgames.com/community/search?query={q}",
    "ZBrush": "https://help.maxon.net/search?q={q}",
    "Substance 3D": "https://helpx.adobe.com/search.html#q={q}",
}


def slug(tool: str, name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", f"{tool} {name}".lower()).strip("-")
    return base[:60] + "-" + hashlib.md5(f"{tool}|{name}".encode()).hexdigest()[:4]


def doc_link(tool: str, name: str, url: str | None) -> str:
    return url or DOC_SEARCH.get(tool, "https://www.google.com/search?q={q}").format(q=quote(f"{tool} {name}"))


_STOP = {"tutorial", "modifier", "and", "the", "for", "with", "how", "use", "using", "tool", "tools"}


def _video_words(query: str) -> list[str]:
    """영상 제목과 맞춰 볼 핵심 단어 — 붙여 쓴 이름은 쪼갬(VRayAmbientOcclusion → vray·ambient·occlusion), and·the 등은 뺌.
    (붙여 쓴 이름·'and' 때문에 맞는 영상도 탈락 → 자동 보충 주제가 전부 품질 미달, 2026-11-24)"""
    parts = []
    for w in re.findall(r"[A-Za-z0-9]+", query):
        parts += re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+[A-Za-z]*", w) or [w]
    return list(dict.fromkeys(p.lower() for p in parts if len(p) > 2 and p.lower() not in _STOP))


VIDEO_CHECK = """You check whether YouTube videos belong on a learning page. For each item decide from the video title whether the video
teaches THAT page's specific topic. Different wording, plural or language is fine ("How to retopologize" fits "Retopology modifier").
Answer false when the video is only about the same software but another feature, a general introduction/installation of the software
(unless the page itself is about basics/installation), another program, or an event/news talk. If the page is about command line, scripting,
API or automation, a video of normal manual (GUI) use is false.
Items: {items}
Return JSON {{"r": {{"<key>": true|false}}}} with every key."""


VIDEO_RECHECK = """A strict reviewer rejected these YouTube videos for these learning pages. Overturn wrong rejections.
Return true when the page's specific topic (the feature, tool, node, error or subject it is named after) is itself a main subject of the video
title, even if the video is an introduction to that topic, covers it together with a related topic, or uses other wording.
Return false when the title only shares the software name, a generic word (SOP, modifier, CAD, import, tutorial, install), or another feature,
and false for ordinary manual (GUI) use when the page is about command line, scripting, API or automation.
Items: {items}
Return JSON {{"r": {{"<key>": true|false}}}} with every key."""


def _ask_fit(prompt: str, items: list[dict]) -> dict[str, bool]:
    raw = core.llm(prompt.format(items=json.dumps(items, ensure_ascii=False)),
                   max_tokens=100 + 20 * len(items), json_mode=True, temperature=0)
    try:
        out = core._parse_json(raw)
    except ValueError:  # 깨진 JSON — 판정 없음으로
        return {}
    r = out.get("r") if isinstance(out, dict) else None
    keys = {i["key"] for i in items}
    return {k: v for k, v in r.items() if k in keys and isinstance(v, bool)} if isinstance(r, dict) else {}


def videos_fit(items: list[dict]) -> dict[str, bool]:
    """[{key, page, video}] → {key: 이 쪽 주제를 가르치는 영상인가}. 제목 단어 2개만 맞으면 통과하던 규칙이
    'RealityScan command line' 에 수동 사용법 영상을 붙였음 (12/23 사장님 제보). 판정 못 받은 key 는 빠짐."""
    r = _ask_fit(VIDEO_CHECK, items)
    no = [i for i in items if r.get(i["key"]) is False]
    if no:  # 한 번 판정은 맞는 영상(Nanite and Lumen 등)도 뺐음 — 탈락은 두 번 다 아니어야. 재심 답이 없으면 판정 없음
        again = _ask_fit(VIDEO_RECHECK, no)
        for i in no:
            r.pop(i["key"])
            if i["key"] in again:
                r[i["key"]] = again[i["key"]]
    return r


def _search_videos(query: str, n: int = 6) -> list[dict]:
    """유튜브 검색 → 임베드되고 제목 단어가 맞는 후보 (AI 안 씀)."""
    try:
        r = requests.get("https://www.youtube.com/results", params={"search_query": query}, headers=UA, timeout=20)
        ids = list(dict.fromkeys(re.findall(r'"videoId":"([\w-]{11})"', r.text)))[:10]
    except requests.RequestException:
        return []
    out = []
    words = _video_words(query)
    for vid in ids:
        try:
            o = requests.get("https://www.youtube.com/oembed", timeout=15,
                             params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"})
            if not o.ok:  # 임베드 금지·삭제 영상
                continue
            meta = o.json()
        except (requests.RequestException, ValueError):
            continue
        title = meta.get("title", "")
        if words and sum(w in title.lower() for w in words) < min(2, len(words)):
            continue  # 주제와 덜 맞는 영상 제외
        out.append({"id": vid, "title": title, "author": meta.get("author_name", "")})
        if len(out) >= n:
            break
    return out


def find_videos_many(pages: dict[str, list[str]], n: int = 2) -> dict[str, list[dict]] | None:
    """{키: [검색어, 예비 검색어…]} → {키: 영상 n개}. 후보를 다 모아 AI 판정은 한 번에 — 쪽마다·검색어마다 따로 불러
    하루 AI 의 절반을 영상 판정이 썼음 (12/23). 판정 자체를 못 하면 None."""
    cands: dict[str, list[dict]] = {}
    for key, queries in pages.items():
        found: dict[str, dict] = {}
        for q in queries:
            if len(found) < n:  # 앞 검색어로 모자랄 때만 예비 검색어
                found.update({v["id"]: v for v in _search_videos(q) if v["id"] not in found})
        cands[key] = list(found.values())[:6]
    items = [{"key": f"{i}-{v['id']}", "page": pages[k][0], "video": v["title"]} for i, (k, vs) in enumerate(cands.items()) for v in vs]
    try:
        ok = videos_fit(items) if items else {}
    except Exception as e:  # noqa: BLE001 — 예산 초과 포함
        core.log.info("영상 판정 실패: %s", e)
        return None
    return {k: [v for v in vs if ok.get(f"{i}-{v['id']}")][:n] for i, (k, vs) in enumerate(cands.items())}


def find_videos(*queries: str, n: int = 2) -> list[dict]:
    """영상 n개 (제목·채널은 oEmbed, 주제는 AI 판정). 둘째 검색어부터는 예비. 판정 못 하면 안 붙임."""
    return (find_videos_many({"x": list(queries)}, n) or {}).get("x", [])


# Unity 'com.unity.*' 쪽은 이름·버전뿐인 패키지 소개 — 근거로 쓰니 10개가 잘못 통과하고 코루틴 가이드가 딴 주제로 바뀜 (12/23)
STUB_DOC = re.compile(r"docs\.unity3d\.com/.*Manual/com\.unity\.")


def doc_part(doc: str, name: str, n: int = 5000) -> str:
    """긴 문서는 앞머리 + 기능 이름이 가장 많이 나오는 구간 — 앞 5천 자만 읽어 ZBrush Split·Merge 설명을 못 보고 틀린 옵션을 '확인'했음 (12/23)."""
    if len(doc) <= n:
        return doc
    head, size = 1200, n - 1200
    words = [w for w in re.findall(r"[a-z0-9]{3,}", name.lower()) if w not in ("and", "the", "modifier", "node")]
    low = doc.lower()
    at = max(range(head, max(head, len(doc) - size) + 1, 400), key=lambda i: sum(low.count(w, i, i + size) for w in words))
    return doc[:head] + " … " + doc[at:at + size]


def _doc_text(url: str | None, limit: int = 6000) -> str:
    if not url or STUB_DOC.search(url):
        return ""
    try:
        from bs4 import BeautifulSoup
        md = "//documentation.chaos.com/space/" in url  # 화면은 스크립트지만 주소 끝에 .md 를 붙이면 본문 (사이트가 안내하는 공식 글자판)
        r = requests.get(url + ".md" if md else url, headers=UA, timeout=20)
        r.raise_for_status()
        if md:
            r.encoding = "utf-8"
            t = re.sub(r"\A---.*?\n---\n|!\[[^\]]*\]\([^)]*\)|</?[a-z][^>]*>|[*#|]+", " ", r.text, flags=re.S)
            return re.sub(r"\s+", " ", t).strip()[:limit]
        if r.encoding and r.encoding.lower() == "iso-8859-1":  # 문자셋 안 밝힌 페이지(Maxon) — 'ZBrushâs' 처럼 깨짐 (12/22)
            r.encoding = "utf-8"
        soup = BeautifulSoup(r.text, "html.parser")
        main = soup.find("main") or soup.find(attrs={"role": "main"}) or soup.body
        return re.sub(r"\s+", " ", main.get_text(" ") if main else "")[:limit]
    except Exception:
        return ""


DOC_IMAGE_LICENSE = {"docs.blender.org": ("Blender Manual", "CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/")}


def doc_images(url: str | None, n: int = 3) -> list[dict]:
    """공식 문서의 그림(패널 스크린샷·예시) — 재사용이 허용된 문서(Blender 매뉴얼, CC BY-SA)만, 출처와 함께."""
    from urllib.parse import urljoin, urlparse
    if not url or urlparse(url).netloc not in DOC_IMAGE_LICENSE:
        return []
    try:
        from bs4 import BeautifulSoup
        r = requests.get(url, headers=UA, timeout=20)
        r.raise_for_status()
        r.encoding = "utf-8"  # 헤더에 charset 이 없으면 latin-1 로 읽혀 글자가 깨짐
    except Exception:
        return []
    soup = BeautifulSoup(r.text, "html.parser")
    for a in soup.select("a.headerlink"):  # 문단 고정 링크(¶) 제거
        a.decompose()
    main = soup.find(attrs={"role": "main"}) or soup.body
    out = []
    for img in main.find_all("img") if main else []:
        src = img.get("src") or ""
        if "_images/" not in src or src.lower().endswith(".svg"):
            continue  # 로고·아이콘 제외
        fig = img.find_parent("figure")
        cap = fig.find("figcaption") if fig else None
        out.append({"src": urljoin(url, src), "alt": (img.get("alt") or "")[:120],
                    "caption": re.sub(r"\s+", " ", cap.get_text(" ", strip=True))[:160] if cap else "",
                    "source": url})
        if len(out) >= n:
            break
    return out


_KEY = re.compile(r"(?:Ctrl|Shift|Alt|Tab|Enter|Esc|Space|Delete|Home|UI|OK|F\d{1,2}|[A-Z])")  # 단축키는 경로 아님
_UI = re.compile(r"[A-Z][A-Za-z0-9]*(?:[ -][A-Z0-9][A-Za-z0-9]*)*")


def menu_path(steps: list[str], name: str, n: int = 6) -> list[str]:
    """단계 글에서 메뉴 경로(영문 UI 이름)를 순서대로 뽑아 도식용으로 (AI 호출 없음).
    기능 이름이 처음 나오는 단계까지만 — 그 뒤는 옵션 조절이라 경로가 아님."""
    key = name.split()[0].lower()
    path: list[str] = []
    for st in steps:
        for m in _UI.findall(st):
            m = m.strip()
            if len(m) > 1 and m not in path and not _KEY.fullmatch(m):
                path.append(m)
        if key in st.lower():
            break
    else:
        return []  # 경로 끝(기능 선택)이 안 보이면 도식 생략
    return path[:n] if len(path) >= 2 else []


def _text(x) -> str:
    """AI 가 문자열 대신 {"mistake":..,"fix":..} 같은 객체를 줄 때 '값 → 값' 으로."""
    if isinstance(x, dict):
        return " → ".join(str(v) for v in x.values() if v)
    return str(x)


def _site_context(q: str) -> str:
    """사이트에 이미 있는 관련 자료 (rag 검색) — 서로 어긋나지 않게 근거로 붙임. 실패해도 글쓰기는 계속."""
    try:
        import rag
        c = rag.context_for(q, k=3)
        return c + "\n" if c else ""
    except Exception:  # noqa: BLE001
        return ""


def shortcut_ref(tool: str) -> str:
    """Blender 글 프롬프트에 붙이는 실제 기본 단축키 목록 — 문서엔 단축키가 거의 없어 AI 가 옛 버전 키를 지어냄 (12/27 24개 글 수정)."""
    if tool != "Blender":
        return ""
    keys = (core.ROOT / "knowledge" / "blender_keys.txt").read_text(encoding="utf-8")
    return ("Real Blender 4.2 default shortcuts (ground truth). Mention a shortcut only if it is listed here for that mode "
            "with that same action; otherwise give the menu path and no shortcut. Keys pressed while a tool is running "
            f"(e.g. C, E, F during Loop Cut) and add-on keys are not in this list:\n{keys}\n")


def _tool_en(tool: str) -> str:
    """한글 도구 이름 → 영어 (가우시안 스플래팅 → Gaussian Splatting) — 영상 검색은 영어 제목이 대부분."""
    extra = {"가우시안 스플래팅": "Gaussian Splatting", "AI 3D": "AI 3D model", "포토그래메트리": "Photogrammetry"}
    if tool in extra:
        return extra[tool]
    for canon, (_rx, ko) in core.GLOSSARY.items():
        if ko and ko.replace(" ", "") == tool.replace(" ", ""):
            return canon
    return tool


def make_guide(tool: str, group: str, name: str, title_ko: str, url: str | None) -> dict | None:
    domain = next((d for d, cats in core.SEED_CATEGORIES.items() if any(tool in c for c in cats)), "3D DCC")
    videos = find_videos(f"{tool} {name} tutorial", f"{_tool_en(tool)} {name} tutorial", f"{name} tutorial")
    doc = doc_part(_doc_text(url, 60000), name, 6000)
    site = _site_context(f"{tool} {name} {title_ko}")
    prompt = (site + (
        f"Write a Korean beginner-to-intermediate reference guide for: {tool} — {name}.\n"
        + (f"Official documentation text (ground truth, prefer it):\n{doc}\n" if doc else
           "No documentation text available: use only well-established, version-independent facts; omit anything unsure.\n")
        + shortcut_ref(tool)
        + "Readers are Korean 3D artists who prefer visuals; keep text short and practical. Keep official English "
          "names for tools, menus and parameters (e.g. Modifier List, Segments, Angle).\nReturn JSON:\n"
          ' "summary": 1-2 sentences — what it does,\n'
          ' "when": 3 bullet strings — when to use it,\n'
          ' "steps": 4-7 short step strings — how to apply it from scratch (menu path / shortcut included),\n'
          ' "params": up to 6 {"name": English UI name, "desc": Korean one-line effect},\n'
          ' "examples": 2-3 {"title": Korean, "steps": 2-4 short strings} — concrete use cases (e.g. bending a pipe),\n'
          ' "mistakes": 2-3 strings, each "common mistake → how to fix",\n'
          ' "related": up to 4 related features (English names)'
    ))
    try:
        out = core._parse_json(core.llm(prompt, system="You are a senior 3D instructor writing concise Korean docs."
                                        + core.playbook("common", "guide_writer", limit=6000) + core.playbook("seo_writing", "humanize_ko", limit=7000),
                                        max_tokens=1600, json_mode=True))
    except core.LLMBudgetExceeded:
        raise
    except Exception as e:
        core.log.warning("가이드 생성 실패 %s %s: %s", tool, name, e)
        return None
    if not isinstance(out, dict) or not out.get("steps"):
        return None
    fx = core.fix_terms

    def lst(key, n):
        return [fx(_text(x)) for x in (out.get(key) or []) if x][:n]

    return {
        "id": slug(tool, name), "tool": tool, "domain": domain, "group": group, "name": name,
        "title": fx(title_ko), "summary": fx(str(out.get("summary", ""))), "when": lst("when", 4),
        "steps": lst("steps", 8),
        "params": [{"name": str(p.get("name", ""))[:40], "desc": fx(str(p.get("desc", "")))[:160]}
                   for p in (out.get("params") or []) if isinstance(p, dict) and p.get("name")][:6],
        "examples": [{"title": fx(str(x.get("title", ""))), "steps": [fx(str(s)) for s in (x.get("steps") or [])][:5]}
                     for x in (out.get("examples") or []) if isinstance(x, dict) and x.get("title")][:3],
        "mistakes": lst("mistakes", 3), "related": [str(x)[:40] for x in (out.get("related") or [])][:4],
        "videos": videos, "doc": doc_link(tool, name, url), "grounded": bool(doc),
        "images": doc_images(url), "menu_path": menu_path(lst("steps", 8), name),
        "at": datetime.now(timezone.utc).isoformat(),
    }


VAGUE_TOOLS = ("AI 3D", "가우시안 스플래팅", "Photoshop")  # 실제 툴이 아닌 분야 이름·제거된 Photoshop 3D — 지어낸 메뉴가 나와 숨김 (2026-12-11~12)
AI_BRIDGE = "AI 결과물 다듬기"  # AI 3D → DCC 를 잇는 가이드 묶음


def extra_topics() -> list[tuple]:
    """AI 관리자가 제안·수락된 주제 (strategy.json guide_topics)."""
    # 도구가 'AI 3D' 인 주제는 받지 않음: 실제 툴이 없어 '있지도 않은 AI 패널'을 지어낸 가이드 88개가 나왔음 (2026-12-11 숨김)
    # → AI 3D 주제는 실제 도구 이름(Blender·Tripo·Nerfstudio 등)을 tool 로 써야 함
    return [tuple(t) for t in core.load_strategy().get("guide_topics", [])
            if isinstance(t, list) and len(t) == 5 and t[0] not in VAGUE_TOOLS]


def topic_key(tool: str, name: str) -> tuple[str, str]:
    """이름 표기만 다른 같은 기능인지 비교하는 열쇠 — 'V-Ray Light Mtl' = 'VRayLightMtl', 'ProOptimizer modifier' = 'ProOptimizer'.
    map 은 남김(Noise modifier ≠ Noise map). 12/23: 표기만 바꾼 중복 가이드가 V-Ray 에만 20개 넘게 쌓였음."""
    s = re.sub(r"(?i)v-?ray|" + re.escape(tool), " ", name)
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", s).lower()
    alias = {"mtl": "material", "tex": "texture", "mod": ""}
    ws = [alias.get(w, w) for w in re.findall(r"[a-z0-9.]+|[가-힣]+", s)]
    ws = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in ws if w not in ("", "modifier", "basics", "the")]
    return tool, "".join(ws) or name.lower()


def pending() -> list[tuple]:
    have = {p.stem for p in GUIDE_DIR.glob("*.json")} if GUIDE_DIR.exists() else set()
    made = load_all()
    redo = {g["id"] for g in made if g.get("qa_redo") and not g.get("merged_into")}
    have -= redo  # QA 가 6점 미만 → 다시 만들기
    failed = core.load_strategy().get("guide_failed") or {}
    # 두 번 만들어 봐도 품질 미달(근거 문서·영상 없음 등)인 주제는 빼기 — 큐 맨 앞에 남아 매 실행 AI 를 쓰고 가이드는 0개였음 (2026-11-24)
    todo = [t for t in CATALOG + extra_topics() if slug(t[0], t[2]) not in have and failed.get(slug(t[0], t[2]), 0) < 2]
    keys = {topic_key(g.get("tool", ""), g.get("name", "")) for g in made if g.get("id") not in redo}
    todo = [t for t in todo if topic_key(t[0], t[2]) not in keys]  # 표기만 다른 같은 기능은 새로 만들지 않음
    # 도구별로 번갈아 (한 도구만 몰아서 쓰지 않게) — 도구 안에서는 목록 순서 유지
    by_tool: dict[str, list] = {}
    for t in todo:
        by_tool.setdefault(t[0], []).append(t)
    out = []
    # 운영자가 요청한 도구(FIRST)는 남은 주제를 먼저 모두 — 번갈아 돌리면 10번에 1번꼴이라 몇 주가 걸림
    for t in guide_catalog.FIRST:
        out += by_tool.pop(t, [])
    while any(by_tool.values()):
        for q in by_tool.values():
            if q:
                out.append(q.pop(0))
    out.sort(key=lambda t: (t[1] != AI_BRIDGE, t[0] != "AI 3D"))  # AI 3D 중심 운영: 다듬기 → 실제 AI 3D 도구 주제를 먼저
    return out


GUIDES_DAILY_MAX = 60  # 기초 가이드 우선 (운영자 요청) — 품질 검사 통과분만, 하루 상한으로 몰아치기 방지


def _norm(t: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", t.lower())


def passes_quality(g: dict) -> bool:
    """얇은 가이드는 올리지 않음: 따라하기 4단계 이상 + 옵션 설명 2개 이상 + (공식 문서 근거 또는 영상)."""
    return len(g.get("steps") or []) >= 4 and len(g.get("params") or []) >= 2 and bool(g.get("grounded") or g.get("videos"))


def refill_topics(min_left: int = 30, tools_n: int = 5, per_tool: int = 8) -> int:
    """남은 주제가 min_left 개 미만이면 하루 한 번, 가이드가 적은 도구부터 공식 기능 이름을 AI 로 받아 주제 보충.
    (전에는 관리자 제안 → 수락을 거쳐 3개씩만 늘어 주제가 바닥남, 2026-11-16) 추가한 개수를 돌려준다."""
    if len(pending()) >= min_left:
        return 0
    strategy = core.load_strategy()
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if strategy.get("guide_refill_day") == today:
        return 0
    last_try = strategy.get("guide_refill_try") or ""
    if last_try and (datetime.now(timezone.utc) - datetime.fromisoformat(last_try)).total_seconds() < 3 * 3600:
        return 0  # 실패했으면 3시간 뒤 다시
    from collections import Counter
    made = load_all()
    cnt = Counter(g.get("tool") for g in made)
    # 목록(CATALOG)에 없지만 가이드가 1~2개뿐인 도구(V-Ray·Photoshop 등)도 포함 — 적은 도구부터
    cands = ({t[0] for t in CATALOG} | set(cnt)) - {"기타 DCC", None, ""}
    tools = sorted(cands, key=lambda t: cnt.get(t, 0))[:tools_n]
    keys = {topic_key(t[0], t[2]) for t in CATALOG + extra_topics()} | {topic_key(g.get("tool", ""), g.get("name", "")) for g in made}
    known = {(t[0], t[2].lower()) for t in CATALOG + extra_topics()} | {(g.get("tool"), str(g.get("name", "")).lower()) for g in made}
    topics = strategy.setdefault("guide_topics", [])
    added = 0
    for tool in tools:
        have = sorted(n for (tl, n) in known if tl == tool)[:150]
        prompt = (f"Tool: {tool}. Already covered features (do not repeat): {', '.join(have)}. "
                  f"List {per_tool} more REAL features/commands/workflows of {tool} that exist in the official documentation "
                  "and that a beginner-to-intermediate Korean 3D artist would search for. No invented names, no plugins. "
                  'Return JSON: {"topics":[{"group":"한국어 분류","name":"Official English name","title_ko":"Name — 한국어 한 줄 설명"}]}')
        try:
            out = core._parse_json(core.llm(prompt, system="You are a senior 3D instructor. Output JSON only.",
                                            max_tokens=900, json_mode=True)) or {}
        except core.LLMBudgetExceeded as e:
            strategy["guide_refill_note"] = f"AI 한도: {str(e)[:120]}"
            break
        except Exception as e:  # 한 도구의 응답 형식 오류(예: V-Ray 'Extra data')로 나머지 도구까지 멈추지 않게
            core.log.info("가이드 주제 보충 실패(%s): %s", tool, e)
            strategy["guide_refill_note"] = f"{tool}: {str(e)[:160]}"
            continue
        for x in (out.get("topics") or [])[:per_tool]:
            if not isinstance(x, dict):
                continue
            g, n, t = (str(x.get(k, "")).strip()[:60] for k in ("group", "name", "title_ko"))
            if not (g and n and t) or (tool, n.lower()) in known or topic_key(tool, n) in keys:
                continue
            keys.add(topic_key(tool, n))
            known.add((tool, n.lower()))
            topics.append([tool, g, n, t, None])
            added += 1
    strategy["guide_refill_try"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if added:
        strategy["guide_refill_day"] = today  # 성공한 날만 '오늘 끝' — 실패·0개면 3시간 뒤 다시
        strategy.pop("guide_refill_note", None)
    elif "guide_refill_note" not in strategy:
        strategy["guide_refill_note"] = "AI 응답에서 새 주제를 찾지 못함 (형식·중복)"
    core._save_json(core.STRATEGY_PATH, strategy)
    core.log.info("가이드 주제 자동 보충: %d개 (%s)", added, ", ".join(tools))
    return added


def write_guides(max_new: int = 4, gate: bool = True) -> list[str]:
    """아직 없는 주제를 생성. AI 할당 비중(guides 0.5)에 맞춰 기본 생성량 확대."""
    try:  # 주제 보충은 '오늘 만들 몫이 0' 이어도 먼저 — 남은 주제가 없으면 배분이 0이 되어 영영 보충이 안 되던 문제 (11/17)
        refill_topics()
    except Exception as e:
        core.log.info("가이드 주제 보충 건너뜀: %s", e)
    budget = int(core.load_config().get("llm_daily_budget", 500))
    if max_new <= 0 or (gate and core.llm_budget_left() < budget * 0.3):
        return []
    # AI 할당 비중 0.5 반영하여 하루 충분한 가이드 제작 허용
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    made_today = sum(1 for g in load_all() if (g.get("at") or "").startswith(today))
    max_new = min(max_new, max(0, int(core.load_config().get("guides_daily_max", GUIDES_DAILY_MAX)) - made_today))
    done = []
    have_titles = {(x.get("tool"), _norm(x.get("title", ""))) for x in load_all() if not x.get("qa_redo")}
    for t in pending()[:max_new]:
        if (t[0], _norm(t[3])) in have_titles:  # 같은 도구에 같은 제목의 가이드가 이미 있으면 만들지 않음 (중복 문서)
            continue
        try:
            g = make_guide(*t)
        except core.LLMBudgetExceeded:
            break
        if not g or not passes_quality(g):
            core.log.info("가이드 품질 미달로 저장 안 함: %s", t[3])
            st = core.load_strategy()
            fails = st.setdefault("guide_failed", {})
            fails[slug(t[0], t[2])] = fails.get(slug(t[0], t[2]), 0) + 1
            core._save_json(core.STRATEGY_PATH, st)
            continue
        if g:
            core._save_json(GUIDE_DIR / f"{g['id']}.json", g)
            done.append(g["title"])
    return done


def load_all() -> list[dict]:
    if not GUIDE_DIR.exists():
        return []
    gs = [core._load_json(f, None) for f in GUIDE_DIR.glob("*.json")]
    order = {slug(t[0], t[2]): i for i, t in enumerate(CATALOG)}
    for g in gs:
        if isinstance(g, dict):
            for k in ("when", "steps", "mistakes"):
                g[k] = [_text(x) for x in g.get(k) or []]
    return sorted([g for g in gs if isinstance(g, dict) and g.get("steps")],
                  key=lambda g: (g["tool"], order.get(g["id"], 999)))


if __name__ == "__main__":  # 수동 생성: python guides.py 3
    import sys
    print(json.dumps(write_guides(int(sys.argv[1]) if len(sys.argv) > 1 else 2), ensure_ascii=False))


def backfill_visuals(force: bool = False) -> int:
    """이미 만든 가이드에 문서 이미지·메뉴 경로 도식을 채움 (AI 호출 없음)."""
    done = 0
    for f in sorted(GUIDE_DIR.glob("*.json")) if GUIDE_DIR.exists() else []:
        g = core._load_json(f, {})
        if not g or (not force and "images" in g and "menu_path" in g):
            continue
        g["images"] = doc_images(g.get("doc"))
        g["menu_path"] = menu_path(g.get("steps", []), g.get("name", ""))
        core._save_json(f, g)
        done += 1
    return done



def _doc_url(g: dict) -> str | None:
    d = g.get("doc")  # 가이드의 doc 은 주소 문자열 — 전엔 dict 로만 읽어 보강이 원문을 한 번도 못 봤음 (2026-12-13)
    u = d.get("url") if isinstance(d, dict) else d
    return u if isinstance(u, str) and u.startswith("http") else None


# 한국어 자료가 거의 없어 검색 1등을 노릴 만한 도구 — 출처 확인(=색인 허용)을 먼저 (12/21)
NICHE_TOOLS = {"Pixyz Studio", "NVIDIA Omniverse", "가우시안 스플래팅", "AI 3D", "3D 자동화 공정"}


def improve_order() -> list[dict]:
    """보강 순서: 실제로 본 가이드(조회수) → 검색 노출된 가이드 → 오래된 것. 이미 보강한 것은 30일 뒤 다시."""
    perf = core._load_json(core.ROOT / "memory" / "performance.json", {})
    views = ((perf.get("pages") or {}).get("learn") or {})
    sc = core._load_json(core.ROOT / "memory" / "search_console.json", {})
    seen = {str(r.get("key", "")) for r in sc.get("pages") or []}
    cut = (datetime.now(timezone.utc) - timedelta(days=30)).isoformat()
    cur = core.curation_state()
    searched_cut = "2026-12-20T12"  # 검색어 반영(제목·2페이지 보강)을 넣은 시각 — 그 전에 보강된 검색 노출 가이드는 30일을 기다리지 않고 한 번 더
    gs = [g for g in load_all() if ((g.get("improved_at") or "") < cut or (not g.get("doc_verdict") and _doc_url(g))
                                    or ((g.get("improved_at") or "") < searched_cut and gsc.queries_for(f"/learn/{g['id']}/"))
                                    or ("answers" not in g and _doc_url(g) and gsc.near_queries(f"/learn/{g['id']}/")))  # 첫 페이지 끝: 검색 질문에 바로 답하기 (12/23)
          and cur.get("learn:" + g["id"]) != "hide"]  # 원문 없이 보강만 됐던 것도 한 번은 대조

    def score(g):  # 2026-12-13: 원문 대조 안 된 것(공식 문서 주소 있는 것) 먼저 — 확인되면 검색 색인 대상이 됨
        v = int((views.get(g["id"]) or {}).get("views", 0)) if isinstance(views.get(g["id"]), dict) else 0
        return (not gsc.near_queries(f"/learn/{g['id']}/"), not gsc.queries_for(f"/learn/{g['id']}/"), bool(g.get("checked_at")), g.get("tool") not in NICHE_TOOLS, not _doc_url(g), -v, not any(g["id"] in u for u in seen), g.get("at", ""))
    return sorted(gs, key=score)


TITLE_CHECK = ("Korean page title for a 3D tool guide. Old: {old!r}. New: {new!r}. Search words: {qs}.\n"
               "Reply JSON {{\"ok\": true|false, \"why\": short Korean}}. ok=false if the new title renames the feature into a different one, "
               "repeats a word, writes official names in wrong/lowercase capitalization (blender, fbx), drops the tool or feature name, "
               "reads as awkward search-keyword stuffing, or is clickbait. Otherwise ok=true.")


CASE_WORDS = {"blender", "maya", "zbrush", "houdini", "unity", "unreal", "fbx", "gltf", "obj", "usd", "modifier", "node", "pixyz", "v-ray"}


def bad_case(old: str, new: str) -> bool:
    """공식명 소문자 표기(blender, Mirror modifier) — 검수 AI가 놓쳐서 코드로 거름 (12/22).
    옛 제목에 대문자로 있던 영어 단어를 소문자로 바꿨거나, 공식명 목록 단어가 소문자로 시작하면 True."""
    olds = {w for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*", old)}
    for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*", new):
        if w.islower() and (w.lower() in CASE_WORDS or any(o.lower() == w and o != w for o in olds)):
            return True
    return False


def title_ok(old: str, new: str, qs) -> bool:
    """AI가 바꾼 제목을 다른 호출로 검수. 판단 실패(호출 오류)면 바꾸지 않는 쪽(False)."""
    if re.search(r"\b(\w{3,})\b.*\b\1\b", new, re.I):  # 같은 단어 반복은 AI 없이 바로 거름
        return False
    if bad_case(old, new):
        return False
    try:
        out = core._parse_json(core.llm(TITLE_CHECK.format(old=old, new=new, qs=qs), max_tokens=120, json_mode=True))
    except Exception as e:  # noqa: BLE001 — 예산 초과 포함
        core.log.info("제목 검수 실패: %s", e)
        return False
    return isinstance(out, dict) and out.get("ok") is True


def review_titles(max_n: int = 40) -> int:
    """이미 바뀐 제목(title_old 있음, 검수 전)을 검수해 어색하면 원래 제목으로 되돌림. 되돌린 수."""
    back = 0
    for g in [g for g in load_all() if g.get("title_old") and not g.get("title_checked")][:max_n]:
        if not core.background_ok(2):
            break
        new = dict(g, title_checked=True)
        if not title_ok(g["title_old"], g["title"], gsc.queries_for(f"/learn/{g['id']}/")):
            new["title"] = new.pop("title_old")
            new.pop("title_at", None)
            back += 1
        core._save_json(GUIDE_DIR / f"{g['id']}.json", new)
    return back


_CODE = re.compile(r"\bpxr\b|\bimport\b|\bPython API\b|\w+\(\)|\w+::\w+|\.ini\b|Usd\w*\.\w+|omni\.\w+")


def drifted(old: list, new: list) -> bool:
    """보강이 다른 글로 바꿔 놓았는지: 단계의 낱말이 거의 안 겹치거나, 메뉴로 하던 글이 코드 글이 됨.
    12/27: 문서에 맞추다 '텍스처 가져오기'가 설정 파일 수정으로, '뷰포트 이동'이 NavMesh 로 바뀐 글이 416개 중 54개.
    shortcut: 낱말 겹침만 봄 — 같은 낱말로 핵심 단계만 빠진 것은 못 잡음, 표본에서 또 나오면 AI 비교를 추가."""
    words = lambda xs: set(re.findall(r"[a-z][a-z0-9.]+|[가-힣]{2,}", " ".join(map(str, xs)).lower()))
    a, b = words(old), words(new)
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) < 0.25 or bool(_CODE.search(" ".join(map(str, new)))) and not _CODE.search(" ".join(map(str, old)))


def improve(max_n: int = 4) -> list[str]:
    """이미 있는 가이드를 더 좋게 (애드센스 '가치 낮은 콘텐츠' 대응 — 새로 만들기보다 보강, 2026-12-01).
    예시·자주 하는 실수(→ 검색 결과 FAQ)·쓰는 때를 채우고, 단계에 틀린 메뉴 이름이 있으면 고침. 바뀐 칸만 덮어씀."""
    if not core.background_ok(max_n + 2):
        return []
    done = []
    calls = skipped = 0
    for g in improve_order():
        if calls >= max_n or skipped >= max_n * 4:
            break
        qs = gsc.queries_for(f"/learn/{g['id']}/")  # 실제로 이 가이드가 노출된 검색어 (2026-12-20)
        near = gsc.near_queries(f"/learn/{g['id']}/")  # 검색 2페이지 근처 검색어 — 본문이 이 질문에 답하게
        doc = doc_part(_doc_text(_doc_url(g), 60000), g["name"])
        doc = doc if len(doc.strip()) >= 400 else ""  # 검색 주소·JS 페이지는 빈 글(공백 1자) — 그걸 문서로 넘겨 AI가 문서 없이 '확인'을 줬음 (12/14)
        if not doc and not qs and not near:
            # 12/22: 하루 보강 200개 중 164개가 문서 못 읽음(Maya·ZBrush JS 매뉴얼) — 색인 허용을 못 얻는 호출이라 AI 안 부름.
            # 문서 주소는 주 1회 docmap 이 다시 찾음. 30일 뒤 다시 차례.
            core._save_json(GUIDE_DIR / f"{g['id']}.json", {**g, "doc_verdict": "no_doc",
                            "improved_at": datetime.now(timezone.utc).isoformat(), "improve_note": "문서 못 읽음 — AI 안 씀"})
            skipped += 1
            continue
        calls += 1
        prompt = (
            f"Improve this Korean 3D tool guide for {g['tool']} — {g['name']}. Keep facts conservative; "
            + (f"official documentation (ground truth):\n{doc[:5000]}\n" if doc else "only well-established facts.\n")
            + shortcut_ref(g["tool"])
            + "Current guide JSON:\n" + json.dumps({k: g.get(k) for k in ("title", "summary", "when", "steps", "params",
                                                                            "examples", "mistakes")}, ensure_ascii=False)
            + "\nReturn JSON with only these keys, improved in natural Korean (keep English UI names):\n"
              ' "steps": 4-7 steps — fix any wrong menu path or shortcut. One sequence a beginner follows from creating it to seeing the result: '
              'never drop the creation/start step, never list alternative ways to open the same thing as successive steps. Keep the same task, the same beginner menu route and every part named in the title: if the documentation covers only one part (or shows Python/config files for a menu guide, or is a tutorial/another tool), keep the other steps as they are,\n'
              ' "examples": exactly 3 {"title","steps": 2-4 strings} concrete practical use cases,\n'
              ' "mistakes": 3-4 strings "common mistake → how to fix",\n'
              ' "when": 3 strings,\n'
              + (f' People reach this page by searching {near} but it ranks on page 2: make "when", "examples" and "mistakes" '
                 'directly answer what those searchers want (only facts you are sure of; never stuff keywords),\n' if near else "")
              + (f' "title": Korean page title, max 40 chars, that naturally uses the words people actually searched to find this page: {qs} '
                 '(keep the tool and feature name; no clickbait). Write official names with official capitalization '
                 '(Blender, Weighted Normal, FBX — never lowercase search-style like "blender poke face"), keep shortcuts as written '
                 '(Separate (P)), never repeat a word, and never rename the feature into a different one,\n' if qs else "")
            + (f' "answers": 2-4 {{"q","a"}} — direct answers to what people searched ({near}). q = a full natural Korean question ending with "?" (never the raw search words), each answering a different need; no trivia like how many panels there are, '
               'a = 1-3 Korean sentences giving the exact menu path or shortcut first. If the searchers want a different feature than this guide '
               '(e.g. "convert curve to mesh" on a node guide), answer that too — but only facts the documentation text above states; otherwise omit,\n'
               if near and doc and not g.get("answers") else "")
            + ' "summary": 90-150 Korean chars for search results — what it does + when to use it, tool and feature names included,\n'
              ' "checked": short Korean note of what you corrected (or "확인함 — 수정 없음"),\n'
              ' "verdict": "ok" ONLY if the documentation text above itself names this feature and its menu/command names, and every step (after your fixes) agrees with it — general knowledge does not count, '
              '"not_found" if the documentation does not mention this feature, contradicts it, or covers a different mode/feature than the current guide '
              '(e.g. Sculpt Mode page for an Edit Mode guide) — never rewrite the guide to match such a page, "no_doc" if no documentation was given')
        try:
            out = core._parse_json(core.llm(prompt, system="You are a meticulous senior 3D instructor and editor."
                                            + core.playbook("seo_writing", "humanize_ko", limit=7000),
                                            max_tokens=2400, json_mode=True))
        except core.LLMBudgetExceeded:
            break
        except Exception as e:  # noqa: BLE001
            core.log.info("가이드 보강 실패 %s: %s", g["id"], e)
            continue
        if not isinstance(out, dict):
            continue
        need = {"verdict"} | ({"answers"} if near and doc and not g.get("answers") else set())
        if need - out.keys() and not g.get("improve_miss"):  # 예비 AI 가 칸을 빼먹은 답 — '완료'로 저장하지 않고 한 번만 다시 (12/23 표본 4개 중 1개)
            core._save_json(GUIDE_DIR / f"{g['id']}.json", {**g, "improve_miss": True})
            continue
        fx = core.fix_terms
        new = {k: v for k, v in g.items() if k != "improve_miss"}
        st = [fx(_text(x)) for x in (out.get("steps") or []) if x]
        if 4 <= len(st) <= 8:
            new["steps"] = st
        ex = [{"title": fx(str(x.get("title", ""))), "steps": [fx(str(t)) for t in (x.get("steps") or [])][:5]}
              for x in (out.get("examples") or []) if isinstance(x, dict) and x.get("title")]
        if len(ex) >= len(g.get("examples") or []):
            new["examples"] = ex[:3]
        mi = [fx(_text(x)) for x in (out.get("mistakes") or []) if x and "→" in _text(x)]
        if len(mi) >= len(g.get("mistakes") or []):
            new["mistakes"] = mi[:4]
        if near and not g.get("answers"):  # 빈 목록도 저장 — 같은 가이드를 매번 다시 고르지 않게
            new["answers"] = [{"q": fx(str(x["q"])).strip(), "a": fx(str(x["a"])).strip()} for x in (out.get("answers") or [])
                              if doc and isinstance(x, dict) and re.search(r"[가-힣].*\?\s*$", str(x.get("q", ""))) and len(str(x.get("a", ""))) >= 20][:4]
        sm = fx(str(out.get("summary", ""))).strip()
        if 60 <= len(sm) <= 170:  # 검색 결과 설명 (SEO 규칙에 맞춰 다듬은 것)
            new["summary"] = sm
        ti = fx(str(out.get("title", ""))).strip()
        if qs and 8 <= len(ti) <= 60 and ti != g.get("title"):  # 검색어에 맞춘 제목 (노출은 되는데 클릭이 없던 페이지)
            new.setdefault("title_old", g.get("title"))  # 처음 제목·바꾼 때를 남김 — 클릭률 전후 비교·되돌리기용 (12/20)
            new["title_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            new["title"] = ti
            if not title_ok(g.get("title_old") or g.get("title", ""), ti, qs):  # 다른 AI 호출로 한 번 더 검수 — 표본 31% 어색(12/21)
                new["title"] = g.get("title")
                new.pop("title_at", None)
                if new.get("title_old") == new["title"]:
                    new.pop("title_old", None)
            new["title_checked"] = True
        wh = [fx(_text(x)) for x in (out.get("when") or []) if x]
        if len(wh) >= 2:
            new["when"] = wh[:4]
        new["improved_at"] = datetime.now(timezone.utc).isoformat()
        new["improve_note"] = str(out.get("checked", ""))[:200]
        verdict = str(out.get("verdict", "")).strip() if doc else "no_doc"
        if verdict == "ok" and drifted(g.get("steps") or [], new.get("steps") or []):
            verdict = "not_found"
        if verdict == "not_found":  # 엉뚱한 문서에 맞춰 쓴 글은 버림 — Edit Mode 대칭 글이 Sculpt Mode 글로 바뀌었음 (12/23)
            new = {**{k: v for k, v in g.items() if k != "improve_miss"}, "improved_at": new["improved_at"],
                   "improve_note": new["improve_note"], "answers": g.get("answers") or []}
        new["doc_verdict"] = verdict
        if verdict == "ok":  # 공식 문서로 확인됨 → 검색 색인 대상 (build_site.guide_indexed)
            new["checked_at"], new["checked_by"] = new["improved_at"], "ai-doc"
            new.pop("check_flag", None)
        elif verdict == "not_found":  # 자동 숨김은 안 함(문서 한 쪽만 봄) — 사람·관리자가 볼 목록
            new["check_flag"] = "공식 문서에서 확인 안 됨"
            if g.get("doc_pick_at") and g.get("doc_old"):  # AI 가 고른 문서가 틀렸던 것 — 엉뚱한 '공식 문서' 링크를 남기지 않음
                new["doc"] = new.pop("doc_old")
        # 품질 기준(옵션 2개+·근거) 미달이던 옛 가이드도 보강은 저장 — 전에는 저장을 안 해서 같은 가이드가 매번 맨 앞에서
        # AI 만 쓰고 끝났음(2026-12-05). 단계가 4개 미만으로 망가진 결과만 버리되, 그때도 표시해서 다음엔 건너뜀
        if len(new.get("steps") or []) >= 4:
            core._save_json(GUIDE_DIR / f"{g['id']}.json", new)
            done.append(g["title"])
        else:
            core._save_json(GUIDE_DIR / f"{g['id']}.json", {**g, "improved_at": new["improved_at"], "improve_note": "보강 실패 — 다음 차례에 다시",
                                                                "answers": g.get("answers") or []})
    return done
