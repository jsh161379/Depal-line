using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] LLM 응답 검증 — 담당: 유동호.
/// 문장 단위로 검사해서 틀린 문장만 버린다 (설계 초안 5번).
/// LLM이 만든 숫자는 믿지 않고, 그 문장이 쓴 사실 문구에 있는 숫자만 허용한다.
/// </summary>
public static class PeriodSummaryValidator {
    private static readonly Regex NumberRx = new(@"\d+(?:,\d{3})*(?:\.\d+)?", RegexOptions.Compiled);

    private static readonly string[] UpWords = { "늘었", "늘어", "증가", "상승", "많아졌", "높아졌" };
    private static readonly string[] DownWords = { "줄었", "줄어", "감소", "하락", "적어졌", "낮아졌" };
    private static readonly string[] CompareWords = { "대비", "보다", "늘었", "늘어", "줄었", "줄어", "증가", "감소", "상승", "하락", "전일", "전주", "전월", "지난달", "직전" };
    private static readonly string[] BannedWords = { "때문", "로 인해", "덕분", "예상", "전망", "것으로 보", "보인다", "할 것", "추정", "판단됩니다", "상당", "대부분", "원인", "보여", "효율", "절반", "변동이 있", "유지", "꾸준", "노력", "만족", "반영", "견인", "성과", "모두", "모든", "전부" };
    private static readonly Regex SomeRx = new(@"(?<![0-9가-힣])일부", RegexOptions.Compiled);           // "일부 고객" (단, "23일부터"는 제외)

    /// <summary>LLM 응답 문자열 → 문장 목록. 형식이 틀리면 false.</summary>
    public static bool TryParse(string? json, out List<SummarySentence> sentences) {
        sentences = new List<SummarySentence>();
        if (string.IsNullOrWhiteSpace(json)) return false;

        // 코드 블록 표시(```json …```)가 붙어 오는 경우만 걷어낸다
        var text = json.Trim();
        if (text.StartsWith("```")) {
            var start = text.IndexOf('{');
            var end = text.LastIndexOf('}');
            if (start < 0 || end <= start) return false;
            text = text[start..(end + 1)];
        }

        try {
            using var doc = JsonDocument.Parse(text);
            if (!doc.RootElement.TryGetProperty("sentences", out var arr) || arr.ValueKind != JsonValueKind.Array)
                return false;
            foreach (var item in arr.EnumerateArray()) {
                if (item.ValueKind != JsonValueKind.Object) continue;
                var t = item.TryGetProperty("text", out var tv) && tv.ValueKind == JsonValueKind.String ? tv.GetString() ?? "" : "";
                var ids = new List<string>();
                if (item.TryGetProperty("facts", out var fv) && fv.ValueKind == JsonValueKind.Array)
                    ids.AddRange(fv.EnumerateArray().Where(x => x.ValueKind == JsonValueKind.String).Select(x => x.GetString()!.Trim()));
                sentences.Add(new SummarySentence(t.Trim(), ids));
            }
            return sentences.Count > 0;
        } catch (JsonException) {
            return false;
        }
    }

    /// <summary>문장마다 규칙을 검사해 통과한 문장과 버린 문장(이유 포함)을 나눈다.</summary>
    public static SummaryValidation Validate(IReadOnlyList<SummarySentence> sentences, SummaryInput input) {
        var accepted = new List<string>();
        var rejected = new List<RejectedSentence>();
        var byId = input.Facts.ToDictionary(f => f.Id, StringComparer.OrdinalIgnoreCase);
        var periodNumbers = Numbers(input.Period.Range).Concat(Numbers(input.Period.PreviousRange)).ToHashSet();

        foreach (var raw in sentences) {
            // 숫자 앞 "약·대략"은 그대로 둔다 (12/8 결정). 숫자는 사실 목록과 같은지 아래에서 검사.
            var s = raw;
            var reason = Check(s, input, byId, periodNumbers);
            if (reason == null && accepted.Count >= input.Sentences)
                reason = "문장 수 초과";
            if (reason == null) accepted.Add(s.Text);
            else rejected.Add(new RejectedSentence(raw.Text, reason));
        }
        return new SummaryValidation(accepted, rejected);
    }

    private static string? Check(SummarySentence s, SummaryInput input, Dictionary<string, SummaryFact> byId, HashSet<string> periodNumbers) {
        var text = s.Text;
        if (string.IsNullOrWhiteSpace(text)) return "빈 문장";
        if (text.Length > PeriodSummaryOptions.MaxSentenceLength) return "길이 초과";
        if (s.Facts.Count == 0) return "사실 id 없음";

        var used = new List<SummaryFact>();
        foreach (var id in s.Facts) {
            if (!byId.TryGetValue(id, out var f)) return $"없는 사실 id ({id})";
            used.Add(f);
        }

        // 숫자: 이 문장이 쓴 사실 문구 + 기간 날짜에 있는 숫자만 허용
        var allowed = new HashSet<string>(periodNumbers);
        foreach (var f in used) {
            foreach (var n in Numbers(f.Value)) allowed.Add(n);
            if (input.Period.HasPrevious && f.Change != null)
                foreach (var n in Numbers(f.Change)) allowed.Add(n);
            if (f.Label.Contains("1위")) allowed.Add("1");
        }
        foreach (var n in Numbers(text))
            if (!allowed.Contains(n)) return $"입력에 없는 숫자 ({n})";

        // 숫자 없는 문장 금지 — 사실은 모두 숫자라 숫자 없는 문장은 근거 확인이 안 됨 (12/8 시험: "출고된 주문은 모두 미출고")
        if (!text.Any(char.IsAsciiDigit)) return "숫자 없는 문장";

        // 비교 자료가 없으면 비교 표현 금지
        if (!input.Period.HasPrevious && ContainsAny(text, CompareWords)) return "비교 자료 없음인데 비교 표현";

        // 증감 방향: 이 문장이 쓴 사실의 방향이 하나로 같을 때만 검사 (섞이면 건너뜀)
        var dirs = used.Where(f => f.Change != null && f.Dir != FactDir.None).Select(f => f.Dir).Distinct().ToList();
        if (input.Period.HasPrevious && dirs.Count == 1) {
            var up = ContainsAny(text, UpWords);
            var down = ContainsAny(text, DownWords);
            switch (dirs[0]) {
                case FactDir.Up when down: return "방향 틀림 (늘었는데 줄었다고 씀)";
                case FactDir.Down when up: return "방향 틀림 (줄었는데 늘었다고 씀)";
                case FactDir.Same when up || down: return "방향 틀림 (변동 없음인데 증감으로 씀)";
            }
        }

        if (ContainsAny(text, BannedWords)) return "원인 추정·전망·해석 표현";
        if (SomeRx.IsMatch(text)) return "원인 추정·전망·해석 표현";
        return null;
    }


    /// <summary>문자열 속 숫자를 쉼표를 뺀 표준 문자열로 뽑는다 ("1,245,000원" → "1245000", "10.30" → "10.3")</summary>
    public static IEnumerable<string> Numbers(string? text) {
        if (string.IsNullOrEmpty(text)) yield break;
        foreach (Match m in NumberRx.Matches(text)) {
            var raw = m.Value.Replace(",", "");
            yield return decimal.TryParse(raw, NumberStyles.Number, CultureInfo.InvariantCulture, out var d)
                ? d.ToString("0.############", CultureInfo.InvariantCulture)
                : raw;
        }
    }

    private static bool ContainsAny(string text, string[] words) => words.Any(text.Contains);
}
