using System.Collections.ObjectModel;
using System.Windows.Threading;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Pages;

namespace DepalAdmin.Feature.Assistant;

/// <summary>
/// 담당: 김초아 — AI 도우미 (현장 관리자가 말로 라인·장치를 조작).
///   - 지시 1건 = 카드 1장: 내 말 → AI 답 → 계획(단계) → [실행]/[취소] → 진행 기록 → 완료·실패·취소
///   - 계획은 LLM이 만들고 실행 여부는 사람이 정한다. 실행 버튼은 작업자 이상만 (비상정지는 확인 없이 에이전트가 바로)
///   - 승인·취소는 작업 기록(IAuditLog)에 남긴다
///   - 승인 대기 중인 계획 수를 탭 배지로
/// </summary>
public partial class AssistantViewModel : ObservableObject, IHasBadge
{
    /// <summary>llm_agent.py의 CONFIRM_SEC와 같게 (넘으면 에이전트가 실행하지 않음)</summary>
    private const int ConfirmSec = 60;
    private const int MaxRows = 100;

    private readonly IAssistantClient _client;
    private readonly Session _session;
    private readonly IAuditLog _audit;
    private readonly Dictionary<string, AssistantRow> _byId = new();
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromSeconds(1) };

    public ObservableCollection<AssistantRow> Rows { get; } = new();

    /// <summary>눌러서 입력칸에 넣는 예시 문장</summary>
    public IReadOnlyList<string> Examples { get; } = new[]
    {
        "라인 돌려", "잠깐 멈춰", "계속해", "오늘 작업 끝내자", "A 몇 개야?",
        "벨트 켜고 5초 뒤에 꺼", "AGV 출고 위치로 보내", "AGV 돌아오게 해",
        "오늘 주문 몇 건이야?", "지금 라인 상황 요약해 줘", "최근 7일 불량 원인 분석해 줘",
    };

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SendCommand))]
    private string _draft = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SendCommand))]
    private bool _isOnline;

    [ObservableProperty] private bool _canOperate;
    [ObservableProperty] private string _status = "";
    [ObservableProperty] private string _permissionHint = "";
    [ObservableProperty] private int _badgeCount;

    public string OnlineText => IsOnline
        ? "AI 도우미 연결됨"
        : "AI 도우미가 꺼져 있음 — 서버 PC에서 start_all.bat으로 켜 주세요";

    /// <summary>새 카드가 생기거나 내용이 늘면 화면을 맨 아래로</summary>
    public event EventHandler? ScrollToEndRequested;

    public AssistantViewModel(IAssistantClient client, Session session, IAuditLog audit)
    {
        _client = client;
        _session = session;
        _audit = audit;

        _client.ReplyReceived += (_, r) => Apply(r);
        _client.OnlineChanged += (_, online) => IsOnline = online;
        _session.Changed += (_, _) => UpdatePermission();
        _timer.Tick += (_, _) => Tick();

        IsOnline = _client.IsOnline;
        UpdatePermission();
        _timer.Start();
        _ = StartClientAsync();
    }

    partial void OnIsOnlineChanged(bool value) => OnPropertyChanged(nameof(OnlineText));

    private async Task StartClientAsync()
    {
        try { await _client.StartAsync(); }
        catch (Exception ex) { Status = $"AI 도우미 연결 시작 실패: {ex.Message}"; }
    }

    private void UpdatePermission()
    {
        CanOperate = _session.Can(Permission.OperateLine);
        PermissionHint = CanOperate ? "" : "보기 전용 계정은 질문과 비상정지만 됩니다. 계획 실행은 작업자 이상 계정으로 로그인하세요.";
        foreach (var row in Rows) row.RefreshCommands();
    }

    // ── 보내기 ─────────────────────────────────────────────

    private bool CanSend() => IsOnline && !string.IsNullOrWhiteSpace(Draft);

    [RelayCommand(CanExecute = nameof(CanSend))]
    private async Task SendAsync()
    {
        var user = _session.User;
        if (user == null) return;

        var text = Draft.Trim();
        var ask = new AssistantAsk { Text = text, ById = user.Id, ByName = user.Name, CanOperate = CanOperate };
        var row = new AssistantRow(ask.ReqId, text, user.Name, ConfirmAsync, () => CanOperate);
        AddRow(row);
        try
        {
            await _client.AskAsync(ask);
            Draft = "";
            Status = "";
        }
        catch (Exception ex)
        {
            row.Finish("failed", $"보내지 못했습니다: {ex.Message}");
            Status = $"보내지 못했습니다: {ex.Message}";
        }
    }

    [RelayCommand]
    private void UseExample(string? text)
    {
        if (!string.IsNullOrWhiteSpace(text)) Draft = text;
    }

    [RelayCommand]
    private void ClearFinished()
    {
        foreach (var row in Rows.Where(r => !r.IsPending && !r.IsBusy).ToList())
        {
            Rows.Remove(row);
            _byId.Remove(row.ReqId);
        }
    }

    private void AddRow(AssistantRow row)
    {
        _byId[row.ReqId] = row;
        Rows.Add(row);
        while (Rows.Count > MaxRows)
        {
            _byId.Remove(Rows[0].ReqId);
            Rows.RemoveAt(0);
        }
        ScrollToEndRequested?.Invoke(this, EventArgs.Empty);
    }

    // ── 승인·취소 ───────────────────────────────────────────

    private async Task ConfirmAsync(AssistantRow row, bool ok)
    {
        var user = _session.User;
        if (user == null || !row.IsPending) return;
        if (ok && !CanOperate) return;                       // 버튼이 꺼져 있지만 한 번 더

        row.MarkAnswered(ok ? "실행 요청 보냄…" : "취소 요청 보냄…");
        UpdateBadge();
        _audit.Write("AI 도우미", $"{(ok ? "계획 실행 승인" : "계획 취소")}: {row.Plan} (지시: {row.Question})");
        try
        {
            await _client.ConfirmAsync(new AssistantConfirm { ReqId = row.ReqId, Ok = ok, ById = user.Id, ByName = user.Name });
        }
        catch (Exception ex)
        {
            row.Finish("failed", $"보내지 못했습니다: {ex.Message}");
        }
    }

    // ── 받기 ─────────────────────────────────────────────

    /// <summary>다른 관리자 PC가 보낸 지시의 답도 같은 토픽으로 오지만, 내 카드에 없는 것은 무시</summary>
    private void Apply(AssistantReply r)
    {
        if (!_byId.TryGetValue(r.ReqId, out var row)) return;
        row.Apply(r, ConfirmSec);
        if (r.Kind == "estop") _audit.Write("AI 도우미", $"말로 비상정지: {row.Question}");
        UpdateBadge();
        ScrollToEndRequested?.Invoke(this, EventArgs.Empty);
    }

    private void Tick()
    {
        var changed = false;
        foreach (var row in Rows.Where(r => r.IsPending))
            changed |= row.Tick();
        if (changed) UpdateBadge();
    }

    private void UpdateBadge() => BadgeCount = Rows.Count(r => r.IsPending);
}

