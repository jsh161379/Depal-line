using System.Windows;

namespace DepalAdmin.Feature.Assistant;

/// <summary>
/// 브로커·LLM 없이 화면을 만들 수 있게 하는 가짜 (settings UseFakeMqtt = true).
/// 말에 든 낱말로 대충 흉내만 낸다: "위험" → 비상정지, "몇·어때" → 답, 그 밖 → 계획 + 실행 확인.
/// </summary>
public sealed class FakeAssistantClient : IAssistantClient
{
    private readonly Dictionary<string, string> _pendingPlan = new();

    public event EventHandler<AssistantReply>? ReplyReceived;
    public event EventHandler<bool>? OnlineChanged;

    public bool IsOnline { get; private set; }

    public Task StartAsync(CancellationToken ct = default)
    {
        IsOnline = true;
        Raise(() => OnlineChanged?.Invoke(this, true));
        return Task.CompletedTask;
    }

    public async Task AskAsync(AssistantAsk ask, CancellationToken ct = default)
    {
        Send(ask.ReqId, "thinking", "생각하는 중…");
        await Task.Delay(800, ct);

        if (ask.Text.Contains("위험"))
        {
            Send(ask.ReqId, "estop", "급한 말이라 바로 비상정지합니다.", "estop");
            await Task.Delay(300, ct);
            Send(ask.ReqId, "done", "계획 완료");
            return;
        }
        if (ask.Text.Contains("몇") || ask.Text.Contains("어때") || ask.Text.Contains("요약") || ask.Text.Contains("분석"))
        {
            // 실제 에이전트(v9)처럼 답 문장 뒤에 코드가 계산한 근거 줄을 붙인다
            Send(ask.ReqId, "answer", "(가짜) 이번 회차는 A 3개, 전압 불량 1개입니다.\n\n근거\n"
                + "· 라인 상태: 운전, 회차 20261208-093015-a3f9\n"
                + "· 이번 회차 판정 4개: A 3개, 전압 불량 1개 (A 비율 75%)");
            return;
        }
        var plan = ask.Text.Contains("벨트") ? "belt_on → wait 5초 → belt_off" : "start";
        if (!ask.CanOperate)
        {
            Send(ask.ReqId, "answer", $"{plan} 하겠습니다. (실행은 작업자 이상 계정만 할 수 있습니다)", plan);
            return;
        }
        _pendingPlan[ask.ReqId] = plan;
        var warnings = plan.StartsWith("belt") ? new List<string> { "장치가 직접 움직입니다: belt_on, belt_off — 주변에 사람·물건이 없는지 확인" } : new();
        Send(ask.ReqId, "plan", $"{plan} 하겠습니다.", plan, warnings);
    }

    public async Task ConfirmAsync(AssistantConfirm confirm, CancellationToken ct = default)
    {
        if (!_pendingPlan.Remove(confirm.ReqId, out var plan))
        {
            Send(confirm.ReqId, "cancelled", "확인할 계획이 없습니다 (이미 처리됨)");
            return;
        }
        if (!confirm.Ok)
        {
            Send(confirm.ReqId, "cancelled", $"{confirm.ByName}님이 취소했습니다");
            return;
        }
        Send(confirm.ReqId, "progress", $"{confirm.ByName}님이 실행을 승인했습니다");
        var steps = plan.Split(" → ");
        for (var i = 0; i < steps.Length; i++)
        {
            await Task.Delay(500, ct);
            Send(confirm.ReqId, "progress", $"{i + 1}/{steps.Length} 확인: {steps[i]} 완료");
        }
        Send(confirm.ReqId, "done", "계획 완료");
    }

    private void Send(string reqId, string kind, string text, string plan = "", List<string>? warnings = null)
    {
        var reply = new AssistantReply
        {
            ReqId = reqId, Kind = kind, Text = text, Plan = plan,
            Steps = plan == "" ? new() : plan.Split(" → ").ToList(),
            Warnings = warnings ?? new(),
        };
        Raise(() => ReplyReceived?.Invoke(this, reply));
    }

    private static void Raise(Action action)
    {
        var d = Application.Current?.Dispatcher;
        if (d == null || d.CheckAccess()) action();
        else d.InvokeAsync(action);
    }
}
