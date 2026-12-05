using System.Diagnostics;
using System.Globalization;
using System.Text.Json;
using System.Text.Json.Serialization;
using BareunOrder.Core.Settings;
using MQTTnet;
using MQTTnet.Client;
using MQTTnet.Protocol;
using MySqlConnector;

namespace BareunOrder.Feature.Auth;

/// <summary>
/// 담당: 장성찬 — 관리자 프로그램과 같은 계정으로 로그인 (2026-12-05, 계정 DB 이전 3단계).
///   - 읽기: 읽기 전용 계정(ui_reader, 설정의 MySqlConnection)으로 depaladmin_users SELECT
///   - 쓰기: MQTT admin/accounts 발행 → DB 저장 프로그램(mqtt_db_writer.py)이 확인하고 저장 ("DB 쓰기는 저장 프로그램만")
///     주문 관리 프로그램이 보내는 건 두 가지뿐: 로그인 시각(login), 첫 로그인 비밀번호 변경(password, 본인)
///   - 계정 만들기·권한·사용 중지는 관리자 프로그램 [계정] 탭에서만 한다
///   - 비밀번호는 보내지 않는다. 해시·salt만
/// 형식: admin_accounts 메시지 형식 v2 (app = "order")
/// </summary>
public sealed class AccountClient : IDisposable
{
    public const string Topic = "admin/accounts";
    public const int MinPasswordLength = 6;   // 관리자 프로그램 AccountRules와 같게

    // ── 수정할 값 ──────────────────────────────────────────
    private static readonly TimeSpan ConfirmTimeout = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan PollInterval = TimeSpan.FromMilliseconds(250);
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(3);
    private const string TimeFormat = "yyyy-MM-dd HH:mm:ss.fff";   // 다른 메시지의 ts와 같은 모양
    // ──────────────────────────────────────────────────────

    private const string SelectSql =
        "SELECT id, display_name, role, password_hash, salt, must_change_password, disabled FROM depaladmin_users WHERE id = @id";

    private static readonly JsonSerializerOptions PayloadOptions = new()
    {
        PropertyNamingPolicy = JsonNamingPolicy.SnakeCaseLower,
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,   // 한글 이름을 그대로
    };

    private readonly AppSettings _settings;
    private readonly IMqttClient _mqtt = new MqttFactory().CreateMqttClient();
    private readonly object _mqttLock = new();
    private DateTime _lastTs = DateTime.MinValue;

    public AccountClient(AppSettings settings) => _settings = settings;

    /// <summary>로그인 창을 띄울 실행인가: 가짜 모드가 아니고 DB 연결 문자열이 있을 때</summary>
    public static bool IsLoginRequired(AppSettings settings) =>
        !settings.UseFakeOrders && !string.IsNullOrWhiteSpace(settings.MySqlConnection);

    /// <summary>
    /// 아이디·비밀번호 확인. 성공하면 계정, 실패하면 화면에 보일 문장을 예외(InvalidOperationException)로 던진다.
    /// 어느 쪽이 틀렸는지는 알려 주지 않는다 (아이디 있는지 떠보기 방지).
    /// </summary>
    public OrderAccount SignIn(string id, string password)
    {
        id = id.Trim();
        if (id.Length == 0 || password.Length == 0)
            throw new InvalidOperationException("아이디와 비밀번호를 입력하세요.");

        var user = Find(id);
        if (user == null || !PasswordHasher.Verify(password, user.PasswordHash, user.Salt))
            throw new InvalidOperationException("아이디 또는 비밀번호가 맞지 않습니다.");
        if (user.Disabled)
            throw new InvalidOperationException("사용 중지된 계정입니다. 관리자에게 문의하세요.");
        if (user.Role < OrderAccount.OperatorRole)
            throw new InvalidOperationException("보기만 계정은 주문 관리 프로그램을 쓸 수 없습니다. 관리자에게 권한을 요청하세요.");
        return user;
    }

    /// <summary>본인 비밀번호 변경 (첫 로그인). 저장 프로그램이 저장한 것을 DB에서 다시 읽어 확인한다</summary>
    public void ChangeOwnPassword(OrderAccount user, string current, string next, string confirm)
    {
        if (!PasswordHasher.Verify(current, user.PasswordHash, user.Salt))
            throw new InvalidOperationException("지금 비밀번호가 맞지 않습니다.");
        if (next.Length < MinPasswordLength)
            throw new InvalidOperationException($"새 비밀번호는 {MinPasswordLength}자 이상이어야 합니다.");
        if (next != confirm)
            throw new InvalidOperationException("새 비밀번호 두 칸이 다릅니다.");
        if (next == current)
            throw new InvalidOperationException("지금과 다른 비밀번호를 입력하세요.");

        var (hash, salt) = PasswordHasher.Hash(next);
        var change = NewChange("password", user.Id);
        change.PasswordHash = hash;
        change.Salt = salt;
        change.MustChangePassword = false;
        Publish(change);
        WaitUntil(() => Find(user.Id) is { } u && u.PasswordHash == hash && !u.MustChangePassword);
        user.PasswordHash = hash;
        user.Salt = salt;
        user.MustChangePassword = false;
    }

