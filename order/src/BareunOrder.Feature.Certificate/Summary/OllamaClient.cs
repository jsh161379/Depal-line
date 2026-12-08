using System.Net.Http;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] Ollama /api/chat 호출 — 담당: 유동호.
/// 요약 기능 전용이라 이 폴더에 둔다. 팀 공용 LLM 호출 코드가 생기면 그쪽으로 바꾸면 된다.
/// </summary>
public static class OllamaClient {
    private static readonly HttpClient Http = new() { Timeout = Timeout.InfiniteTimeSpan };   // 시간 제한은 호출마다 토큰으로

    /// <summary>출력 형식을 고정하는 JSON 스키마 (Ollama 구조화 출력)</summary>
    private static readonly JsonNode Schema = JsonNode.Parse("""
{"type":"object","properties":{"sentences":{"type":"array","items":{"type":"object",
 "properties":{"text":{"type":"string"},"facts":{"type":"array","items":{"type":"string"}}},
 "required":["text","facts"]}}},"required":["sentences"]}
""")!;

    public sealed record ChatMessage(string Role, string Content);

    /// <summary>메시지를 보내고 응답 본문(message.content)을 돌려준다. 연결 실패·시간 초과는 예외로 올린다.</summary>
    public static async Task<string> ChatAsync(IEnumerable<ChatMessage> messages, CancellationToken ct) {
        var body = new JsonObject {
            ["model"] = PeriodSummaryOptions.Model,
            ["stream"] = false,
            ["format"] = Schema.DeepClone(),
            ["keep_alive"] = "10m",
            ["options"] = new JsonObject { ["temperature"] = 0 },
            ["messages"] = new JsonArray(messages
                .Select(m => (JsonNode)new JsonObject { ["role"] = m.Role, ["content"] = m.Content })
                .ToArray()),
        };

        using var content = new StringContent(body.ToJsonString(), Encoding.UTF8, "application/json");
        using var res = await Http.PostAsync($"{PeriodSummaryOptions.OllamaUrl}/api/chat", content, ct).ConfigureAwait(false);
        var text = await res.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        if (!res.IsSuccessStatusCode)
            throw new InvalidOperationException($"Ollama 응답 오류 {(int)res.StatusCode}: {Short(text)}");

        using var doc = JsonDocument.Parse(text);
        return doc.RootElement.TryGetProperty("message", out var msg) && msg.TryGetProperty("content", out var c)
            ? c.GetString() ?? ""
            : "";
    }

    private static string Short(string s) => s.Length <= 120 ? s : s[..120] + "…";
}
