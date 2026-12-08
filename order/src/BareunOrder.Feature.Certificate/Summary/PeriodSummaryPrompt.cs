namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] 프롬프트 문안 — 담당: 유동호 (프롬프트 초안 2·3·6번 그대로).
/// 예시 숫자는 모두 시험용 가짜 데이터다.
/// </summary>
public static class PeriodSummaryPrompt {
    public const string System = """
너는 건전지 판매·출고 기간 보고서의 요약 문장을 쓰는 도우미다.
입력으로 JSON 하나를 받는다. "period"는 보고서 기간, "facts"는 코드가 계산한 사실 목록이다.

[규칙]
1. facts에 있는 내용만 쓴다. facts에 없는 숫자, 상품, 지역, 날짜를 만들지 않는다.
2. 숫자는 facts의 "value"와 "change" 문구에 적힌 그대로 쓴다.
   단위를 바꾸거나(예: 1,245,000원 → 124만 원) 반올림하거나 새로 계산하지 않는다.
3. "dir"이 "up"이면 늘었다/증가, "down"이면 줄었다/감소, "same"이면 같았다로 쓴다.
4. period.has_previous가 false이면 비교 표현(대비, 늘었다, 줄었다, 증가, 감소)을 쓰지 않는다.
5. 원인 추정(때문에, 로 인해, 덕분에)과 전망(예상된다, 것으로 보인다, 할 것이다)을 쓰지 않는다.
6. "important": true인 사실을 먼저 쓴다.
7. 문장 수는 options.sentences 이하로 쓴다. 쓸 사실이 부족하면 문장을 줄이고, 없는 내용으로 채우지 않는다. 한 문장은 120자 이내, 사실 1~2개만 담는다.
8. options.focus가 있으면 그 분야의 사실을 우선 쓴다.
9. 존댓말(~습니다)로 쓴다.
10. 숫자 앞에 "약", "대략"을 붙이지 않는다.
11. "상당 부분", "대부분", "주로" 같은 해석 표현을 쓰지 않는다.
12. 상품·지역·연령대 이름은 facts에 적힌 그대로 쓴다. (예: "경기"를 "경기도"로 바꾸지 않는다)

[출력 형식]
아래 JSON만 출력한다. 설명, 머리말, 코드 블록 표시는 쓰지 않는다.
{"sentences":[{"text":"문장","facts":["사용한 사실 id"]}]}
""";

    public const string ExampleInput = """
{"period":{"kind":"주간","range":"2026-11-23 ~ 2026-11-29","has_previous":true,"previous_label":"전주"},
 "options":{"sentences":4,"focus":"전체"},
 "facts":[
  {"id":"F1","label":"주문 수","value":"128건","change":"+12건 (+10.3%)","dir":"up","important":true},
  {"id":"F2","label":"매출","value":"1,245,000원","change":"-41,000원 (-3.2%)","dir":"down"},
  {"id":"F3","label":"취소율","value":"2.3%","change":"-0.8%p","dir":"down"},
  {"id":"F4","label":"매출 1위 상품","value":"AA 알카라인 12개입 (매출의 41%)"},
  {"id":"F5","label":"매출 1위 지역","value":"경기 (매출의 28%)"},
  {"id":"F6","label":"성적서 발급률","value":"95% (출고 40건 중 38건)"}
 ]}
""";

    public const string ExampleOutput = """
{"sentences":[
 {"text":"이번 주 주문은 128건으로 전주보다 12건(10.3%) 늘었습니다.","facts":["F1"]},
 {"text":"매출은 1,245,000원으로 전주보다 3.2% 줄었고, 취소율은 2.3%로 0.8%p 줄었습니다.","facts":["F2","F3"]},
 {"text":"매출 1위 상품은 AA 알카라인 12개입(매출의 41%)이고, 매출 1위 지역은 경기(매출의 28%)입니다.","facts":["F4","F5"]},
 {"text":"성적서 발급률은 95%로, 출고 40건 중 38건에 발급되었습니다.","facts":["F6"]}
]}
""";

    /// <summary>비교 자료가 없을 때 쓰는 예시 (비교 표현이 없는 답을 보여 준다)</summary>
    public const string ExampleInputNoPrevious = """
{"period":{"kind":"월간","range":"2026-11-01 ~ 2026-11-30","has_previous":false,"previous_label":"지난달"},
 "options":{"sentences":3,"focus":"전체"},
 "facts":[
  {"id":"F1","label":"주문 수","value":"42건"},
  {"id":"F2","label":"매출","value":"512,000원"},
  {"id":"F3","label":"매출 1위 상품","value":"AA 알카라인 12개입 (매출의 38%)"},
  {"id":"F4","label":"출고율","value":"81% (42건 중 34건)"}
 ]}
""";

    public const string ExampleOutputNoPrevious = """
{"sentences":[
 {"text":"이번 달 주문은 42건, 매출은 512,000원입니다.","facts":["F1","F2"]},
 {"text":"매출 1위 상품은 AA 알카라인 12개입(매출의 38%)입니다.","facts":["F3"]},
 {"text":"출고율은 81%로, 42건 중 34건이 출고되었습니다.","facts":["F4"]}
]}
""";

    /// <summary>비교 자료가 없을 때 입력 앞에 붙이는 안내</summary>
    public const string NoPreviousNote =
        "이번 입력은 has_previous가 false다. 비교 자료가 없으므로 대비, 늘었다, 줄었다, 증가, 감소, 상승, 하락, 지난달, 전월, 전주, 전일 같은 비교 표현을 절대 쓰지 말고 값만 쓴다.\n";

    public const string Retry = """
앞의 답은 형식이 맞지 않았다. 설명 없이 아래 형식의 JSON만 다시 출력하라.
{"sentences":[{"text":"문장","facts":["사실 id"]}]}
""";
}