    /// <summary>마지막 로그인 시각. 확인을 기다리지 않는다 (실패해도 로그인은 그대로)</summary>
    public void RecordLogin(OrderAccount user)
    {
        try
        {
            Publish(NewChange("login", user.Id));
        }
        catch (Exception ex)
        {
            Debug.WriteLine($"[계정] 로그인 시각 전송 실패: {ex.Message}");
        }
    }

    // ── 발행·확인 ─────────────────────────────────────────

    private AccountChange NewChange(string op, string id)
    {
        // ts는 저장 프로그램이 순서를 가리는 기준이라 겹치지 않게 1ms씩 늘린다
        var now = DateTime.Now;
        if (now <= _lastTs) now = _lastTs.AddMilliseconds(1);
        _lastTs = new DateTime(now.Ticks - now.Ticks % TimeSpan.TicksPerMillisecond);
        return new AccountChange
        {
            EventId = Guid.NewGuid().ToString("N"),
            Ts = _lastTs.ToString(TimeFormat, CultureInfo.InvariantCulture),
            Op = op,
            Id = id,
            By = id,   // 주문 관리 프로그램은 본인 일만 보낸다
        };
    }

    private void Publish(AccountChange change)
    {
        var message = new MqttApplicationMessageBuilder()
            .WithTopic(Topic)
            .WithPayload(JsonSerializer.Serialize(change, PayloadOptions))
            .WithQualityOfServiceLevel(MqttQualityOfServiceLevel.AtLeastOnce)
            .WithRetainFlag(false)   // 해시가 브로커에 남지 않게
            .Build();
        lock (_mqttLock)
        {
            try
            {
                if (!_mqtt.IsConnected)
                {
                    var builder = new MqttClientOptionsBuilder()
                        .WithTcpServer(_settings.MqttHost, _settings.MqttPort)
                        .WithClientId(_settings.MqttClientId + "-accounts")
                        .WithCleanSession(true)
                        .WithTimeout(ConnectTimeout);
                    if (!string.IsNullOrEmpty(_settings.MqttUser))
                        builder = builder.WithCredentials(_settings.MqttUser, _settings.MqttPassword);
                    Task.Run(() => _mqtt.ConnectAsync(builder.Build())).GetAwaiter().GetResult();
                }
                Task.Run(() => _mqtt.PublishAsync(message)).GetAwaiter().GetResult();
            }
            catch (Exception ex) when (ex is not InvalidOperationException)
            {
                throw new InvalidOperationException($"서버(MQTT {_settings.MqttHost}:{_settings.MqttPort})에 보내지 못했습니다. {ex.Message}");
            }
        }
    }

    private static void WaitUntil(Func<bool> done)
    {
        var until = DateTime.Now + ConfirmTimeout;
        while (DateTime.Now < until)
        {
            if (done()) return;
            Thread.Sleep(PollInterval);
        }
        if (done()) return;
        throw new InvalidOperationException(
            $"서버 DB에 저장되지 않았습니다 ({ConfirmTimeout.TotalSeconds:0}초). DB 저장 프로그램이 켜져 있는지 확인하세요.");
    }

    // ── DB 읽기 ───────────────────────────────────────────

    private OrderAccount? Find(string id)
    {
        try
        {
            var builder = new MySqlConnectionStringBuilder(_settings.MySqlConnection);
            if (builder.ConnectionTimeout > 5) builder.ConnectionTimeout = 5;   // 로그인 창이 오래 멈추지 않게
            using var conn = new MySqlConnection(builder.ConnectionString);
            conn.Open();
            using var cmd = new MySqlCommand(SelectSql, conn);
            cmd.Parameters.AddWithValue("@id", id);
            using var rd = cmd.ExecuteReader();
            if (!rd.Read()) return null;
            return new OrderAccount
            {
                Id = rd.GetString(0),
                Name = rd.GetString(1),
                Role = Convert.ToInt32(rd.GetValue(2), CultureInfo.InvariantCulture),
                PasswordHash = rd.GetString(3),
                Salt = rd.GetString(4),
                MustChangePassword = Convert.ToBoolean(rd.GetValue(5), CultureInfo.InvariantCulture),
                Disabled = Convert.ToBoolean(rd.GetValue(6), CultureInfo.InvariantCulture),
            };
        }
        catch (MySqlException ex)
        {
            throw new InvalidOperationException(
                $"서버 DB에서 계정을 읽지 못했습니다. 서버 연결과 설정의 MySqlConnection을 확인하세요. ({ex.Message})");
        }
    }

    public void Dispose()
    {
        try
        {
            if (_mqtt.IsConnected) Task.Run(() => _mqtt.DisconnectAsync()).Wait(1000);
        }
        catch
        {
            // 끌 때는 무시
        }
        _mqtt.Dispose();
    }

    /// <summary>admin/accounts 메시지 (snake_case, 값이 없는 칸은 빼고 보냄)</summary>
    private sealed class AccountChange
    {
        public string EventId { get; set; } = "";
        public string Ts { get; set; } = "";
        public string Op { get; set; } = "";
        public string Id { get; set; } = "";
        public string By { get; set; } = "";
        public string App { get; set; } = "order";
        public string? PasswordHash { get; set; }
        public string? Salt { get; set; }
        public bool? MustChangePassword { get; set; }
    }
}
