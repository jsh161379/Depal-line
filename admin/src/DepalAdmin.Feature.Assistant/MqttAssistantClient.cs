using System.Diagnostics;
using System.Text;
using System.Text.Json;
using System.Windows;
using DepalAdmin.Core.Messaging;
using DepalAdmin.Core.Settings;
using MQTTnet;
using MQTTnet.Client;
using MQTTnet.Protocol;

namespace DepalAdmin.Feature.Assistant;

/// <summary>
/// AI 도우미용 MQTT 연결 (라인·채팅 연결과 따로 둔다 → 에이전트 쪽 문제가 라인 감시에 번지지 않게).
/// client_id = settings.EffectiveClientId + "-llm". 구조는 Comm의 MqttChatClient와 같다.
/// </summary>
public sealed class MqttAssistantClient : IAssistantClient, IDisposable
{
    private static readonly TimeSpan ReconnectDelay = TimeSpan.FromSeconds(3);

    private readonly AppSettings _settings;
    private readonly MqttFactory _factory = new();
    private readonly IMqttClient _client;
    private CancellationTokenSource? _cts;

    public event EventHandler<AssistantReply>? ReplyReceived;
    public event EventHandler<bool>? OnlineChanged;

    public bool IsOnline { get; private set; }

    public MqttAssistantClient(AppSettings settings)
    {
        _settings = settings;
        _client = _factory.CreateMqttClient();
        _client.ApplicationMessageReceivedAsync += e =>
        {
            var seg = e.ApplicationMessage.PayloadSegment;
            if (seg.Array == null || seg.Count == 0) return Task.CompletedTask;
            var text = Encoding.UTF8.GetString(seg.Array, seg.Offset, seg.Count);

            if (e.ApplicationMessage.Topic == AssistantTopics.Status)
            {
                var online = text.Trim().Equals("online", StringComparison.OrdinalIgnoreCase);
                OnUi(() => SetOnline(online));
                return Task.CompletedTask;
            }
            try
            {
                var reply = JsonSerializer.Deserialize<AssistantReply>(text, Json.Options);
                if (reply != null && reply.ReqId != "") OnUi(() => ReplyReceived?.Invoke(this, reply));
            }
            catch (JsonException ex)
            {
                Debug.WriteLine($"[AI 도우미] 형식 오류: {ex.Message}");
            }
            return Task.CompletedTask;
        };
        _client.DisconnectedAsync += _ =>
        {
            OnUi(() => SetOnline(false));       // 브로커가 끊기면 에이전트 상태도 모름 → 끊김으로
            return Task.CompletedTask;
        };
    }

    public Task StartAsync(CancellationToken ct = default)
    {
        if (_cts != null) return Task.CompletedTask;
        _cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
        _ = Task.Run(() => KeepConnectedAsync(_cts.Token));
        return Task.CompletedTask;
    }

    public Task AskAsync(AssistantAsk ask, CancellationToken ct = default) =>
        PublishAsync(AssistantTopics.Ask, JsonSerializer.Serialize(ask, Json.Options), ct);

    public Task ConfirmAsync(AssistantConfirm confirm, CancellationToken ct = default) =>
        PublishAsync(AssistantTopics.Confirm, JsonSerializer.Serialize(confirm, Json.Options), ct);

    private async Task PublishAsync(string topic, string payload, CancellationToken ct)
    {
        if (!_client.IsConnected)
            throw new InvalidOperationException("브로커에 연결되어 있지 않아 보내지 못했습니다.");
        await _client.PublishAsync(new MqttApplicationMessageBuilder()
            .WithTopic(topic)
            .WithPayload(payload)
            .WithQualityOfServiceLevel(MqttQualityOfServiceLevel.AtLeastOnce)
            .Build(), ct);
    }

    private async Task KeepConnectedAsync(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            if (!_client.IsConnected)
            {
                try
                {
                    await _client.ConnectAsync(new MqttClientOptionsBuilder()
                        .WithTcpServer(_settings.BrokerHost, _settings.BrokerPort)
                        .WithClientId(_settings.EffectiveClientId + "-llm")
                        .WithCleanSession(true)
                        .Build(), ct);
                    await _client.SubscribeAsync(_factory.CreateSubscribeOptionsBuilder()
                        .WithTopicFilter(f => f.WithTopic(AssistantTopics.Reply).WithQualityOfServiceLevel(MqttQualityOfServiceLevel.AtLeastOnce))
                        .WithTopicFilter(f => f.WithTopic(AssistantTopics.Status).WithQualityOfServiceLevel(MqttQualityOfServiceLevel.AtLeastOnce))
                        .Build(), ct);
                }
                catch (OperationCanceledException) when (ct.IsCancellationRequested)
                {
                    break;
                }
                catch (Exception ex)
                {
                    Debug.WriteLine($"[AI 도우미] 연결 실패: {ex.Message}");
                }
            }

            try { await Task.Delay(ReconnectDelay, ct); }
            catch (OperationCanceledException) { break; }
        }
    }

    private void SetOnline(bool online)
    {
        if (IsOnline == online) return;
        IsOnline = online;
        OnlineChanged?.Invoke(this, online);
    }

    public void Dispose()
    {
        _cts?.Cancel();
        try
        {
            if (_client.IsConnected)
                _client.DisconnectAsync(new MqttClientDisconnectOptionsBuilder().Build(), CancellationToken.None)
                       .Wait(TimeSpan.FromSeconds(1));
        }
        catch (Exception ex)
        {
            Debug.WriteLine($"[AI 도우미] 종료 중 오류: {ex.Message}");
        }
        _client.Dispose();
    }

    private static void OnUi(Action action)
    {
        var d = Application.Current?.Dispatcher;
        if (d == null || d.CheckAccess()) action();
        else d.BeginInvoke(action);
    }
}
