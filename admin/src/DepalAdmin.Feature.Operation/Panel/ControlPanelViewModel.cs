using System.Windows;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using DepalAdmin.Core;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Messaging;
using DepalAdmin.Core.Models;

namespace DepalAdmin.Feature.Operation.Panel;

/// <summary>
/// 담당: 유동호 — 라인 조작 버튼 패널 (김초아의 라인 현황 화면 오른쪽에 들어감).
/// 받는 것: server/line (mode, step, message), server/events (시작·해제 거부, 장비 이상)
/// 보내는 것: ui/cmd (start, pause, resume, stop, skip, reset)
/// </summary>
public partial class ControlPanelViewModel : ObservableObject {
    private readonly ILineClient _client;
    private readonly Session _session;

    private string? _eventAlertGuide;
    private string _eventAlertLevel = "warn";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(StartCommand), nameof(PauseCommand), nameof(ResumeCommand),
                                nameof(StopCommand), nameof(SkipCommand), nameof(ResetCommand))]
    private string _mode = "idle";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(PauseCommand), nameof(ResumeCommand),
                                nameof(StopCommand), nameof(SkipCommand), nameof(ResetCommand))]
    private string? _step;

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(StartCommand), nameof(PauseCommand), nameof(ResumeCommand),
                                nameof(StopCommand), nameof(SkipCommand), nameof(ResetCommand))]
    private bool _canOperate;

    /// <summary>현재 상태·단계 요약 및 서버 안내 메시지 (이상·대기 시 표시)</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(SkipCommand))]
    private string _statusGuide = "";

    /// <summary>StatusToBrush / StatusToFill 변환기용 상태 키 (neutral / warn / alarm)</summary>
    [ObservableProperty] private string _statusLevel = "neutral";

    [ObservableProperty] private string _permissionHint = "";
    [ObservableProperty] private string _commandResult = "";
    [ObservableProperty] private bool _resumeReady;
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(StartCommand), nameof(ResumeCommand), nameof(SkipCommand), nameof(ResetCommand))]
    [NotifyPropertyChangedFor(nameof(ResetLabel))]
    private bool _armRecoveryRequired;

    public string ResetLabel => ArmRecoveryRequired && Mode != "estop" ? "로봇팔 복구" : "비상정지 해제";
    partial void OnModeChanged(string value) => OnPropertyChanged(nameof(ResetLabel));

    public ControlPanelViewModel(ILineClient client, Session session) {
        _client = client;
        _session = session;

        _client.LineStatusReceived += (_, line) => ApplyLineStatus(line);
        _client.EventReceived += (_, ev) => ApplyLineEvent(ev);
        _session.Changed += (_, _) => UpdatePermission();

        if (_client.LastLine != null)
            ApplyLineStatus(_client.LastLine);
        else
            UpdateStatusGuide(null);

        UpdatePermission();
    }

    private void UpdatePermission() {
        CanOperate = _session.Can(Permission.OperateLine);
        PermissionHint = CanOperate ? "" : "보기 전용 계정이라 비상정지만 쓸 수 있습니다.";
    }

    private void ApplyLineStatus(LineStatus line) {
        var modeChanged = Mode != line.Mode;
        var stepChanged = Step != line.Step;

        // 새 동작 상태로 전환되거나 비상정지·해제 진입 시 이전 이벤트 경고를 정리
        if ((modeChanged && line.Mode is "idle" or "running" or "draining" or "estop") ||
            (stepChanged && line.Step == "reset")) {
            _eventAlertGuide = null;
        }

        Mode = line.Mode;
        Step = line.Step;
        ResumeReady = line.ResumeReady;
        ArmRecoveryRequired = line.ArmRecoveryRequired;
        UpdateStatusGuide(line.Message);
    }

    private void UpdateStatusGuide(string? lineMessage) {
        // 1) 비상정지 해제 진행 중 안내를 최우선으로 표시
        if (Mode == "estop" && Step == "reset") {
            StatusLevel = "alarm";
            StatusGuide = "비상정지 해제 및 원점 복귀 중입니다. 잠시 기다려 주세요.";
            return;
        }

        // 2) start 거부 · 해제 거부 · ARM2_FAILED 등 이벤트 경고는 주기 갱신에 덮이지 않게 유지
        if (!string.IsNullOrWhiteSpace(_eventAlertGuide)) {
            StatusLevel = _eventAlertLevel;
            StatusGuide = _eventAlertGuide;
            return;
        }

        if (Mode == "estop") {
            StatusLevel = "alarm";
            StatusGuide = !string.IsNullOrWhiteSpace(lineMessage)
                ? lineMessage
                : "비상정지 상태 — 물리 비상정지 버튼을 돌려 복귀시킨 뒤 [비상정지 해제]를 누르세요.";
            return;
        }

        if (Mode == "paused") {
            StatusLevel = "warn";
            if (!string.IsNullOrWhiteSpace(lineMessage))
                StatusGuide = lineMessage;
            else if (Step == "wait_operator")
                StatusGuide = "작업자 확인 대기 — [재개]로 다시 시도하거나 [건너뛰기] / [회차 종료]를 선택하세요.";
            else
                StatusGuide = "일시정지 상태 — 현장 확인 후 [재개] 또는 [회차 종료]를 누르세요.";
            return;
        }

        if (Mode == "draining") {
            StatusLevel = "warn";
            StatusGuide = !string.IsNullOrWhiteSpace(lineMessage)
                ? lineMessage
                : "마무리 중 — 새 건전지를 올리지 않고 벨트 위 건전지를 모두 분류한 뒤 종료합니다.";
            return;
        }

        // idle 또는 running 상태에서 서버가 남긴 안내/경고 메시지 표시 (ISA-101: 정상은 neutral 무채색)
        if (!string.IsNullOrWhiteSpace(lineMessage)) {
            StatusLevel = Mode == "idle" &&
                          (ArmRecoveryRequired || lineMessage.Contains("실패") || lineMessage.Contains("못해") || lineMessage.Contains("이상"))
                ? "warn"
                : "neutral";
            StatusGuide = lineMessage;
            return;
        }

        StatusLevel = "neutral";
        StatusGuide = "";
    }

    private void ApplyLineEvent(LineEvent ev) {
        // 컨트롤러·장비에서 발생한 시작 거부, 비상정지 버튼 미복귀 해제 거부, 로봇팔2 분류 실패(ARM2_FAILED) 등을 즉시 하단에 표시
        if (ev.Level is "WARN" or "ERROR" &&
            (ev.Device is "controller" or "arm1" or "mega" || ev.Message.Contains("거부") || ev.Message.Contains("실패"))) {
            CommandResult = $"{DateTime.Now:HH:mm:ss}  [{Labels.Level(ev.Level)}] {ev.Message}";

            // 시작 거부·해제 거부·ARM2_FAILED는 server/line 주기 갱신에도 유지되도록 별도 보관
            if (ev.Message.Contains("start 거부") ||
                ev.Message.Contains("해제 거부") ||
                ev.Message.Contains("ARM2_FAILED", StringComparison.OrdinalIgnoreCase)) {
                _eventAlertLevel = ev.Level == "ERROR" ? "alarm" : "warn";
                _eventAlertGuide = ev.Message;
                UpdateStatusGuide(_client.LastLine?.Message);
            }
        }
    }

    // ── 버튼 명령 및 상태별 활성(CanExecute) 조건 (line_controller.py 규약 일치) ──

    [RelayCommand(CanExecute = nameof(CanStart))]
    private Task StartAsync() => SendAsync(UiActions.Start, "시작");

    [RelayCommand(CanExecute = nameof(CanPause))]
    private Task PauseAsync() => SendAsync(UiActions.Pause, "일시정지");

    [RelayCommand(CanExecute = nameof(CanResume))]
    private Task ResumeAsync() =>
        !ResumeReady || Confirm("비상정지 뒤 작업을 이어서 진행합니다.\n\n" +
                                "1. 비상정지 버튼이 완전히 복귀됐나요?\n" +
                                "2. 로봇팔·벨트 주변에 사람이나 장애물이 없나요?\n" +
                                "3. 정지 중 로봇팔이나 퍽의 위치를 바꾸지 않았나요?\n\n" +
                                "확인을 누르면 로봇팔과 벨트가 움직일 수 있습니다.")
            ? SendAsync(UiActions.Resume, ResumeReady ? "비상정지 뒤 재개" : "재개")
            : Task.CompletedTask;

    [RelayCommand(CanExecute = nameof(CanStop))]
    private Task StopAsync() =>
        Confirm(Step == "resume_blocked"
            ? "이어가기를 취소하고 회차를 끝냅니다.\n로봇팔이 움직이거나 집게가 열릴 수 있습니다. 현장에서 퍽과 장비 상태를 확인했나요?"
            : "지금 회차를 끝냅니다.\n새 건전지는 더 올리지 않고, 벨트 위에 있는 건전지까지만 모두 분류한 뒤 멈춥니다.")
            ? SendAsync(UiActions.Stop, "회차 종료")
            : Task.CompletedTask;

    [RelayCommand(CanExecute = nameof(CanSkip))]
    private Task SkipAsync() =>
        Confirm("집기에 실패한 이번 건전지를 건너뛰고 다음 칸으로 넘어갑니다.\n건너뛴 건전지는 결과 기록이 남지 않습니다. 계속할까요?")
            ? SendAsync(UiActions.Skip, "건너뛰기")
            : Task.CompletedTask;

    [RelayCommand(CanExecute = nameof(CanReset))]
    private Task ResetAsync() {
        if (Mode == "idle" && ArmRecoveryRequired)
            return Confirm("로봇팔을 복구합니다. 팔이 움직이거나 집게가 열려 퍽이 떨어질 수 있습니다.\n" +
                           "로봇팔 이동 경로와 집게 주변에 사람이 없는지 확인했나요?")
                ? SendAsync(UiActions.Reset, "로봇팔 복구")
                : Task.CompletedTask;
        return Confirm("비상정지를 해제합니다. 빈손인 로봇팔은 원점으로 움직일 수 있습니다.\n" +
                "퍽을 쥔 로봇팔은 상태만 확인하며, 이 명령만으로 작업을 재개하지 않습니다.\n\n" +
                "1. 물리 비상정지 버튼을 돌려 복귀(해제)시켰나요?\n" +
                "   (버튼이 눌려 있으면 서버에서 해제가 거부됩니다)\n" +
                "2. 로봇팔 이동 경로와 벨트 주변에 사람이 없나요?\n" +
                "3. 이어가기 기능을 사용 중이면 벨트 위 퍽을 그대로 두었나요?")
            ? SendAsync(UiActions.Reset, "비상정지 해제")
            : Task.CompletedTask;
    }

    // 1) 시작: 대기(idle) 상태에서만 가능 (장비 이상 시 서버가 거부 이벤트 반환)
    private bool CanStart() => CanOperate && Mode == "idle" && !ArmRecoveryRequired;

    // 2) 일시정지: 가동 중(running) 또는 마무리 중(draining)에 가능
    private bool CanPause() => CanOperate && Mode is "running" or "draining";

    // 3) 재개: 일시정지(paused) 상태에서 가능 (일반 일시정지 및 wait_operator 재시도 모두 포함)
    private bool CanResume() => CanOperate && Mode == "paused" && !ArmRecoveryRequired;

    // 4) 회차 종료: 가동 중(running) 또는 일시정지(paused) 상태에서 가능 (이미 draining 중이면 불필요)
    private bool CanStop() =>
        CanOperate && (Mode is "running" or "paused" || (Mode == "estop" && Step == "resume_blocked"));

    // 5) 건너뛰기: 작업자 선택 대기(paused + wait_operator)에서만 활성 (로봇팔 2 분류 실패 ARM2_FAILED는 제외)
    private bool CanSkip() =>
        CanOperate && Mode == "paused" && Step == "wait_operator" && !ArmRecoveryRequired &&
        !StatusGuide.Contains("ARM2_FAILED", StringComparison.OrdinalIgnoreCase);

    private bool CanReset() =>
        CanOperate && Step is not ("reset" or "resume_blocked") &&
        (Mode == "estop" || (Mode == "idle" && ArmRecoveryRequired));

    private static bool Confirm(string text) =>
        MessageBox.Show(text, "확인", MessageBoxButton.OKCancel, MessageBoxImage.Question) == MessageBoxResult.OK;

    private async Task SendAsync(string action, string name) {
        try {
            _eventAlertGuide = null;
            await _client.SendCommandAsync(action);
            CommandResult = $"{DateTime.Now:HH:mm:ss}  {name} 명령을 보냈습니다.";
            UpdateStatusGuide(_client.LastLine?.Message);
        } catch (Exception ex) {
            CommandResult = $"{DateTime.Now:HH:mm:ss}  {name} 실패: {ex.Message}";
            UpdateStatusGuide(_client.LastLine?.Message);
        }
    }
}
