using System.Collections.ObjectModel;
using CommunityToolkit.Mvvm.ComponentModel;
using DepalAdmin.Core.Messaging;
using DepalAdmin.Core.Models;

namespace DepalAdmin.Feature.PiStatus;

/// <summary>
/// 로봇팔 1 세부: 로봇팔 · 아두이노(Mega) 연결.
/// 받는 것: server/devices 안의
///   "arm1" 칸 (hb/arm1에 실어 보낸 값, 통신 규약 v1.4 3-1)  arm: ok / stopped
///   "mega" 칸의 state와 Extra["serial"] (ok / offline) → 중계 상태와 USB 연결을 함께 확인
/// v1.4: 장치 이름 pi → arm1. 집게(gripper)는 하트비트에 없어서 뺌 (전자석 대체 구성 없음)
/// 연결 상태를 우선 표시하고, 재연결 후에는 새 장치 목록을 받을 때까지 기다린다.
/// </summary>
public partial class PiStatusViewModel : ObservableObject
{
    private const string ArmName = "arm1";
    private const string MegaName = "mega";

    public ObservableCollection<PiItem> Items { get; } = new()
    {
        new PiItem("arm", "로봇팔"),
        new PiItem("arduino", "아두이노 (컨베이어·측정)"),
    };

    [ObservableProperty] private string _piState = "수신 대기";
    [ObservableProperty] private string _piStateKey = "neutral";

    public PiStatusViewModel(ILineClient client)
    {
        client.DevicesReceived += (_, devices) =>
        {
            if (client.State is ConnectionState.Connected or ConnectionState.Fake) Apply(devices);
        };
        client.ConnectionChanged += (_, state) => ApplyConnection(state);
        ApplyConnection(client.State);
        if (client.State is ConnectionState.Connected or ConnectionState.Fake && client.LastDevices.Count > 0)
            Apply(client.LastDevices);
    }

    private void ApplyConnection(ConnectionState state)
    {
        var value = state switch
        {
            ConnectionState.Disconnected => "disconnected",
            ConnectionState.Connecting => "connecting",
            _ => "waiting",
        };
        PiState = value switch
        {
            "disconnected" => "서버 연결 끊김",
            "connecting" => "서버 연결 중",
            _ => "장치 정보 수신 대기",
        };
        PiStateKey = value == "waiting" ? "unknown" : value;
        foreach (var item in Items) item.Update(value);
    }

    private static string NormalizeState(string? state) => state?.Trim().ToLowerInvariant() switch
    {
        "ok" or "online" or "normal" => "ok",
        "delayed" or "delay" or "warn" => "delayed",
        "lost" or "offline" => "offline",
        _ => "unknown",
    };

    private void Apply(IReadOnlyDictionary<string, DeviceInfo> devices)
    {
        // 중계 하트비트가 정상이더라도 USB가 끊겼거나 확인되지 않았으면 연결됨으로 표시하지 않는다.
        devices.TryGetValue(MegaName, out var mega);
        var megaValue = MegaConnection(mega);

        if (!devices.TryGetValue(ArmName, out var arm))
        {
            PiState = "로봇팔 1 정보 없음";
            PiStateKey = "warn";
            foreach (var item in Items)
                item.Update(item.Key == "arduino" ? megaValue : null);
            return;
        }

        var armState = NormalizeState(arm.State);
        PiState = Core.Labels.DeviceState(armState);
        PiStateKey = armState;
        foreach (var item in Items)
            item.Update(item.Key == "arduino"
                ? megaValue
                : armState != "ok" ? armState
                : arm.Extra.TryGetValue(item.Key, out var v) ? v?.Trim().ToLowerInvariant() : null);
    }

    private static string? MegaConnection(DeviceInfo? mega)
    {
        if (mega == null) return null;
        var state = NormalizeState(mega.State);
        if (state != "ok") return state;
        return mega.Extra.TryGetValue("serial", out var serial) ? serial?.Trim().ToLowerInvariant() switch
        {
            "ok" => "ok",
            "offline" => "usb_offline",
            _ => "usb_unknown",
        } : "usb_unknown";
    }
}

public partial class PiItem : ObservableObject
{
    public PiItem(string key, string name)
    {
        Key = key;
        Name = name;
    }

    public string Key { get; }
    public string Name { get; }

    [ObservableProperty] private string _value = "-";
    [ObservableProperty] private string _valueText = "-";
    [ObservableProperty] private string _help = "";

    public void Update(string? value)
    {
        Value = value switch { "usb_offline" => "offline", "usb_unknown" => "unknown", _ => value ?? "unknown" };
        (ValueText, Help) = (Key, value) switch
        {
            (_, "disconnected") => ("서버 연결 끊김", "장치의 현재 상태를 확인할 수 없습니다. 서버 PC와 브로커 연결을 확인하세요."),
            (_, "connecting") => ("서버 연결 중", "연결 후 새 장치 정보를 받을 때까지 기다리세요."),
            (_, "waiting") => ("수신 대기", "새 장치 정보를 기다리고 있습니다. 이전 정상 값은 표시하지 않습니다."),
            ("arm", "ok") => ("정상", ""),
            ("arm", "stopped") => ("멈춤", "로봇팔 정지 신호입니다. 정지 원인과 현장 안전 상태를 확인하세요."),
            ("arm", "delayed") => ("지연", "로봇팔 1 신호가 늦습니다. 마지막 동작 값으로 현재 상태를 판단하지 마세요."),
            ("arm", "offline") => ("끊김", "로봇팔의 현재 상태를 확인할 수 없습니다. 로봇팔 1 전원·네트워크·중계 프로그램을 확인하세요."),
            ("arm", "unknown") => ("확인 전", "로봇팔 1의 현재 상태가 아직 확인되지 않았습니다."),
            ("arduino", "ok") => ("연결됨", "Mega 중계 신호와 USB 연결이 모두 정상입니다."),
            ("arduino", "usb_offline") => ("Mega USB 연결 끊김", "중계 프로그램은 연결되어 있지만 Mega USB 통신이 끊겼습니다. USB 선·전원·COM 포트와 중계 프로그램을 확인하세요."),
            ("arduino", "usb_unknown") => ("USB 확인 불가", "중계 신호는 정상이지만 serial 연결 정보가 없거나 알 수 없는 값입니다. Mega 중계가 serial: ok/offline을 보내는지 확인하세요."),
            ("arduino", "unknown") => ("확인 전", "서버가 Mega 신호를 아직 받지 못했습니다."),
            ("arduino", "delayed") => ("지연", "Mega 중계 신호가 늦어 현재 USB 연결 상태를 확정할 수 없습니다. 네트워크와 중계 프로그램을 확인하세요."),
            ("arduino", "offline") => ("끊김", "Mega 중계 신호가 끊겨 현재 USB 연결 상태를 확인할 수 없습니다. 서버 PC·네트워크·중계 프로그램을 확인하세요."),
            ("arduino", null) => ("값 없음", "서버가 보낸 장치 목록에 Mega가 없습니다."),
            (_, null) => ("값 없음", "로봇팔 1 하트비트에 이 값이 없습니다."),
            _ => ("확인 불가", $"알 수 없는 상태 값입니다: {value}"),
        };
    }
}