/// <summary>지시 1건 카드</summary>
public partial class AssistantRow : ObservableObject
{
    private readonly Func<AssistantRow, bool, Task> _confirm;
    private readonly Func<bool> _canOperate;
    private DateTime _pendingUntil;

    public AssistantRow(string reqId, string question, string who, Func<AssistantRow, bool, Task> confirm, Func<bool> canOperate)
    {
        ReqId = reqId;
        Question = question;
        Who = who;
        Time = DateTime.Now.ToString("HH:mm:ss");
        _confirm = confirm;
        _canOperate = canOperate;
        ConfirmCommand = new AsyncRelayCommand(() => _confirm(this, true), () => IsPending && _canOperate());
        CancelCommand = new AsyncRelayCommand(() => _confirm(this, false), () => IsPending);
    }

    public string ReqId { get; }
    public string Question { get; }
    public string Who { get; }
    public string Time { get; }

    public IAsyncRelayCommand ConfirmCommand { get; }
    public IAsyncRelayCommand CancelCommand { get; }

    public ObservableCollection<string> Steps { get; } = new();
    public ObservableCollection<string> Warnings { get; } = new();
    public ObservableCollection<string> Log { get; } = new();

    [ObservableProperty] private string _answer = "";
    [ObservableProperty] private string _plan = "";

