# Summary (F6 기간 보고서 · LLM 요약 문장)

- **담당**: 유동호
- **위치**: `BareunOrder.Feature.Certificate/Summary/` — F6 `[보고서]` 탭 위쪽 "요약 문장" 칸
- **역할**: 기간 보고서의 숫자를 2~5문장으로 요약합니다. **숫자는 코드가 계산하고, 로컬 LLM은 문장만 씁니다.** 사용자가 [확정]을 누른 문장만 인쇄·PDF에 들어갑니다.
- **필요한 것**: [Ollama](https://ollama.com) + `exaone3.5:2.4b` 모델 (관리자 프로그램 AI 도우미와 같은 모델)
  ```
  ollama pull exaone3.5:2.4b
  ```
  Ollama가 없거나 꺼져 있어도 보고서는 정상으로 나오고, 요약 칸에는 기본 문장(템플릿)이 나옵니다.

---

## 1. 동작 순서

```
보고서 숫자(ReportBundle)
  → PeriodSummaryInputBuilder : 사실 목록 F1, F2 … (값·증감·방향을 코드가 계산)
  → PeriodSummaryGenerator    : Ollama /api/chat 호출 (JSON 형식 강제, temperature 0)
  → PeriodSummaryValidator    : 문장마다 검사 → 통과한 문장만 사용
       통과 2문장 미만 → 버린 이유를 알려 주고 1회 다시 요청
       그래도 부족 · 시간 초과(20초) · 연결 실패 → PeriodSummaryTemplate (기본 문장)
  → 화면에 "AI 초안 — 확인 후 사용" 표시 → 사용자가 고치고 [확정]
  → PeriodSummaryPrintBlock   : 확정한 문장만 보고서 1번 표 위에 인쇄
```

### 검증 규칙 (`PeriodSummaryValidator.cs`)
| 규칙 | 버리는 예 |
|---|---|
| 문장의 숫자는 근거로 든 사실의 값·증감 또는 기간 날짜에 있어야 함 | "매출은 124만 원" (입력은 1,245,000원) |
| 숫자가 하나도 없는 문장 금지 | "출고된 주문은 모두 미출고 상태입니다" |
| 없는 사실 번호 금지 | 근거 F9 (사실 목록에 없음) |
| 지난 기간 자료가 없으면 비교 표현 금지 | "전월 대비 소폭 증가" |
| 증감 방향이 사실과 반대면 금지 | 늘었는데 "줄었습니다" |
| 원인·전망·해석·단정 표현 금지 | 때문, 예상, 유지, 반영, 대부분, 일부, 모두, 모든 … |
| 한 문장 120자 이하, 고른 문장 수 이하 | |

숫자 앞 "약·대략"은 그대로 둡니다 (숫자 자체는 위 규칙으로 검사).
버린 문장은 화면 아래 표시에 마우스를 올리면 이유와 함께 보입니다.

### 화면 동작
- **기간·보고서 종류를 바꾸면** 요약을 지웁니다.
- **같은 기간에 숫자만 바뀌면** (새 주문 등) 문장은 남기고 확정을 풀고, 호박색으로 "[다시 생성]을 눌러 주세요"를 띄웁니다. 이 상태에서는 [확정]을 누를 수 없습니다.
- 확정하지 않은 문장은 인쇄되지 않습니다.

---

## 2. 파일 구성

| 파일 | 역할 |
|---|---|
| `PeriodSummaryOptions.cs` | 켜기/끄기, Ollama 주소·모델, 제한 시간, 문장 길이 등 설정 |
| `PeriodSummaryModels.cs` | 사실(`SummaryFact`)·입력·검증 결과·생성 결과 모델 |
| `PeriodSummaryInputBuilder.cs` | `ReportBundle` → 사실 목록 (중점·길이에 따라 4~8개 선택) |
| `PeriodSummaryPrompt.cs` | 시스템 규칙, 예시 입력·출력 (지난 기간 있음/없음) |
| `OllamaClient.cs` | Ollama `/api/chat` 호출 (`keep_alive` 10분) |
| `PeriodSummaryGenerator.cs` | 호출 → 검증 → 재요청 → 템플릿 대체 흐름. 예외를 밖으로 내지 않음 |
| `PeriodSummaryValidator.cs` | 응답 JSON 파싱, 문장별 검증 |
| `PeriodSummaryTemplate.cs` | LLM 없이 만드는 기본 문장 |
| `PeriodSummaryViewModel.cs` | 길이·중점 선택, 생성·확정·지우기, 숫자 바뀜 경고 |
| `PeriodSummaryPanel.xaml` / `.cs` | 요약 문장 칸 UI |
| `PeriodSummaryPrintBlock.cs` | 인쇄·PDF 문서에 "요약" 칸 추가 |

### 설정 바꾸기 (환경 변수)
| 변수 | 기본값 | 예 |
|---|---|---|
| `DEPAL_OLLAMA_URL` | `http://127.0.0.1:11434` | 서버 PC의 Ollama를 쓸 때 `http://192.168.1.9:11434` |
| `DEPAL_OLLAMA_MODEL` | `exaone3.5:2.4b` | |

---

## 3. 끄기

`PeriodSummaryOptions.cs`에서

```csharp
public static readonly bool Enabled = false;
```

→ 화면의 요약 칸과 인쇄·PDF의 "요약" 칸이 모두 사라집니다. 나머지 보고서는 그대로입니다.

---

## 4. LLM 요약 제거 방법

1. `Summary/` 폴더를 통째로 삭제합니다.
2. 아래 파일에서 `[LLM 요약]` 표시가 있는 줄을 지웁니다 (`Ctrl+Shift+F`로 `[LLM 요약]` 검색).

| 파일 | 지울 것 |
|---|---|
| `CertificateViewModel.cs` | `using …Summary;`, `Summary` 속성, `ConfirmedChanged` 구독, `Summary.SetBundle(...)` 줄. `PrintBundle(...)` 호출에서 `Summary.PrintText, Summary.PrintNote` 인자 |
| `CertificateView.xaml` | `xmlns:summary` 줄, `<summary:PeriodSummaryPanel … />` 줄 |
| `CertificateView.xaml.cs` | `BuildDocument(...)` 호출에서 `vm.Summary.PrintText, vm.Summary.PrintNote` 인자 |
| `OrderPeriodReportPrinter.cs` | `using …Summary;`, `PeriodSummaryPrintBlock.AddTo(...)` 줄. `PrintBundle`·`BuildDocument`의 `summary`, `summaryNote` 매개변수 (기본값이 있어 남겨 둬도 빌드는 됨) |

3. 다시 빌드합니다. 다른 프로젝트·NuGet 패키지는 바뀌지 않았으므로 더 지울 것은 없습니다.
