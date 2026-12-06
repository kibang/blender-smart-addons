# -*- coding: utf-8 -*-
"""Smart Hint v1.2: '다음에 뭐 하지?' rule table (pure text, no bpy).

One rule per line:   triggers | title | parts | search keywords
  triggers  op:<idname>[:<enum value>]   after that operator finished (e.g. op:object.parent_set:ARMATURE_AUTO)
            op:<prefix>*                 any operator starting with prefix (op:mesh.primitive_*)
            mode:<context.mode>          right after switching to that mode (mode:POSE)
            sel:<object type>            right after making that kind of object active in Object Mode
  parts     KEY=idname{prop:value,...}: what to do   ;;   KEY: what to do   ;;   : what to do
            KEY is the Blender default. With an idname the user's real keymap wins (KI's own
            changes show up). Shown as "F2로 이름 바꾸기" (로/으로 picked from the key's last sound).
"""

RULES_SRC = r"""
## ---------------------------------------------------------------- 리깅 (아마추어·뼈)
op:object.armature_add | 아마추어 만들었으면 | Tab=object.mode_set{mode:EDIT,toggle:true}: Edit Mode로 들어가 뼈 뽑기 ;; Ctrl+Tab: Pose Mode에서 움직여 보기 ;; F2=wm.call_panel{name:TOPBAR_PT_name}: 이름 바꾸기 | 뼈 본 bone armature 리깅 rig 추가
op:armature.extrude_move op:armature.extrude_forked op:armature.extrude | 뼈 뽑았으면 | F2=wm.call_panel{name:TOPBAR_PT_name}: 이름 바꾸기 ;; Ctrl+P=armature.parent_set: 부모 지정 ;; Shift+D=armature.duplicate_move: 복사 | 본 bone 익스트루드 extrude 이어 붙이기
op:armature.bone_primitive_add | 뼈 추가했으면 | E=armature.extrude_move: 끝에서 이어 뽑기 ;; G: 자리 옮기기 ;; Ctrl+P=armature.parent_set: 부모 지정 | 본 bone 새 뼈
op:armature.parent_set | 부모 지정했으면 | Alt+P=armature.parent_clear: 부모 풀기 ;; Ctrl+Tab: Pose Mode에서 같이 움직이는지 보기 | 본 bone parent 페어런트 연결
op:armature.parent_clear | 부모 풀었으면 | Ctrl+P=armature.parent_set: 다른 뼈에 다시 붙이기 | 본 parent 해제
op:armature.duplicate_move | 뼈 복사했으면 | F2=wm.call_panel{name:TOPBAR_PT_name}: 새 이름 짓기 ;; Ctrl+P=armature.parent_set: 부모 다시 지정 | 본 복제 duplicate
op:armature.subdivide | 뼈 나눴으면 | F2=wm.call_panel{name:TOPBAR_PT_name}: 조각마다 이름 정리 ;; : 꼬리 쪽 뼈부터 순서대로 확인 | 본 분할 subdivide
op:armature.symmetrize | 반대쪽 뼈 만들었으면 | : 이름 끝 .L / .R이 맞는지 확인 ;; Ctrl+Tab: Pose Mode에서 좌우 함께 움직여 보기 | 대칭 미러 symmetrize 좌우
op:armature.autoside_names | 이름에 .L/.R 붙였으면 | : Armature > Symmetrize로 반대쪽 뼈 만들기 ;; Shift+Ctrl+M=armature.select_mirror: 반대쪽 뼈 고르기 | 이름 좌우 대칭
op:armature.calculate_roll op:armature.roll_clear | 뼈 롤(비틀림) 맞췄으면 | : 오버레이 > Axes를 켜서 축 방향 확인 ;; Ctrl+Tab: Pose Mode에서 돌려 보기 | roll 롤 비틀림 축
op:armature.switch_direction | 뼈 방향 뒤집었으면 | Ctrl+P=armature.parent_set: 부모 관계 다시 확인 | 방향 뒤집기 switch
op:armature.fill | 두 점 사이에 뼈 만들었으면 | F2=wm.call_panel{name:TOPBAR_PT_name}: 이름 바꾸기 ;; Ctrl+P=armature.parent_set: 부모 지정 | 채우기 fill 이어
op:armature.delete op:armature.dissolve | 뼈 지웠으면 | Ctrl+Z: 되돌리기 ;; : 끊긴 사슬은 Ctrl+P로 다시 잇기 | 삭제 delete 본
op:armature.separate | 뼈를 따로 떼어냈으면 | Tab: 나가서 새 아마추어 확인 ;; Ctrl+J=object.join: 다시 합치기 | 분리 separate
op:object.parent_set:ARMATURE_AUTO | 자동 웨이트로 묶었으면 | Ctrl+Tab: Pose Mode에서 뼈를 돌려 메시가 따라오는지 보기 ;; : 이상한 곳은 웨이트 페인트로 고치기 | 스키닝 skin 바인딩 automatic weights 웨이트 리깅
op:object.parent_set:ARMATURE_NAME op:object.parent_set:ARMATURE_ENVELOPE op:object.parent_set:ARMATURE | 아마추어에 묶었으면 | : Weight Paint Mode에서 뼈마다 영향 칠하기 ;; Ctrl+Tab: Pose Mode에서 움직여 보기 | 스키닝 바인딩 웨이트 envelope 빈 그룹
op:object.parent_set | 부모 지정했으면 | Alt+P=object.parent_clear: 부모 풀기 ;; : 부모를 움직여 자식이 따라오는지 확인 | parent 페어런트 연결 묶기
op:object.parent_clear | 부모 풀었으면 | Ctrl+P=object.parent_set: 다시 붙이기 ;; : 위치가 튀면 Clear and Keep Transformation으로 | parent 해제
mode:EDIT_ARMATURE | Armature Edit Mode | E=armature.extrude_move: 뼈 뽑기 ;; Shift+A=armature.bone_primitive_add: 새 뼈 추가 ;; Ctrl+P=armature.parent_set: 부모 지정 ;; F2=wm.call_panel{name:TOPBAR_PT_name}: 이름 바꾸기 | 아마추어 편집 본
mode:POSE | Pose Mode | R: 뼈 돌리기 ;; I=anim.keyframe_insert: 키프레임 넣기 ;; Alt+R=pose.rot_clear: 회전 되돌리기 ;; Shift+I=pose.ik_add: IK 걸기 | 포즈 pose 애니메이션 자세
mode:PAINT_WEIGHT | 웨이트 페인트 | : 뼈는 Ctrl+클릭으로 고르기 ;; F: 브러시 크기 바꾸기 ;; : 빨강 = 많이 따라 움직임, 파랑 = 안 움직임 | 웨이트 weight 가중치 스키닝 칠하기
op:pose.rot_clear op:pose.loc_clear op:pose.scale_clear op:pose.transforms_clear | 자세 되돌렸으면 | I=anim.keyframe_insert: 키프레임 넣기 ;; A: 전부 골라 한꺼번에 되돌리기 | 초기화 리셋 rest
op:pose.ik_add | IK 걸었으면 | : 컨스트레인트 탭에서 Chain Length(몇 개 뼈까지) 정하기 ;; : Pole Target으로 무릎·팔꿈치 방향 잡기 | ik 역운동학 컨스트레인트
op:pose.constraint_add op:pose.constraint_add_with_targets | 뼈 컨스트레인트 추가했으면 | : 본 컨스트레인트 탭에서 Target 고르기 ;; : Influence로 세기 조절 | 제약 constraint 본
op:pose.copy | 포즈 복사했으면 | Ctrl+V=pose.paste{flipped:false}: 붙이기 ;; Shift+Ctrl+V=pose.paste{flipped:true}: 좌우 뒤집어 붙이기 | 포즈 복사 paste 붙여넣기
op:pose.paste | 포즈 붙였으면 | I=anim.keyframe_insert: 키프레임 넣기 | 포즈 붙여넣기
op:pose.armature_apply | 지금 자세를 기본 자세로 바꿨으면 | : 메시의 Armature Modifier가 아직 맞는지 확인 | rest pose apply 기본 자세
op:object.vertex_group_assign | 버텍스 그룹에 넣었으면 | : 이름이 뼈 이름과 같으면 그 뼈가 움직임 ;; Ctrl+Tab: Pose Mode에서 확인 | 정점 그룹 vertex group 웨이트
op:object.vertex_group_add | 버텍스 그룹 만들었으면 | Tab: Edit Mode에서 점 고르고 Assign | 정점 그룹 vertex group
sel:ARMATURE | 아마추어를 골랐으면 | Tab: Armature Edit Mode 들어가기 ;; Ctrl+Tab: Pose Mode로 바꾸기 ;; : 메시 먼저, 아마추어 나중에 골라 Ctrl+P = 묶기 | 아마추어 뼈 본 선택

## ---------------------------------------------------------------- 모델링 (메시)
mode:EDIT_MESH | Edit Mode | 1: = 점 ;; 2: = 선 ;; 3: = 면 고르기 ;; E=mesh.extrude_region_move: 뽑기 ;; Ctrl+R=mesh.loopcut_slide: 칼집 ;; I=mesh.inset: 안쪽 면 | 메시 편집 버텍스 엣지 페이스
op:mesh.extrude_region_move op:mesh.extrude_context_move op:mesh.extrude_region_shrink_fatten op:mesh.extrude_faces_move | 면 뽑았으면 | S: 크기 조절 ;; I=mesh.inset: 안쪽 면 만들기 ;; Ctrl+R=mesh.loopcut_slide: 칼집 넣기 | 익스트루드 extrude 돌출 뽑기 면
op:mesh.extrude_vertices_move op:mesh.extrude_edges_move | 점·선 뽑았으면 | F=mesh.edge_face_add: 면 채우기 ;; G: 자리 다듬기 | 익스트루드 extrude 점 선
op:mesh.extrude_manifold | 안쪽으로 파냈으면 | Ctrl+B=mesh.bevel: 모서리 둥글게 ;; I=mesh.inset: 테두리 만들기 | 익스트루드 manifold 홈 구멍
op:mesh.loopcut_slide | 칼집 넣었으면 | G G: 선을 면 위로 밀기 ;; Ctrl+B=mesh.bevel: 모서리 둥글게 ;; F9=screen.redo_last: 개수 다시 정하기 | 루프컷 loop cut 칼집 분할
op:mesh.bevel | 모서리 깎았으면 | F9=screen.redo_last: 개수·모양 다시 조절 ;; : 서브디비전과 같이 쓰면 모서리가 단단해짐 | 베벨 bevel 둥글게 깎기 모서리
op:mesh.inset | 안쪽 면 만들었으면 | E=mesh.extrude_region_move: 뽑아서 홈·기둥 만들기 ;; : I를 두 번 누르면 면마다 따로 | 인셋 inset 안쪽
op:mesh.knife_tool | 칼로 잘랐으면 | J=mesh.vert_connect_path: 점 두 개 잇기 ;; : 끝난 뒤 Enter, 취소는 Esc | 나이프 knife 자르기
op:mesh.subdivide | 잘게 나눴으면 | F9=screen.redo_last: 나눌 개수 조절 ;; : 둥글게 하려면 Smoothness 올리기 | 분할 subdivide 나누기
op:mesh.remove_doubles | 겹친 점 정리했으면 | Shift+N=mesh.normals_make_consistent: 면 방향(노멀) 맞추기 | 중복 merge by distance 겹친 점 합치기
op:mesh.merge | 점 합쳤으면 | : M 메뉴로 다른 합치기 방식 고르기 ;; F=mesh.edge_face_add: 빈 곳 면 채우기 | 병합 merge 합치기 점
op:mesh.normals_make_consistent | 노멀 맞췄으면 | : 뷰포트 오버레이 > Face Orientation을 켜서 파란색인지 확인 | 노멀 normal 면 방향 뒤집힘
op:mesh.flip_normals | 면 방향 뒤집었으면 | : Face Orientation으로 바깥이 파란색인지 확인 | 노멀 뒤집기 flip
op:mesh.edge_face_add op:mesh.fill op:mesh.fill_grid | 면 채웠으면 | I=mesh.inset: 안쪽 면 만들기 ;; : 삼각형이 많으면 Alt+J로 사각형 만들기 | 채우기 fill 면 만들기 메우기
op:mesh.bridge_edge_loops | 두 테두리를 이었으면 | F9=screen.redo_last: 중간 칸 개수(Number of Cuts) 조절 | 브릿지 bridge 연결 잇기
op:mesh.spin op:mesh.screw | 돌려 만들었으면 | F9=screen.redo_last: 단계 수·각도 조절 ;; M: 겹친 점 합치기 | 스핀 spin 회전체
op:mesh.separate | 떼어냈으면 | Tab: 나가서 새 물체 확인 ;; Ctrl+J=object.join: 다시 합치기 | 분리 separate 떼기
op:mesh.delete op:mesh.dissolve_verts op:mesh.dissolve_edges op:mesh.dissolve_faces op:mesh.dissolve_mode | 지웠으면 | F=mesh.edge_face_add: 생긴 구멍 메우기 ;; Ctrl+Z: 되돌리기 | 삭제 delete 녹이기 dissolve
op:mesh.duplicate_move | 복사했으면 | P=mesh.separate: 따로 떼어 새 물체로 ;; : 그대로 같은 물체 안에 남겨도 돼 | 복제 duplicate 복사
op:mesh.rip_move | 찢었으면 | G: 벌어진 쪽 옮기기 ;; M: 다시 붙이기 | 찢기 rip 분리
op:mesh.mark_seam | 심(자르는 선) 표시했으면 | U: 펼치기(Unwrap) ;; : UV Editing 탭에서 펼친 모양 확인 | 심 seam uv 펼치기 자르는 선
op:mesh.mark_sharp | 날카로운 선 표시했으면 | : Shade Auto Smooth를 켜야 날카롭게 보여 | 샤프 sharp 각진
op:mesh.symmetrize | 반대쪽 맞췄으면 | : 계속 대칭으로 만들려면 Mirror Modifier | 대칭 symmetrize 미러
op:mesh.vert_connect_path | 점을 이었으면 | : 면이 두 개로 나뉨, 3으로 면 모드에서 확인 | 잇기 connect 연결
op:mesh.split | 떼어냈으면(같은 물체 안) | G: 떨어진 조각 옮기기 | split 분리
op:mesh.primitive_* | 물체 추가했으면 | F9=screen.redo_last: 크기·분할 다시 정하기 ;; Tab: Edit Mode로 모양 다듬기 | 추가 add 큐브 구 원통 primitive
op:mesh.shortest_path_pick | 최단 경로로 골랐으면 | : 심으로 쓰려면 Mark Seam ;; X: 지우기 | 경로 선택 path

## ---------------------------------------------------------------- 오브젝트
mode:OBJECT | Object Mode | Tab: Edit Mode 들어가기 ;; Shift+A: 물체 추가 ;; Ctrl+A: 크기·회전 적용 ;; Ctrl+J=object.join: 합치기 | 오브젝트 모드
op:object.duplicate_move op:object.duplicate_move_linked | 물체 복사했으면 | : 마우스로 놓고 클릭 ;; : Alt+D 복사는 모양을 같이 씀(하나 고치면 다 바뀜) | 복제 duplicate 복사 링크
op:object.join | 합쳤으면 | Tab: Edit Mode에서 한꺼번에 다듬기 ;; : 다시 나누려면 Edit Mode에서 P | 합치기 join 조인
op:object.transform_apply | 적용했으면 | N: 사이드바에서 Scale이 1인지 확인 ;; : 이제 베벨·Modifier가 고르게 먹어 | 적용 apply 스케일 회전
op:object.origin_set | 원점 옮겼으면 | : 이제 돌리기·크기가 새 원점 기준 ;; Shift+S: 커서 메뉴 열기 | 원점 origin 피벗 중심
op:object.shade_smooth op:object.shade_auto_smooth op:object.shade_smooth_by_angle | 부드럽게 보이게 했으면 | : 각진 곳이 뭉개지면 Shade Auto Smooth ;; : 모서리는 Edit Mode에서 Mark Sharp | 스무스 smooth 부드럽게 셰이딩
op:object.shade_flat | 각지게 보이게 했으면 | : 부드럽게 하려면 Shade Smooth | 플랫 flat 각진 셰이딩
op:object.delete | 지웠으면 | Ctrl+Z: 되돌리기 | 삭제 delete 지우기
op:object.hide_view_set | 숨겼으면 | Alt+H=object.hide_view_clear: 다시 보이기 | 숨기기 hide
op:object.hide_view_clear | 다시 보이게 했으면 | H: 고른 것 숨기기 ;; Shift+H: 고른 것만 남기기 | 보이기 unhide
op:object.move_to_collection op:object.link_to_collection | 컬렉션 옮겼으면 | : Outliner 체크로 컬렉션 끄고 켜기 | 컬렉션 collection 정리
op:object.convert | 변환했으면 | Tab: Edit Mode에서 확인 ;; : Modifier가 진짜 모양으로 바뀌었어 | 변환 convert 메시로
op:view3d.snap_cursor_to_selected op:view3d.snap_cursor_to_center | 3D 커서 옮겼으면 | Shift+A: 그 자리에 새 물체 ;; : Object > Set Origin > Origin to 3D Cursor | 커서 cursor 스냅
op:view3d.snap_selected_to_cursor | 커서로 옮겼으면 | Shift+S: 다른 맞추기 메뉴 | 스냅 snap 커서
op:object.text_add | 글자 넣었으면 | Tab: 글자 고치기 ;; : 데이터 탭 > Geometry > Extrude로 두께 | 텍스트 text 글자 폰트
op:curve.primitive_* op:object.curve_add | 커브 추가했으면 | Tab: 점 편집 ;; : 데이터 탭 > Bevel > Depth로 굵기 | 커브 curve 베지어 선
mode:EDIT_CURVE | 커브 편집 | E=curve.extrude_move: 점 이어 뽑기 ;; V: 핸들 종류 바꾸기 ;; Alt+S: 두께 바꾸기 | 커브 편집 점
op:curve.extrude_move | 커브 점 뽑았으면 | V: 핸들 종류 바꾸기 ;; Alt+C: 처음과 끝 잇기 | 커브 익스트루드
op:object.empty_add | 엠프티 넣었으면 | : 조종 손잡이로 쓰기 (다른 물체의 부모·타깃) | empty 엠프티 널
op:object.camera_add | 카메라 넣었으면 | Ctrl+Alt+숫자패드 0=view3d.camera_to_view: 지금 화면에 맞추기 ;; 숫자패드 0=view3d.view_camera: 카메라 시점 보기 | 카메라 camera
op:view3d.camera_to_view op:view3d.object_as_camera | 카메라 맞췄으면 | F12=render.render: 렌더 ;; : 카메라 뷰에서 N > View > Lock Camera to View로 화면처럼 움직이기 | 카메라 구도
sel:CAMERA | 카메라를 골랐으면 | 숫자패드 0=view3d.view_camera: 카메라 시점 보기 ;; F12=render.render: 렌더 | 카메라 선택
op:object.light_add | 조명 넣었으면 | : 데이터 탭에서 Power(W)로 밝기 ;; Z: 렌더 미리보기(Rendered) | 조명 라이트 light 빛
sel:LIGHT | 조명을 골랐으면 | : 데이터 탭에서 Power·Color 조절 ;; Z: 렌더 미리보기(Rendered) | 조명 라이트 선택
op:object.constraint_add op:object.constraint_add_with_targets | 컨스트레인트 추가했으면 | : 컨스트레인트 탭에서 Target 고르기 ;; : Influence로 세기 조절 | 제약 constraint 따라가기
op:object.track_set | 바라보게 했으면 | : 컨스트레인트 탭에서 위쪽 축(Up) 확인 | track 트랙 바라보기
op:object.make_links_data | 데이터 연결했으면 | : 이제 하나를 고치면 같이 바뀜 | 링크 link 연결

## ---------------------------------------------------------------- 모디파이어
op:object.modifier_add:MIRROR | 미러 넣었으면 | : Clipping을 켜서 가운데가 안 벌어지게 ;; : 반쪽만 편집하면 반대쪽은 자동 | 미러 mirror 대칭 거울 모디파이어
op:object.modifier_add:SUBSURF op:object.subdivision_set | 서브디비전 넣었으면 | Ctrl+R=mesh.loopcut_slide: 받침 선 넣어 모서리 살리기 ;; : Apply는 맨 마지막에 | 서브디비전 subdivision 부드럽게 subsurf
op:object.modifier_add:SOLIDIFY | 두께 넣었으면 | : Thickness로 두께, 반대쪽이면 음수 | 솔리디파이 solidify 두께
op:object.modifier_add:BEVEL | Bevel Modifier 넣었으면 | : Amount로 폭, Segments로 둥글기 ;; Ctrl+A=object.transform_apply: 크기 먼저 적용 | 베벨 bevel 모서리
op:object.modifier_add:ARRAY | 배열 넣었으면 | : Count로 개수, Relative Offset으로 간격 | 어레이 array 반복 배열
op:object.modifier_add:BOOLEAN | 불리언 넣었으면 | : Object에 자르는 물체 고르기 ;; H: 자르는 물체 숨기기 | 불리언 boolean 빼기 구멍
op:object.modifier_add:ARMATURE | Armature Modifier 넣었으면 | : Object에 아마추어 고르기 ;; : 메시에 뼈 이름과 같은 버텍스 그룹이 있어야 함 | 아마추어 모디파이어 뼈
op:object.modifier_add:NODES | 지오메트리 노드 넣었으면 | : Geometry Nodes 탭에서 New ;; Shift+A: 노드 추가 | 지오메트리 노드 geometry nodes
op:object.modifier_add:CLOTH | 천 시뮬레이션 넣었으면 | : 바닥에 Collision 넣기 ;; Space=screen.animation_play: 재생해서 보기 | 천 cloth 시뮬레이션 물리
op:object.modifier_add:DECIMATE | 면 줄이기 넣었으면 | : Ratio를 낮추면 면이 줄어 | 디시메이트 decimate 최적화
op:object.modifier_add:SHRINKWRAP | 달라붙게 했으면 | : Target에 붙을 물체 고르기 ;; : Offset으로 살짝 띄우기 | 슈링크랩 shrinkwrap 붙이기
op:object.modifier_add | Modifier 넣었으면 | : Modifier 위에 마우스 올리고 Ctrl+A = 적용 ;; : 위아래 순서가 결과를 바꿔 | 모디파이어 modifier 수정자
op:object.modifier_apply | Modifier 적용했으면 | Tab: 진짜 모양이 됐는지 Edit Mode에서 확인 | 적용 apply 모디파이어
op:object.voxel_remesh op:object.quadriflow_remesh | 리메시했으면 | : 스컬프트로 계속 다듬기 ;; Ctrl+R=object.voxel_remesh: 다시 리메시 | 리메시 remesh 스컬프트

## ---------------------------------------------------------------- 스컬프트·페인트
mode:SCULPT | Sculpt Mode | F: 브러시 크기 바꾸기 ;; Shift+F: 세기 바꾸기 ;; : Ctrl 누르고 칠하면 반대로 ;; Ctrl+R=object.voxel_remesh: 리메시(면 고르게) | 스컬프트 sculpt 조각
mode:PAINT_TEXTURE | 텍스처 페인트 | : 재질에 이미지 텍스처가 있어야 칠해져 ;; F: 브러시 크기 바꾸기 | 텍스처 페인트 칠하기
mode:PAINT_VERTEX | 버텍스 페인트 | F: 브러시 크기 바꾸기 ;; Shift+X=paint.sample_color: 화면 색 따기 | 버텍스 페인트 색
op:paint.weight_gradient op:paint.weight_set | 웨이트 바꿨으면 | Ctrl+Tab: Pose Mode에서 움직여 확인 | 웨이트 weight

## ---------------------------------------------------------------- UV
op:uv.unwrap op:uv.smart_project op:uv.cube_project op:uv.cylinder_project op:uv.sphere_project op:uv.project_from_view op:uv.lightmap_pack | UV 펼쳤으면 | : UV Editing 탭에서 펼친 모양 확인 ;; : 체커 이미지로 늘어난 곳 찾기 ;; : UV > Pack Islands로 정리 | 펼치기 unwrap uv 언랩
op:uv.pack_islands | UV 정리했으면 | : 이미지 텍스처를 연결해서 확인 | 팩 pack 정리 uv
op:uv.average_islands_scale | 조각 크기 맞췄으면 | : UV > Pack Islands로 빈틈 없이 정리 | uv 크기
op:uv.seams_from_islands op:uv.mark_seam | 심 표시했으면 | U: 다시 펼치기 | 심 seam uv
op:uv.stitch op:uv.weld | UV 붙였으면 | : UV > Pack Islands로 정리 | uv 붙이기 weld stitch

## ---------------------------------------------------------------- 재질·노드
op:material.new | 재질 만들었으면 | : Base Color로 색 ;; : Roughness로 광택 ;; Z: 재질 미리보기(Material Preview) | 재질 머티리얼 material 새로
op:object.material_slot_add | 재질 칸 추가했으면 | Tab: Edit Mode에서 면 고르고 Assign | 재질 슬롯 slot
op:object.material_slot_assign | 면에 재질 칠했으면 | Z: 재질 미리보기로 확인 | 재질 할당 assign
op:node.add_node:ShaderNodeTexImage | 이미지 텍스처 넣었으면 | : Open으로 사진 열기 ;; : Color → Base Color에 잇기 ;; : 노멀맵·러프니스는 Non-Color로 | 이미지 텍스처 image texture 사진
op:node.add_node:ShaderNodeNormalMap | 노멀 맵 넣었으면 | : 이미지 Color → Color, Normal → BSDF의 Normal에 잇기 ;; : 이미지는 Non-Color로 | 노멀맵 normal map
op:node.add_node:ShaderNodeMixShader | 셰이더 섞기 넣었으면 | : Fac으로 섞는 비율, 0=위 / 1=아래 | 믹스 셰이더 mix
op:node.add_node:ShaderNodeTexNoise op:node.add_node:ShaderNodeTexVoronoi | 무늬 텍스처 넣었으면 | : Scale로 무늬 크기 ;; : Color Ramp를 거치면 대비가 또렷해져 | 노이즈 noise 무늬 패턴
op:node.add_node:ShaderNodeValToRGB | 컬러 램프 넣었으면 | : 띠 아래 점을 끌어 대비 조절 ;; : 결과를 Base Color나 Roughness에 잇기 | 컬러램프 color ramp
op:node.add_node | 노드 넣었으면 | : 동그라미(소켓)끼리 끌어서 잇기 ;; M=node.mute_toggle: 잠깐 끄기 ;; Ctrl+G=node.group_make: 묶기 | 노드 node 추가
op:node.link op:node.link_make | 노드 이었으면 | : Ctrl+우클릭 끌기로 선 자르기 ;; : Shift+우클릭 끌기로 꺾는 점 넣기 | 노드 연결 link 잇기
op:node.links_cut | 선 잘랐으면 | J=node.link_make: 고른 노드 다시 잇기 | 노드 연결 끊기 cut
op:node.group_make | 노드 묶었으면 | Tab: 그룹 들어가기·나오기 ;; N: 사이드바에서 입구·출구 이름 정하기 | 노드 그룹 group
op:node.mute_toggle | 노드 껐으면 | M=node.mute_toggle: 다시 켜기 | 노드 뮤트 mute
op:node.delete_reconnect | 지우고 이었으면 | Ctrl+Z: 되돌리기 | 노드 삭제 연결
op:node.duplicate_move | 노드 복사했으면 | : 원래 노드와 따로 값 바꾸기 | 노드 복제
op:image.new | 새 이미지 만들었으면 | : 텍스처 페인트로 칠하기 ;; Shift+Alt+S=image.save_as: 꼭 저장 | 이미지 새로 image
op:image.open | 이미지 열었으면 | : 셰이더 에디터에서 Image Texture 노드로 연결 | 이미지 열기 image open
op:world.new | 월드 만들었으면 | : Color·Strength로 배경 밝기 ;; : HDRI는 Environment Texture 노드로 | 월드 world 배경 hdri

## ---------------------------------------------------------------- 애니메이션
op:anim.keyframe_insert op:anim.keyframe_insert_menu op:anim.keyframe_insert_by_name op:anim.keyframe_insert_button | 키프레임 넣었으면 | ←/→: 프레임 옮기고 자세를 바꾼 뒤 I 한 번 더 ;; Space=screen.animation_play: 재생해 보기 | 키프레임 keyframe 애니메이션 키
op:anim.keyframe_delete op:anim.keyframe_delete_v3d op:anim.keyframe_delete_button | 키프레임 지웠으면 | I=anim.keyframe_insert: 다시 넣기 | 키프레임 삭제
op:anim.keyframe_clear_v3d op:anim.keyframe_clear_button | 키프레임 모두 지웠으면 | Ctrl+Z: 되돌리기 | 키프레임 삭제 clear
op:graph.interpolation_type op:action.interpolation_type | 보간 바꿨으면 | Ctrl+E=graph.easing_type: 가속·감속(이징) 바꾸기 ;; Space=screen.animation_play: 재생해서 보기 | 보간 interpolation 베지어 선형
op:graph.easing_type | 이징 바꿨으면 | Space=screen.animation_play: 재생해서 보기 | 이징 easing 감속 가속
op:graph.handle_type op:action.handle_type | 핸들 바꿨으면 | : 곡선 핸들을 끌어 속도 다듬기 | 핸들 handle 그래프
op:action.duplicate_move op:graph.duplicate_move | 키 복사했으면 | : 놓을 프레임에서 클릭 | 키 복제
op:marker.add | 마커 넣었으면 | F2: 이름 짓기 ;; Ctrl+B=marker.camera_bind: 카메라 바꾸는 지점으로 쓰기 | 마커 marker 표시
op:object.paths_calculate | 모션 경로 그렸으면 | : 경로를 보며 움직임 다듬기 ;; : Update Paths로 새로 그리기 | 모션 패스 경로 motion path
op:nla.bake op:object.bake_action | 애니메이션 굽기 했으면 | : 액션 에디터에서 새 키 확인 | 베이크 bake 굽기

## ---------------------------------------------------------------- 물리
op:rigidbody.object_add op:rigidbody.objects_add | 강체 넣었으면 | : 바닥은 Type을 Passive로 ;; Space=screen.animation_play: 재생해서 떨어지는지 보기 | 강체 rigid body 물리 떨어지기
op:object.particle_system_add | 파티클 넣었으면 | : Hair로 털·풀 ;; : Render As로 뿌릴 물체 고르기 | 파티클 particle 털 hair
op:object.quick_smoke op:object.quick_liquid op:object.quick_fur op:object.quick_explode | 빠른 효과 넣었으면 | Space=screen.animation_play: 재생해서 보기 | 연기 smoke 액체 털 폭발 효과

## ---------------------------------------------------------------- 렌더·저장
op:render.render | 렌더 끝났으면 | Shift+Alt+S=image.save_as: 그림 저장 ;; F11=render.view_show: 렌더 창 다시 보기 | 렌더 render 저장 이미지
op:render.opengl | 뷰포트 렌더 했으면 | Shift+Alt+S=image.save_as: 그림 저장 | 뷰포트 렌더 viewport
op:image.save_as op:image.save | 이미지 저장했으면 | : 애니메이션은 Output 탭에서 폴더 정하고 Ctrl+F12 | 저장 save 이미지
op:wm.save_mainfile op:wm.save_as_mainfile | 파일 저장했으면 | Ctrl+S=wm.save_mainfile: 자주 저장 ;; : 이미지까지 담으려면 File > External Data > Pack Resources | 저장 save 파일 블렌드
op:screen.screen_full_area | 화면 칸 키웠으면 | Ctrl+Space=screen.screen_full_area: 원래대로 | 최대화 전체 화면
"""

