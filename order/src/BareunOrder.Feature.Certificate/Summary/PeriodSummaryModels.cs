using System.Text.Json;
using System.Text.Json.Nodes;

namespace BareunOrder.Feature.Certificate.Summary;

// [LLM 요약] 요약 문장 생성에 쓰는 자료형 — 담당: 유동호
// WPF·DB와 무관한 순수 자료라, LLM 없이도 검증기·템플릿을 시험할 수 있다.

/// <summary>증감 방향</summary>
public enum FactDir { None, Up, Down, Same }

/// <summary>사실 묶음 (중점 선택지에서 고를 때 씀)</summary>
public enum FactGroup { Core, Sales, Shipping, Customer }

/// <summary>요약 중점 선택지</summary>
public enum SummaryFocus { All, Sales, Shipping, Customer }

/// <summary>
/// 코드가 계산한 사실 하나. 숫자는 이미 완성된 문구(예: "128건", "+12건 (+10.3%)")로 넣는다.
/// LLM은 이 문구를 그대로 옮겨 쓰기만 한다.
/// </summary>
/// <param name="Id">LLM에 보내는 번호 (F1, F2 …). 고른 뒤에 매긴다.</param>
/// <param name="Key">코드 안에서 쓰는 고정 이름 (orders, sales …). 템플릿이 찾을 때 씀.</param>
public sealed record SummaryFact(
    string Key,
    string Label,
    string Value,
    FactGroup Group,
    string? Change = null,
    FactDir Dir = FactDir.None,
    bool Important = false,
    string Id = "");

/// <summary>보고서 기간 정보</summary>
public sealed record SummaryPeriod(
    string Kind,           // 일일 / 주간 / 월간 / 지정 기간 (n일)
    string Range,          // 2026-11-23 ~ 2026-11-29
    bool HasPrevious,      // 비교 기간에 주문 자료가 있는지
    string PreviousLabel,  // 전일 / 전주 / 지난달 / 직전 n일
    string PreviousRange);

/// <summary>LLM 한 번 호출에 넘기는 입력 전체</summary>
public sealed record SummaryInput(
    SummaryPeriod Period,
    int Sentences,
    SummaryFocus Focus,
    IReadOnlyList<SummaryFact> Facts,      // LLM에 보내는 사실 (고른 것, F1… 번호)
    IReadOnlyList<SummaryFact> AllFacts,   // 템플릿용 전체 사실
    bool NoOrders) {

    /// <summary>템플릿에서 쓰는 조회 (고르기 전 전체 사실에서 찾는다)</summary>
    public SummaryFact? Find(string key) => AllFacts.FirstOrDefault(f => f.Key == key);

    public static string FocusLabel(SummaryFocus f) => f switch {
        SummaryFocus.Sales => "매출",
        SummaryFocus.Shipping => "출고·성적서",
        SummaryFocus.Customer => "고객",
        _ => "전체",
    };

    /// <summary>LLM에 보내는 JSON (프롬프트 초안 3번 형식)</summary>
    public string ToLlmJson() {
        var facts = new JsonArray();
        foreach (var f in Facts) {
            var o = new JsonObject { ["id"] = f.Id, ["label"] = f.Label, ["value"] = f.Value };
            if (Period.HasPrevious && f.Change != null) {
                o["change"] = f.Change;
                if (f.Dir != FactDir.None)
                    o["dir"] = f.Dir switch { FactDir.Up => "up", FactDir.Down => "down", _ => "same" };
            }
            if (f.Important) o["important"] = true;
            facts.Add(o);
        }
        var root = new JsonObject {
            ["period"] = new JsonObject {
                ["kind"] = Period.Kind,
                ["range"] = Period.Range,
                ["has_previous"] = Period.HasPrevious,
                ["previous_label"] = Period.PreviousLabel,
            },
            ["options"] = new JsonObject { ["sentences"] = Sentences, ["focus"] = FocusLabel(Focus) },
            ["facts"] = facts,
        };
        return root.ToJsonString(new JsonSerializerOptions {
            Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        });
    }
}

/// <summary>LLM이 돌려준 문장 하나와 그 문장이 쓴 사실 id</summary>
public sealed record SummarySentence(string Text, IReadOnlyList<string> Facts);

/// <summary>검증에서 버린 문장과 이유</summary>
public sealed record RejectedSentence(string Text, string Reason);

/// <summary>검증 결과</summary>
public sealed record SummaryValidation(IReadOnlyList<string> Accepted, IReadOnlyList<RejectedSentence> Rejected) {
    public int Total => Accepted.Count + Rejected.Count;
}

public enum SummarySource { Llm, Template }

/// <summary>요약 생성 최종 결과 (화면에 보여 줄 문장 + 출처 + 시험 기록용 값)</summary>
public sealed record SummaryResult(
    IReadOnlyList<string> Sentences,
    SummarySource Source,
    string Note,          // 템플릿으로 대체한 이유 또는 "검증 통과 n/m"
    TimeSpan Elapsed,
    int Passed,
    int Total,
    IReadOnlyList<RejectedSentence>? Rejected = null) {
    public string Text => string.Join(" ", Sentences);

    /// <summary>버린 문장 목록 (화면 안내 글의 툴팁). 없으면 빈 문자열</summary>
    public string RejectedText => Rejected is { Count: > 0 } r
        ? "검증에서 버린 문장\n" + string.Join("\n", r.Select(x => $"· [{x.Reason}] {x.Text}"))
        : "";
}
