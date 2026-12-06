# Blender Smart Add-ons

블렌더 작업에 쓰려고 만든 애드온 4개입니다. 한국어/영어 화면을 지원합니다.

[English README](README.en.md)

**작성:** KI ([Instagram](https://www.instagram.com/kibang.cube/) / [Threads](https://www.threads.com/@kibang.cube) `kibang.cube`)
**라이선스:** [MIT](LICENSE)
**테스트:** Blender 4.2, 5.2

## 다운로드

설치 파일은 [Releases](https://github.com/kibang/blender-smart-addons/releases/latest)에서 받으세요.

- 한 번에 받기: `Smart_Addons_KO_EN_bundle.zip` (받은 뒤 **압축을 먼저 풀고**, 안의 파일을 하나씩 설치하세요. 묶음 zip 자체를 블렌더에 설치하면 안 됩니다.)
- 따로 받기: `smart_ref.py`, `smart_nudge.py`, `smart_home_view.py`, `smart_hint.zip`

이 저장소의 [`addons/`](addons/) 폴더는 소스 확인용입니다. 설치는 Releases 파일을 사용하는 편이 더 간단합니다.

## 기능

### Smart Ref 1.2.1

1면도부터 6면도까지 레퍼런스 시트(단일 이미지, 가로 한 줄, 또는 2행 그리드)를 앞/오른쪽/뒤/왼쪽/위/아래 이미지 엠티로 넣습니다. 뷰마다 엠티가 하나씩 생기고, 바닥에 맞춰 정렬되며 가운데에 놓입니다.

**위치:** 3D 뷰포트 사이드바(N) > Smart Ref, 그리고 추가 > 이미지 > Smart Ref. 이미지 파일로 만들거나, 선택한 이미지 엠티(또는 활성 이미지)로 만들 수 있습니다.

**주요 설정 (N 패널):**

- **뷰 순서 (View Order)** — 시트에 그림이 놓인 순서 (1면~6면 또는 2줄 격자), 왼쪽에서 오른쪽으로
- **배경 구분 강도 (Background Threshold)** — 테두리 색과 얼마나 달라야 캐릭터로 볼지 (0 = 흐린 가장자리도 잡음, 1 = 대비가 강한 부분만)
- **목표 키 (Target Height)** — 찾은 캐릭터 중 가장 큰 캐릭터의 키 (미터). 모든 뷰가 같은 배율을 씀
- **뒤로 띄우기 (Depth Offset)** — 각 참고 그림을 그 뷰 방향으로 모델 뒤에 얼마나 떨어뜨릴지

![Smart Ref 한국어 패널](docs/b52_ko_ref_panel.png)

### Smart Nudge 1.1.6

3D 뷰포트에서 화살표 키로 선택 항목을, 현재 뷰에서 가장 가까운 월드 축 방향으로 이동합니다. Shift는 큰 간격, Ctrl은 미세 이동입니다. PageUp/PageDown은 월드 축에 스냅하지 않고, 씬 카메라가 아닌 현재 뷰의 실제 깊이 방향으로 앞/뒤로 이동합니다. 선택된 것이 없거나 마우스가 다른 편집기에 있으면, 화살표는 프레임을 한 칸씩 이동합니다. Alt는 사용하지 않아서 Smart Home View와 충돌하지 않습니다.

**위치:** 3D 뷰포트 사이드바(N) > Smart Nudge. 이동 거리는 N 패널(과 애드온 설정)에서 바꿉니다.

- **기본 (Step)** — 방향키만 눌렀을 때 이동 거리 (기본 0.1 m)
- **Shift (크게)** — Shift + 방향키 이동 거리 (기본 1.0 m)
- **Ctrl (미세)** — Ctrl + 방향키 이동 거리 (기본 0.01 m)
- **사용 (Enable)** — 끄면 방향키가 블렌더 기본 동작(프레임 / 키프레임 이동)으로 돌아감

![Smart Nudge 영어 패널](docs/b52_en_nudge_panel.png)

### Smart Home View 2.2.6

**Alt+`` ` ``** (grave). 선택이 없으면 블렌더 시작 뷰로 돌아가고, 선택이 있으면 시작 뷰 각도에서 선택한 오브젝트 전체를 프레이밍합니다.

아웃라이너에서는 **Alt+위/아래**로 활성 오브젝트를 화면에 보이는 컬렉션 순서에서 한 칸 옮기고, **Ctrl+Alt+위/아래**로 맨 위 또는 맨 아래로 옮깁니다. Blender 4.2 이상이 필요하고, 가나다순 정렬을 꺼서 순서가 보이게 하며, 끝에서 멈추고 순환하지 않습니다.

**위치:** 3D 뷰포트 보기 메뉴 / Alt+`` ` ``. 아웃라이너 오브젝트 메뉴 / Alt+위/아래, Ctrl+Alt+위/아래

### Smart Hint 1.4.0

마우스 아래 버튼(또는 칸·노드·이름표)의 설명 카드와, 왼쪽 아래 상태 줄의 다음에 할 일 한 줄 팁입니다.

**카드 여는 방법:**

- 우클릭 메뉴 (한 줄 설명이 보일 수 있고, **자세히**를 누르면 자세한 카드가 바로 열림)
- **Alt+X** (기본 단축키. 설정에서 Alt+`` ` ``, Ctrl+Alt+`` ` ``, Alt+F1로 바꿀 수 있음)
- **Alt+클릭** — 글자(이름표)·노드 머리·소켓 이름에서 카드가 열림. 값 칸·체크·색·버튼과 3D/노드 빈 화면은 블렌더 기능 그대로임

**카드에 들어 있는 내용:**

- 간단한 A 모드: 그림 2장(전/후) + 핵심 한 줄 + 언제 + 지금 값
- 자세한 B 모드: ① 뭐 하는 칸 ② 그림 ③ 언제 ④ 범위·단축키·출구
- 기본값: Alt+X는 A 모드로 열고, 같은 단축키를 한 번 더 누르면 B 모드로 바뀜
- 카드를 끌어서 옮기고, 클릭 또는 Esc로 닫고, Ctrl+휠이나 +/-로 크기를 바꿀 수 있음

왼쪽 아래 상태 줄에는 다음에 할 일 한 줄 팁이 뜨며, 설정에서 끄거나 사라지는 방식을 정할 수 있습니다.

![Smart Hint 한국어 설명 카드](docs/b52_ko_hint_card.png)

![Smart Hint 영어 설명 카드](docs/b52_en_hint_card.png)

### 언어

화면 글자는 블렌더 인터페이스 언어를 따라 한국어/영어로 **자동**으로 바뀝니다. 각 애드온 설정에서 **Language / 언어**를 **Auto / English / 한국어**로 직접 고를 수도 있고, 블렌더를 다시 시작하지 않아도 바로 적용됩니다.

![Smart Hint 환경 설정의 언어 선택](docs/b52_en_hint_prefs.png)

영어 번역은 아직 원어민 검수를 받지 않아서, 어색한 표현이 있을 수 있습니다.

## 설치 방법

1. [Releases](https://github.com/kibang/blender-smart-addons/releases/latest)에서 파일을 받습니다.
2. **`Smart_Addons_KO_EN_bundle.zip`을 통째로 설치하지 마세요.** 먼저 압축을 풀고, 그 안의 파일을 사용합니다.
3. 예전 버전이 이미 설치되어 있으면, 애드온 목록에서 먼저 제거합니다.
4. 블렌더에서 **편집 > 환경 설정 > 애드온 > 디스크에서 설치** (Edit > Preferences > Add-ons > Install from Disk)를 엽니다.
5. 파일을 하나씩 골라 설치합니다.
   - `smart_ref.py`, `smart_nudge.py`, `smart_home_view.py`는 **.py 파일 그대로** 설치합니다.
   - `smart_hint.zip`은 **압축을 풀지 말고 zip 그대로** 설치합니다.
6. 각 애드온을 켭니다.

## 업데이트

주기적으로 확인하고 계속 업데이트할 예정입니다.

## 피드백

- **아이디어나 가벼운 의견:** [Threads](https://www.threads.com/@kibang.cube) 댓글이나 DM (`kibang.cube`)으로 보내 주세요.
- **버그:** 이 저장소의 [GitHub Issues](https://github.com/kibang/blender-smart-addons/issues)에 **블렌더 버전**과 함께 남겨 주세요.
