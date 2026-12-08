using System.Diagnostics;
using System.Net.Http;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] 요약 생성 흐름 — 담당: 유동호.
/// 사실 목록 → Ollama → 검증 → (실패 시) 템플릿. 어떤 경우에도 예외를 밖으로 내지 않고 결과를 돌려준다.
/// </summary>
public static class PeriodSummaryGenerator {
    public static async Task<SummaryResult> GenerateAsync(SummaryInput input, CancellationToken ct) {
        var sw = Stopwatch.StartNew();

        if (input.NoOrders) return Template(input, "선택 기간 주문 0건 — LLM 호출 안 함", sw);
        if (!PeriodSummaryOptions.Enabled) return Template(input, "요약 기능 꺼짐", sw);

        using var timeout = CancellationTokenSource.CreateLinkedTokenSource(ct);
        timeout.CancelAfter(PeriodSummaryOptions.Timeout);

        // 비교 자료가 없으면 비교 없는 예시를 보여 주고 안내를 한 줄 더 붙인다 (12/8 시험: 예시 말투를 따라 "지난달 대비"를 지어냄)
        var hasPrev = input.Period.HasPrevious;
        var messages = new List<OllamaClient.ChatMessage> {
            new("system", PeriodSummaryPrompt.System),
            new("user", hasPrev ? PeriodSummaryPrompt.ExampleInput : PeriodSummaryPrompt.ExampleInputNoPrevious),
            new("assistant", hasPrev ? PeriodSummaryPrompt.ExampleOutput : PeriodSummaryPrompt.ExampleOutputNoPrevious),
            new("user", (hasPrev ? "" : PeriodSummaryPrompt.NoPreviousNote) + input.ToLlmJson()),
        };

        try {
            var reply = await OllamaClient.ChatAsync(messages, timeout.Token).ConfigureAwait(false);
            if (!PeriodSummaryValidator.TryParse(reply, out var sentences)) {
                // 형식 오류 → 1회만 다시 요청
                messages.Add(new("assistant", reply));
                messages.Add(new("user", PeriodSummaryPrompt.Retry));
                reply = await OllamaClient.ChatAsync(messages, timeout.Token).ConfigureAwait(false);
                if (!PeriodSummaryValidator.TryParse(reply, out sentences))
                    return Template(input, "LLM 응답 형식 오류 (재시도 후)", sw);
            }

            var v = PeriodSummaryValidator.Validate(sentences, input);
            foreach (var r in v.Rejected)
                Debug.WriteLine($"[LLM 요약] 버림: {r.Reason} — {r.Text}");

            // 통과 문장 부족 → 버린 이유를 알려 주고 1회만 다시 요청 (12/8 시험: "전월 대비"를 지어내 템플릿으로 자주 넘어감)
            if (v.Accepted.Count < PeriodSummaryOptions.MinSentences) {
                var first = v;
                messages.Add(new("assistant", reply));
                messages.Add(new("user", Feedback(first, hasPrev)));
                reply = await OllamaClient.ChatAsync(messages, timeout.Token).ConfigureAwait(false);
                v = PeriodSummaryValidator.TryParse(reply, out sentences)
                    ? PeriodSummaryValidator.Validate(sentences, input)
                    : new SummaryValidation(Array.Empty<string>(), Array.Empty<RejectedSentence>());
                foreach (var r in v.Rejected)
                    Debug.WriteLine($"[LLM 요약] 재시도 버림: {r.Reason} — {r.Text}");

                if (v.Accepted.Count < PeriodSummaryOptions.MinSentences) {
                    var all = first.Rejected.Concat(v.Rejected).ToList();
                    return Template(input, $"검증 통과 문장 부족 (재시도 후 {v.Accepted.Count}/{v.Total})", sw, v.Accepted.Count, v.Total, all);
                }
            }

            sw.Stop();
            return new SummaryResult(v.Accepted, SummarySource.Llm,
                $"검증 통과 {v.Accepted.Count}/{v.Total}", sw.Elapsed, v.Accepted.Count, v.Total, v.Rejected);
        } catch (OperationCanceledException) when (!ct.IsCancellationRequested) {
            return Template(input, $"LLM 응답 시간 초과 ({PeriodSummaryOptions.Timeout.TotalSeconds:0}초)", sw);
        } catch (HttpRequestException) {
            return Template(input, "Ollama 연결 안 됨", sw);
        } catch (OperationCanceledException) {
            throw;   // 사용자가 기간을 바꿔 취소한 경우만 위로 (화면이 무시)
        } catch (Exception ex) {
            Debug.WriteLine($"[LLM 요약] 오류: {ex}");
            return Template(input, "LLM 호출 오류", sw);
        }
    }

    /// <summary>재요청 안내 — 버린 문장과 이유를 그대로 보여 준다</summary>
    private static string Feedback(SummaryValidation v, bool hasPrev) {
        var sb = new System.Text.StringBuilder();
        sb.AppendLine("아래 문장은 규칙 위반이라 버렸다. 같은 입력으로 다시 작성하라.");
        foreach (var r in v.Rejected) sb.AppendLine($"- [{r.Reason}] {r.Text}");
        if (!hasPrev) sb.AppendLine("지난 기간 자료가 없다. \"전월·지난달·전주 대비\", \"증가\", \"감소\", \"상승\" 같은 비교 표현을 절대 쓰지 마라.");
        sb.AppendLine("facts에 있는 숫자만 그대로 쓰고, 해석·평가 없이 사실만 쓴다. 형식은 처음과 같은 JSON.");
        return sb.ToString();
    }

    private static SummaryResult Template(SummaryInput input, string why, Stopwatch sw, int passed = 0, int total = 0,
        IReadOnlyList<RejectedSentence>? rejected = null) {
        sw.Stop();
        return new SummaryResult(PeriodSummaryTemplate.Build(input), SummarySource.Template, why, sw.Elapsed, passed, total, rejected);
    }
}
