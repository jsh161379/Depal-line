using DepalAdmin.Core.Messaging;

namespace DepalAdmin.Feature.Assistant;

/// <summary>
/// AI 도우미 토픽 (server/llm_agent.py 머리말과 같아야 함). JSON은 Json.Options(snake_case).
///   llm/ask      관리자 프로그램 → 에이전트   작업자의 말
///   llm/reply    에이전트 → 관리자 프로그램   생각 중 / 답 / 실행 확인 요청 / 진행 / 완료·실패·취소
///   llm/confirm  관리자 프로그램 → 에이전트   계획 실행 승인·취소 (작업자 이상만)
///   status/llm   에이전트 online / offline (retained, LWT)
/// </summary>
public static class AssistantTopics
{
    public const string Ask = "llm/ask";
    public const string Reply = "llm/reply";
    public const string Confirm = "llm/confirm";
    public const string Status = "status/llm";
}

public sealed class AssistantAsk
{
    public string ReqId { get; set; } = Guid.NewGuid().ToString("N");
    public string Text { get; set; } = "";
    public string ById { get; set; } = "";
    public string ByName { get; set; } = "";

    /// <summary>false면 에이전트가 계획만 보여 주고 실행 확인을 받지 않는다 (비상정지는 예외)</summary>
    public bool CanOperate { get; set; }

    public string Ts { get; set; } = Json.Now();
}

public sealed class AssistantReply
{
    public string ReqId { get; set; } = "";

    /// <summary>thinking / answer / plan / estop / progress / done / failed / cancelled</summary>
    public string Kind { get; set; } = "";

    public string Text { get; set; } = "";
    public string Plan { get; set; } = "";
    public List<string> Steps { get; set; } = new();
    public List<string> Warnings { get; set; } = new();
    public string Ts { get; set; } = "";
}

public sealed class AssistantConfirm
{
    public string ReqId { get; set; } = "";
    public bool Ok { get; set; }
    public string ById { get; set; } = "";
    public string ByName { get; set; } = "";
    public string Ts { get; set; } = Json.Now();
}

/// <summary>AI 도우미 창구. 이벤트는 UI 스레드에서 불린다.</summary>
public interface IAssistantClient
{
    event EventHandler<AssistantReply>? ReplyReceived;

    /// <summary>에이전트 프로그램이 켜져 있는지 (status/llm)</summary>
    event EventHandler<bool>? OnlineChanged;

    bool IsOnline { get; }

    Task StartAsync(CancellationToken ct = default);
    Task AskAsync(AssistantAsk ask, CancellationToken ct = default);
    Task ConfirmAsync(AssistantConfirm confirm, CancellationToken ct = default);
}