# v1.4.0: the same rules in English (same triggers, keys and operators; only the text differs).
RULES_SRC_EN = r"""
## ---------------------------------------------------------------- 리깅 (아마추어·뼈)
op:object.armature_add | Added an armature | Tab=object.mode_set{mode:EDIT,toggle:true}: enter Edit Mode and extrude bones ;; Ctrl+Tab: try moving it in Pose Mode ;; F2=wm.call_panel{name:TOPBAR_PT_name}: rename | 뼈 본 bone armature 리깅 rig 추가
op:armature.extrude_move op:armature.extrude_forked op:armature.extrude | Extruded a bone | F2=wm.call_panel{name:TOPBAR_PT_name}: rename ;; Ctrl+P=armature.parent_set: set parent ;; Shift+D=armature.duplicate_move: duplicate | 본 bone 익스트루드 extrude 이어 붙이기
op:armature.bone_primitive_add | Added a bone | E=armature.extrude_move: extrude from the tip ;; G: move it ;; Ctrl+P=armature.parent_set: set parent | 본 bone 새 뼈
op:armature.parent_set | Set a parent | Alt+P=armature.parent_clear: clear parent ;; Ctrl+Tab: check in Pose Mode that they move together | 본 bone parent 페어런트 연결
op:armature.parent_clear | Cleared a parent | Ctrl+P=armature.parent_set: attach to another bone | 본 parent 해제
op:armature.duplicate_move | Duplicated a bone | F2=wm.call_panel{name:TOPBAR_PT_name}: give it a new name ;; Ctrl+P=armature.parent_set: set the parent again | 본 복제 duplicate
op:armature.subdivide | Subdivided a bone | F2=wm.call_panel{name:TOPBAR_PT_name}: tidy up each segment's name ;; : check bones in order from the tail | 본 분할 subdivide
op:armature.symmetrize | Made the mirrored bones | : check the names end in .L / .R ;; Ctrl+Tab: move both sides together in Pose Mode | 대칭 미러 symmetrize 좌우
op:armature.autoside_names | Added .L/.R to names | : make the mirrored bones with Armature > Symmetrize ;; Shift+Ctrl+M=armature.select_mirror: select the mirrored bone | 이름 좌우 대칭
op:armature.calculate_roll op:armature.roll_clear | Fixed bone roll (twist) | : turn on Overlay > Axes to check axis directions ;; Ctrl+Tab: try rotating it in Pose Mode | roll 롤 비틀림 축
op:armature.switch_direction | Flipped bone direction | Ctrl+P=armature.parent_set: recheck the parent relations | 방향 뒤집기 switch
op:armature.fill | Made a bone between two points | F2=wm.call_panel{name:TOPBAR_PT_name}: rename ;; Ctrl+P=armature.parent_set: set parent | 채우기 fill 이어
op:armature.delete op:armature.dissolve | Deleted a bone | Ctrl+Z: undo ;; : reconnect broken chains with Ctrl+P | 삭제 delete 본
op:armature.separate | Separated bones | Tab: exit and check the new armature ;; Ctrl+J=object.join: join them back | 분리 separate
op:object.parent_set:ARMATURE_AUTO | Bound with automatic weights | Ctrl+Tab: rotate bones in Pose Mode and see the mesh follow ;; : fix odd spots with Weight Paint | 스키닝 skin 바인딩 automatic weights 웨이트 리깅
op:object.parent_set:ARMATURE_NAME op:object.parent_set:ARMATURE_ENVELOPE op:object.parent_set:ARMATURE | Bound to an armature | : paint each bone's influence in Weight Paint Mode ;; Ctrl+Tab: try moving it in Pose Mode | 스키닝 바인딩 웨이트 envelope 빈 그룹
op:object.parent_set | Set a parent | Alt+P=object.parent_clear: clear parent ;; : move the parent and check the child follows | parent 페어런트 연결 묶기
op:object.parent_clear | Cleared a parent | Ctrl+P=object.parent_set: attach again ;; : if it jumps, use Clear and Keep Transformation | parent 해제
mode:EDIT_ARMATURE | Armature Edit Mode | E=armature.extrude_move: extrude bone ;; Shift+A=armature.bone_primitive_add: add a new bone ;; Ctrl+P=armature.parent_set: set parent ;; F2=wm.call_panel{name:TOPBAR_PT_name}: rename | 아마추어 편집 본
mode:POSE | Pose Mode | R: rotate bone ;; I=anim.keyframe_insert: insert keyframe ;; Alt+R=pose.rot_clear: reset rotation ;; Shift+I=pose.ik_add: add IK | 포즈 pose 애니메이션 자세
mode:PAINT_WEIGHT | Weight Paint | : select bones with Ctrl+click ;; F: change brush size ;; : red = follows strongly, blue = doesn't move | 웨이트 weight 가중치 스키닝 칠하기
op:pose.rot_clear op:pose.loc_clear op:pose.scale_clear op:pose.transforms_clear | Reset the pose | I=anim.keyframe_insert: insert keyframe ;; A: select all and reset at once | 초기화 리셋 rest
op:pose.ik_add | Added IK | : set Chain Length (how many bones) in the Constraints tab ;; : aim knees / elbows with a Pole Target | ik 역운동학 컨스트레인트
op:pose.constraint_add op:pose.constraint_add_with_targets | Added a bone constraint | : pick a Target in the Bone Constraints tab ;; : adjust strength with Influence | 제약 constraint 본
op:pose.copy | Copied a pose | Ctrl+V=pose.paste{flipped:false}: paste ;; Shift+Ctrl+V=pose.paste{flipped:true}: paste flipped | 포즈 복사 paste 붙여넣기
op:pose.paste | Pasted a pose | I=anim.keyframe_insert: insert keyframe | 포즈 붙여넣기
op:pose.armature_apply | Applied the pose as rest pose | : check the mesh's Armature Modifier still fits | rest pose apply 기본 자세
op:object.vertex_group_assign | Assigned to a vertex group | : a group named like a bone is moved by that bone ;; Ctrl+Tab: check in Pose Mode | 정점 그룹 vertex group 웨이트
op:object.vertex_group_add | Created a vertex group | Tab: select vertices in Edit Mode and Assign | 정점 그룹 vertex group
sel:ARMATURE | Selected an armature | Tab: enter Armature Edit Mode ;; Ctrl+Tab: switch to Pose Mode ;; : select the mesh first, armature last, then Ctrl+P = bind | 아마추어 뼈 본 선택

## ---------------------------------------------------------------- 모델링 (메시)
mode:EDIT_MESH | Edit Mode | 1: = vertex ;; 2: = edge ;; 3: = face select ;; E=mesh.extrude_region_move: extrude ;; Ctrl+R=mesh.loopcut_slide: loop cut ;; I=mesh.inset: inset | 메시 편집 버텍스 엣지 페이스
op:mesh.extrude_region_move op:mesh.extrude_context_move op:mesh.extrude_region_shrink_fatten op:mesh.extrude_faces_move | Extruded faces | S: scale ;; I=mesh.inset: inset faces ;; Ctrl+R=mesh.loopcut_slide: add a loop cut | 익스트루드 extrude 돌출 뽑기 면
op:mesh.extrude_vertices_move op:mesh.extrude_edges_move | Extruded vertices / edges | F=mesh.edge_face_add: fill faces ;; G: tidy positions | 익스트루드 extrude 점 선
op:mesh.extrude_manifold | Carved inward | Ctrl+B=mesh.bevel: round the edges ;; I=mesh.inset: make a rim | 익스트루드 manifold 홈 구멍
op:mesh.loopcut_slide | Added a loop cut | G G: slide the edge along the faces ;; Ctrl+B=mesh.bevel: round the edges ;; F9=screen.redo_last: set the count again | 루프컷 loop cut 칼집 분할
op:mesh.bevel | Beveled edges | F9=screen.redo_last: adjust count / shape again ;; : with Subdivision it keeps corners crisp | 베벨 bevel 둥글게 깎기 모서리
op:mesh.inset | Inset faces | E=mesh.extrude_region_move: extrude to make grooves / pillars ;; : press I twice for each face separately | 인셋 inset 안쪽
op:mesh.knife_tool | Cut with the knife | J=mesh.vert_connect_path: connect two vertices ;; : Enter when done, Esc to cancel | 나이프 knife 자르기
op:mesh.subdivide | Subdivided | F9=screen.redo_last: adjust the number of cuts ;; : raise Smoothness to round it | 분할 subdivide 나누기
op:mesh.remove_doubles | Cleaned up overlapping vertices | Shift+N=mesh.normals_make_consistent: recalculate normals | 중복 merge by distance 겹친 점 합치기
op:mesh.merge | Merged vertices | : pick another merge method from the M menu ;; F=mesh.edge_face_add: fill the gap with a face | 병합 merge 합치기 점
op:mesh.normals_make_consistent | Fixed normals | : turn on Viewport Overlays > Face Orientation and check it's blue | 노멀 normal 면 방향 뒤집힘
op:mesh.flip_normals | Flipped face direction | : check the outside is blue with Face Orientation | 노멀 뒤집기 flip
op:mesh.edge_face_add op:mesh.fill op:mesh.fill_grid | Filled faces | I=mesh.inset: inset faces ;; : many triangles? Alt+J makes quads | 채우기 fill 면 만들기 메우기
op:mesh.bridge_edge_loops | Bridged two edge loops | F9=screen.redo_last: adjust Number of Cuts | 브릿지 bridge 연결 잇기
op:mesh.spin op:mesh.screw | Made it by spinning | F9=screen.redo_last: adjust steps / angle ;; M: merge overlapping vertices | 스핀 spin 회전체
op:mesh.separate | Separated | Tab: exit and check the new object ;; Ctrl+J=object.join: join them back | 분리 separate 떼기
op:mesh.delete op:mesh.dissolve_verts op:mesh.dissolve_edges op:mesh.dissolve_faces op:mesh.dissolve_mode | Deleted | F=mesh.edge_face_add: fill the hole it left ;; Ctrl+Z: undo | 삭제 delete 녹이기 dissolve
op:mesh.duplicate_move | Duplicated | P=mesh.separate: separate into a new object ;; : it's fine to keep it in the same object | 복제 duplicate 복사
op:mesh.rip_move | Ripped | G: move the opened side ;; M: attach again | 찢기 rip 분리
op:mesh.mark_seam | Marked a seam (cut line) | U: unwrap ;; : check the unwrap in the UV Editing tab | 심 seam uv 펼치기 자르는 선
op:mesh.mark_sharp | Marked sharp edges | : Shade Auto Smooth is needed for it to look sharp | 샤프 sharp 각진
op:mesh.symmetrize | Matched the other side | : for lasting symmetry use a Mirror Modifier | 대칭 symmetrize 미러
op:mesh.vert_connect_path | Connected vertices | : the face is split in two, check in face mode with 3 | 잇기 connect 연결
op:mesh.split | Split (within the same object) | G: move the separated piece | split 분리
op:mesh.primitive_* | Added an object | F9=screen.redo_last: set size / subdivisions again ;; Tab: refine the shape in Edit Mode | 추가 add 큐브 구 원통 primitive
op:mesh.shortest_path_pick | Selected the shortest path | : Mark Seam to use it as a seam ;; X: delete | 경로 선택 path

## ---------------------------------------------------------------- 오브젝트
mode:OBJECT | Object Mode | Tab: enter Edit Mode ;; Shift+A: add object ;; Ctrl+A: apply scale / rotation ;; Ctrl+J=object.join: join | 오브젝트 모드
op:object.duplicate_move op:object.duplicate_move_linked | Duplicated an object | : place with the mouse and click ;; : Alt+D duplicates share the shape (edit one, all change) | 복제 duplicate 복사 링크
op:object.join | Joined | Tab: refine them all at once in Edit Mode ;; : to split again, P in Edit Mode | 합치기 join 조인
op:object.transform_apply | Applied | N: check Scale is 1 in the sidebar ;; : bevels and modifiers now apply evenly | 적용 apply 스케일 회전
op:object.origin_set | Moved the origin | : rotation and scale now use the new origin ;; Shift+S: open the cursor menu | 원점 origin 피벗 중심
op:object.shade_smooth op:object.shade_auto_smooth op:object.shade_smooth_by_angle | Shaded smooth | : corners look mushy? Shade Auto Smooth ;; : mark edges with Mark Sharp in Edit Mode | 스무스 smooth 부드럽게 셰이딩
op:object.shade_flat | Shaded flat | : Shade Smooth to make it smooth | 플랫 flat 각진 셰이딩
op:object.delete | Deleted | Ctrl+Z: undo | 삭제 delete 지우기
op:object.hide_view_set | Hid | Alt+H=object.hide_view_clear: unhide | 숨기기 hide
op:object.hide_view_clear | Unhid | H: hide selected ;; Shift+H: keep only the selected | 보이기 unhide
op:object.move_to_collection op:object.link_to_collection | Moved to a collection | : toggle collections with the Outliner checkboxes | 컬렉션 collection 정리
op:object.convert | Converted | Tab: check in Edit Mode ;; : the modifiers became real geometry | 변환 convert 메시로
op:view3d.snap_cursor_to_selected op:view3d.snap_cursor_to_center | Moved the 3D cursor | Shift+A: new object at that spot ;; : Object > Set Origin > Origin to 3D Cursor | 커서 cursor 스냅
op:view3d.snap_selected_to_cursor | Snapped to the cursor | Shift+S: other snap menu | 스냅 snap 커서
op:object.text_add | Added text | Tab: edit the text ;; : Data tab > Geometry > Extrude for thickness | 텍스트 text 글자 폰트
op:curve.primitive_* op:object.curve_add | Added a curve | Tab: edit points ;; : Data tab > Bevel > Depth for thickness | 커브 curve 베지어 선
mode:EDIT_CURVE | Curve editing | E=curve.extrude_move: extrude from the point ;; V: change handle type ;; Alt+S: change thickness | 커브 편집 점
op:curve.extrude_move | Extruded a curve point | V: change handle type ;; Alt+C: close the curve | 커브 익스트루드
op:object.empty_add | Added an empty | : use it as a control handle (parent / target of other objects) | empty 엠프티 널
op:object.camera_add | Added a camera | Ctrl+Alt+Numpad 0=view3d.camera_to_view: align to the current view ;; Numpad 0=view3d.view_camera: view through the camera | 카메라 camera
op:view3d.camera_to_view op:view3d.object_as_camera | Aligned the camera | F12=render.render: render ;; : in camera view, N > View > Lock Camera to View to move it like the viewport | 카메라 구도
sel:CAMERA | Selected a camera | Numpad 0=view3d.view_camera: view through the camera ;; F12=render.render: render | 카메라 선택
op:object.light_add | Added a light | : set brightness with Power (W) in the Data tab ;; Z: render preview (Rendered) | 조명 라이트 light 빛
sel:LIGHT | Selected a light | : adjust Power and Color in the Data tab ;; Z: render preview (Rendered) | 조명 라이트 선택
op:object.constraint_add op:object.constraint_add_with_targets | Added a constraint | : pick a Target in the Constraints tab ;; : adjust strength with Influence | 제약 constraint 따라가기
op:object.track_set | Made it look at a target | : check the Up axis in the Constraints tab | track 트랙 바라보기
op:object.make_links_data | Linked data | : now editing one changes both | 링크 link 연결

## ---------------------------------------------------------------- 모디파이어
op:object.modifier_add:MIRROR | Added Mirror | : turn on Clipping so the middle doesn't open up ;; : edit one half and the other side follows | 미러 mirror 대칭 거울 모디파이어
op:object.modifier_add:SUBSURF op:object.subdivision_set | Added Subdivision | Ctrl+R=mesh.loopcut_slide: add support loops to keep edges crisp ;; : Apply only at the very end | 서브디비전 subdivision 부드럽게 subsurf
op:object.modifier_add:SOLIDIFY | Added thickness | : Thickness for depth, negative for the other side | 솔리디파이 solidify 두께
op:object.modifier_add:BEVEL | Added a Bevel Modifier | : Amount for width, Segments for roundness ;; Ctrl+A=object.transform_apply: apply scale first | 베벨 bevel 모서리
op:object.modifier_add:ARRAY | Added Array | : Count for copies, Relative Offset for spacing | 어레이 array 반복 배열
op:object.modifier_add:BOOLEAN | Added Boolean | : pick the cutter object in Object ;; H: hide the cutter object | 불리언 boolean 빼기 구멍
op:object.modifier_add:ARMATURE | Added an Armature Modifier | : pick the armature in Object ;; : the mesh needs vertex groups named like the bones | 아마추어 모디파이어 뼈
op:object.modifier_add:NODES | Added Geometry Nodes | : New in the Geometry Nodes tab ;; Shift+A: add node | 지오메트리 노드 geometry nodes
op:object.modifier_add:CLOTH | Added a cloth simulation | : add Collision to the floor ;; Space=screen.animation_play: play to watch | 천 cloth 시뮬레이션 물리
op:object.modifier_add:DECIMATE | Added Decimate | : lower Ratio to reduce faces | 디시메이트 decimate 최적화
op:object.modifier_add:SHRINKWRAP | Made it stick to a surface | : pick the target object in Target ;; : lift it slightly with Offset | 슈링크랩 shrinkwrap 붙이기
op:object.modifier_add | Added a modifier | : hover over the modifier and Ctrl+A = apply ;; : the stack order changes the result | 모디파이어 modifier 수정자
op:object.modifier_apply | Applied a modifier | Tab: check in Edit Mode that it's real geometry | 적용 apply 모디파이어
op:object.voxel_remesh op:object.quadriflow_remesh | Remeshed | : keep refining with sculpting ;; Ctrl+R=object.voxel_remesh: remesh again | 리메시 remesh 스컬프트

## ---------------------------------------------------------------- 스컬프트·페인트
mode:SCULPT | Sculpt Mode | F: change brush size ;; Shift+F: change strength ;; : hold Ctrl while painting to invert ;; Ctrl+R=object.voxel_remesh: remesh (even faces) | 스컬프트 sculpt 조각
mode:PAINT_TEXTURE | Texture Paint | : the material needs an image texture to paint on ;; F: change brush size | 텍스처 페인트 칠하기
mode:PAINT_VERTEX | Vertex Paint | F: change brush size ;; Shift+X=paint.sample_color: sample a screen color | 버텍스 페인트 색
op:paint.weight_gradient op:paint.weight_set | Changed weights | Ctrl+Tab: check by moving it in Pose Mode | 웨이트 weight

## ---------------------------------------------------------------- UV
op:uv.unwrap op:uv.smart_project op:uv.cube_project op:uv.cylinder_project op:uv.sphere_project op:uv.project_from_view op:uv.lightmap_pack | Unwrapped UVs | : check the unwrap in the UV Editing tab ;; : find stretched areas with a checker image ;; : tidy with UV > Pack Islands | 펼치기 unwrap uv 언랩
op:uv.pack_islands | Cleaned up UVs | : connect an image texture to check | 팩 pack 정리 uv
op:uv.average_islands_scale | Matched island sizes | : pack tightly with UV > Pack Islands | uv 크기
op:uv.seams_from_islands op:uv.mark_seam | Marked a seam | U: unwrap again | 심 seam uv
op:uv.stitch op:uv.weld | Stitched UVs | : tidy with UV > Pack Islands | uv 붙이기 weld stitch

## ---------------------------------------------------------------- 재질·노드
op:material.new | Created a material | : color with Base Color ;; : gloss with Roughness ;; Z: Material Preview | 재질 머티리얼 material 새로
op:object.material_slot_add | Added a material slot | Tab: select faces in Edit Mode and Assign | 재질 슬롯 slot
op:object.material_slot_assign | Assigned a material to faces | Z: check in Material Preview | 재질 할당 assign
op:node.add_node:ShaderNodeTexImage | Added an image texture | : open a photo with Open ;; : connect Color → Base Color ;; : normal / roughness maps should be Non-Color | 이미지 텍스처 image texture 사진
op:node.add_node:ShaderNodeNormalMap | Added a normal map | : connect image Color → Color, Normal → the BSDF's Normal ;; : set the image to Non-Color | 노멀맵 normal map
op:node.add_node:ShaderNodeMixShader | Added a shader mix | : Fac sets the mix, 0 = top / 1 = bottom | 믹스 셰이더 mix
op:node.add_node:ShaderNodeTexNoise op:node.add_node:ShaderNodeTexVoronoi | Added a pattern texture | : Scale sets the pattern size ;; : a Color Ramp makes the contrast crisper | 노이즈 noise 무늬 패턴
op:node.add_node:ShaderNodeValToRGB | Added a color ramp | : drag the stops below the bar to adjust contrast ;; : connect the result to Base Color or Roughness | 컬러램프 color ramp
op:node.add_node | Added a node | : drag between circles (sockets) to connect ;; M=node.mute_toggle: mute for now ;; Ctrl+G=node.group_make: group | 노드 node 추가
op:node.link op:node.link_make | Connected nodes | : Ctrl+right-drag to cut links ;; : Shift+right-drag to add a reroute point | 노드 연결 link 잇기
op:node.links_cut | Cut a link | J=node.link_make: reconnect the selected nodes | 노드 연결 끊기 cut
op:node.group_make | Grouped nodes | Tab: enter / exit the group ;; N: name the inputs / outputs in the sidebar | 노드 그룹 group
op:node.mute_toggle | Muted a node | M=node.mute_toggle: unmute | 노드 뮤트 mute
op:node.delete_reconnect | Dissolved and reconnected | Ctrl+Z: undo | 노드 삭제 연결
op:node.duplicate_move | Duplicated a node | : change values independently of the original node | 노드 복제
op:image.new | Created a new image | : paint it with Texture Paint ;; Shift+Alt+S=image.save_as: be sure to save it | 이미지 새로 image
op:image.open | Opened an image | : connect it with an Image Texture node in the Shader Editor | 이미지 열기 image open
op:world.new | Created a world | : Color / Strength set the background brightness ;; : HDRIs go in an Environment Texture node | 월드 world 배경 hdri

## ---------------------------------------------------------------- 애니메이션
op:anim.keyframe_insert op:anim.keyframe_insert_menu op:anim.keyframe_insert_by_name op:anim.keyframe_insert_button | Inserted a keyframe | ←/→: move the frame, change the pose, then I again ;; Space=screen.animation_play: play it back | 키프레임 keyframe 애니메이션 키
op:anim.keyframe_delete op:anim.keyframe_delete_v3d op:anim.keyframe_delete_button | Deleted a keyframe | I=anim.keyframe_insert: insert again | 키프레임 삭제
op:anim.keyframe_clear_v3d op:anim.keyframe_clear_button | Cleared all keyframes | Ctrl+Z: undo | 키프레임 삭제 clear
op:graph.interpolation_type op:action.interpolation_type | Changed interpolation | Ctrl+E=graph.easing_type: change easing (ease in / out) ;; Space=screen.animation_play: play to watch | 보간 interpolation 베지어 선형
op:graph.easing_type | Changed easing | Space=screen.animation_play: play to watch | 이징 easing 감속 가속
op:graph.handle_type op:action.handle_type | Changed handles | : drag the curve handles to refine speed | 핸들 handle 그래프
op:action.duplicate_move op:graph.duplicate_move | Copied keys | : click at the frame to place it | 키 복제
op:marker.add | Added a marker | F2: name it ;; Ctrl+B=marker.camera_bind: use it as a camera switch point | 마커 marker 표시
op:object.paths_calculate | Drew motion paths | : refine the motion while watching the path ;; : redraw with Update Paths | 모션 패스 경로 motion path
op:nla.bake op:object.bake_action | Baked the animation | : check the new keys in the Action Editor | 베이크 bake 굽기

## ---------------------------------------------------------------- 물리
op:rigidbody.object_add op:rigidbody.objects_add | Added a rigid body | : set the floor's Type to Passive ;; Space=screen.animation_play: play to see if it falls | 강체 rigid body 물리 떨어지기
op:object.particle_system_add | Added particles | : Hair for fur / grass ;; : pick the object to scatter in Render As | 파티클 particle 털 hair
op:object.quick_smoke op:object.quick_liquid op:object.quick_fur op:object.quick_explode | Added a quick effect | Space=screen.animation_play: play to watch | 연기 smoke 액체 털 폭발 효과

## ---------------------------------------------------------------- 렌더·저장
op:render.render | Render finished | Shift+Alt+S=image.save_as: save the image ;; F11=render.view_show: show the render window again | 렌더 render 저장 이미지
op:render.opengl | Did a viewport render | Shift+Alt+S=image.save_as: save the image | 뷰포트 렌더 viewport
op:image.save_as op:image.save | Saved an image | : for animation, set the folder in the Output tab and press Ctrl+F12 | 저장 save 이미지
op:wm.save_mainfile op:wm.save_as_mainfile | Saved the file | Ctrl+S=wm.save_mainfile: save often ;; : to include images, File > External Data > Pack Resources | 저장 save 파일 블렌드
op:screen.screen_full_area | Maximized an area | Ctrl+Space=screen.screen_full_area: restore | 최대화 전체 화면"""