    /// <summary>thinking / answer / plan / running / done / failed / cancelled / estop</summary>
    [ObservableProperty] private string _state = "thinking";

    [ObservableProperty] private string _stateText = "보내는 중…";

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(IsBusy))]
    private bool _isPending;

    [ObservableProperty] private int _remainSec;

    /// <summary>답을 기다리거나 실행 중 (지우기 대상 아님)</summary>
    public bool IsBusy => IsPending || State is "thinking" or "running";

    partial void OnIsPendingChanged(bool value) => RefreshCommands();
    partial void OnStateChanged(string value) => OnPropertyChanged(nameof(IsBusy));

    public void RefreshCommands()
    {
        ConfirmCommand.NotifyCanExecuteChanged();
        CancelCommand.NotifyCanExecuteChanged();
    }

    public void Apply(AssistantReply r, int confirmSec)
    {
        switch (r.Kind)
        {
            case "thinking":
                IsPending = false;
                State = "thinking";
                StateText = r.Text;
                break;
            case "answer":
                IsPending = false;
                SetAnswer(r);
                State = "answer";
                StateText = "답변";
                break;
            case "plan":
                SetAnswer(r);
                State = "plan";
                _pendingUntil = DateTime.Now.AddSeconds(confirmSec);
                RemainSec = confirmSec;
                StateText = $"실행 확인 대기 ({RemainSec}초)";
                IsPending = true;
                break;
            case "estop":
                IsPending = false;
                SetAnswer(r);
                State = "estop";
                StateText = "비상정지 보냄";
                break;
            case "progress":
                Log.Add(r.Text);
                if (State != "estop") { State = "running"; StateText = "실행 중"; }
                break;
            case "done":
            case "failed":
            case "cancelled":
                Finish(r.Kind, r.Text);
                break;
        }
    }

    private void SetAnswer(AssistantReply r)
    {
        Answer = r.Text;
        Plan = r.Plan;
        Steps.Clear();
        foreach (var s in r.Steps) Steps.Add(s);
        Warnings.Clear();
        foreach (var w in r.Warnings) Warnings.Add(w);
    }

    public void MarkAnswered(string text)
    {
        IsPending = false;
        State = "running";
        StateText = text;
    }

    public void Finish(string kind, string text)
    {
        IsPending = false;
        if (text != "") Log.Add(text);
        var wasEstop = State == "estop";
        // 실패 뒤 에이전트가 다시 계획하면 thinking → plan이 이어서 와서 카드가 다시 승인 대기로 바뀐다
        State = kind;
        StateText = kind switch
        {
            "done" => wasEstop ? "비상정지 완료" : "완료",
            "failed" => "실패",
            _ => "취소됨",
        };
    }

    /// <summary>1초마다: 승인 대기 남은 시간. 시간이 다 되면 버튼을 끔 → true</summary>
    public bool Tick()
    {
        RemainSec = Math.Max(0, (int)Math.Ceiling((_pendingUntil - DateTime.Now).TotalSeconds));
        if (RemainSec > 0)
        {
            StateText = $"실행 확인 대기 ({RemainSec}초)";
            return false;
        }
        IsPending = false;
        State = "cancelled";
        StateText = "시간 초과 — 다시 지시해 주세요";
        return true;
    }
}
