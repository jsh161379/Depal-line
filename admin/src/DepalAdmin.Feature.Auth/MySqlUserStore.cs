using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Text.Json.Serialization;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Messaging;
using DepalAdmin.Core.Settings;
using MQTTnet;
using MQTTnet.Client;
using MQTTnet.Protocol;
using MySqlConnector;

namespace DepalAdmin.Feature.Auth;

/// <summary>
/// 담당: 장성찬 — 계정을 서버 DB depaladmin_users에 둔다 (2026-12-05, 계정 DB 이전).
///   - 읽기: 읽기 전용 계정(ui_reader, 설정의 MySqlConnection)으로 depaladmin_users SELECT
///   - 쓰기: MQTT admin/accounts 발행 → DB 저장 프로그램(mqtt_db_writer.py)이 권한을 확인하고 저장
///           (통신 규약 "DB 쓰기는 저장 프로그램만"). 보낸 뒤 DB를 다시 읽어 바꾼 값이 들어갔는지 확인한다.
///   - 비밀번호는 보내지 않는다. 해시·salt만 (PasswordHasher, 관리자·주문 프로그램 같은 설정)
///   - 처음 켤 때 이 PC의 data/users.json 계정을 한 번 옮긴다 (이미 있는 아이디는 건너뜀, 다 되면 users_migrated.txt)
/// 형식: admin_accounts 메시지 형식 v2 / DB_계정이전_변경사항_2026-12-05
/// </summary>
public sealed class MySqlUserStore : IUserStore, IDisposable
{
    public const string Topic = "admin/accounts";

    // ── 수정할 값 ──────────────────────────────────────────
    private static readonly TimeSpan ConfirmTimeout = TimeSpan.FromSeconds(3);
    private static readonly TimeSpan PollInterval = TimeSpan.FromMilliseconds(250);
    private static readonly TimeSpan ConnectTimeout = TimeSpan.FromSeconds(3);
    // ──────────────────────────────────────────────────────

    // ui_reader는 이 열만 읽을 수 있다 (created_at 제외, DB_변경_2026-12-05_계정.sql)
    private const string SelectSql =
        "SELECT id, display_name, role, password_hash, salt, must_change_password, disabled, last_login_at FROM depaladmin_users";

    private static readonly JsonSerializerOptions PayloadOptions = new(Json.Options)
    {
        DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingNull,
    };

    private readonly AppSettings _settings;
    private readonly Session _session;
    private readonly MqttFactory _factory = new();
    private readonly IMqttClient _mqtt;
    private readonly object _mqttLock = new();
    private DateTime _lastTs = DateTime.MinValue;
    private bool _migrationChecked;

    public MySqlUserStore(AppSettings settings, Session session)
    {
        _settings = settings;
        _session = session;
        _mqtt = _factory.CreateMqttClient();
    }

    /// <summary>처음 옮기기 결과 (작업 기록·화면 안내용). 이번 실행에서 옮기지 않았으면 null</summary>
    public string? MigrationMessage { get; private set; }

    public bool CanDelete => false;

    public IReadOnlyList<UserAccount> All
    {
        get
        {
            EnsureMigrated();
            return Query(SelectSql + " ORDER BY id", null);
        }
    }

    public UserAccount? Find(string id)
    {
        EnsureMigrated();
        return Query(SelectSql + " WHERE id = @id", id.Trim()).FirstOrDefault();
    }

    public int ActiveAdminCount => All.Count(u => u.Role == Role.Admin && !u.Disabled);

    public UserAccount Add(string id, string name, Role role, string password, bool mustChangePassword)
    {
        id = id.Trim();
        if (!AccountRules.IsValidId(id))
            throw new InvalidOperationException(AccountRules.InvalidIdMessage);
        if (string.IsNullOrWhiteSpace(name))
            throw new InvalidOperationException("이름을 입력하세요.");
        if (name.Trim().Length > 50)
            throw new InvalidOperationException("이름은 50자 이하로 입력하세요.");
        if (Find(id) != null)
            throw new InvalidOperationException($"'{id}' 아이디가 이미 있습니다.");

        var (hash, salt) = PasswordHasher.Hash(password);
        var change = NewChange("create", id, SignedInId());
        change.Name = name.Trim();
        change.Role = (int)role;
        change.PasswordHash = hash;
        change.Salt = salt;
        change.MustChangePassword = mustChangePassword;
        Publish(change);
        WaitUntil(() => FindRaw(id) != null);
        return FindRaw(id)!;
    }

    public bool CheckPassword(UserAccount user, string password) =>
        PasswordHasher.Verify(password, user.PasswordHash, user.Salt);

    public void SetPassword(UserAccount user, string password, bool mustChangePassword)
    {
        var (hash, salt) = PasswordHasher.Hash(password);
        // 본인 변경은 본인 아이디로, 관리자 초기화(mustChange)는 로그인한 관리자 아이디로 보낸다 (저장 프로그램이 확인)
        var change = NewChange("password", user.Id, mustChangePassword ? SignedInId() : user.Id);
        change.PasswordHash = hash;
        change.Salt = salt;
        change.MustChangePassword = mustChangePassword;
        PublishAndConfirm(change, u => u.PasswordHash == hash && u.MustChangePassword == mustChangePassword);
        user.PasswordHash = hash;
        user.Salt = salt;
        user.MustChangePassword = mustChangePassword;
    }

    public void SetRole(UserAccount user, Role role)
    {
        var change = NewChange("update", user.Id, SignedInId());
        change.Role = (int)role;
        PublishAndConfirm(change, u => u.Role == role);
        user.Role = role;
    }

    public void SetDisabled(UserAccount user, bool disabled)
    {
        PublishAndConfirm(NewChange(disabled ? "disable" : "enable", user.Id, SignedInId()), u => u.Disabled == disabled);
        user.Disabled = disabled;
    }

    public void RecordLogin(UserAccount user)
    {
        try
        {
            Publish(NewChange("login", user.Id, user.Id));   // 확인을 기다리지 않음 (로그인을 늦추지 않게)
            user.LastLoginAt = DateTime.Now;
        }
        catch (Exception ex)
        {
            Debug.WriteLine($"[계정] 마지막 로그인 시각 전송 실패: {ex.Message}");
        }
    }

    public void Delete(UserAccount user) =>
        throw new InvalidOperationException("서버 DB 계정은 지우지 않습니다. 사용 중지를 쓰세요.");

    // ── 처음 옮기기 ───────────────────────────────────────

    /// <summary>
    /// 이 PC의 users.json 계정을 DB로 한 번 옮긴다. PC마다 내용이 다르므로 DB에 이미 있는 아이디는 건너뛴다.
    /// DB에 관리자가 없으면 json의 관리자 하나를 먼저 보낸다 (저장 프로그램의 "첫 관리자" 예외).
    /// 다 되면 data/users_migrated.txt를 남겨 다시 하지 않는다. 실패하면 다음 실행 때 다시 시도.
    /// </summary>
    private void EnsureMigrated()
    {
        if (_migrationChecked) return;
        _migrationChecked = true;

        var flag = _settings.DataPath("users_migrated.txt");
        if (File.Exists(flag)) return;

        var local = JsonUserStore.ReadFile(_settings.DataPath("users.json"));
        var inDb = Query(SelectSql, null);   // DB 연결이 안 되면 여기서 예외 → 로그인 화면에 안내
        var dbIds = new HashSet<string>(inDb.Select(u => u.Id), StringComparer.OrdinalIgnoreCase);
        var dbAdmin = inDb.FirstOrDefault(u => u.Role == Role.Admin && !u.Disabled)?.Id;

        if (local.Count == 0 && inDb.Count == 0)
        {
            // 새 PC + 빈 DB: 기본 관리자 (첫 로그인 때 비밀번호 변경)
            var (h, s) = PasswordHasher.Hash(JsonUserStore.DefaultAdminPassword);
            local.Add(new UserAccount
            {
                Id = JsonUserStore.DefaultAdminId, Name = "관리자", Role = Role.Admin,
                PasswordHash = h, Salt = s, MustChangePassword = true,
            });
        }

        int moved = 0, skipped = 0;
        try
        {
            // 관리자 먼저 (첫 관리자가 생겨야 나머지를 그 관리자 이름으로 보낼 수 있음)
            foreach (var user in local.OrderByDescending(u => u.Role == Role.Admin && !u.Disabled).ThenBy(u => u.Id))
            {
                if (dbIds.Contains(user.Id) || !AccountRules.IsValidId(user.Id) || !IsHashShape(user))
                {
                    skipped++;
                    continue;
                }
                var by = dbAdmin ?? (user.Role == Role.Admin && !user.Disabled ? user.Id : null);
                if (by == null)
                {
                    skipped++;   // 관리자가 아무도 없으면 일반 계정은 만들 수 없음
                    continue;
                }

                var change = NewChange("create", user.Id, by);
                change.Name = string.IsNullOrWhiteSpace(user.Name) ? user.Id : user.Name.Trim();
                change.Role = (int)user.Role;
                change.PasswordHash = user.PasswordHash;   // 해시 그대로 → 비밀번호가 바뀌지 않음
                change.Salt = user.Salt;
                change.MustChangePassword = user.MustChangePassword;
                Publish(change);
                var id = user.Id;
                WaitUntil(() => FindRaw(id) != null);
                if (user.Disabled)
                {
                    PublishAndConfirm(NewChange("disable", user.Id, dbAdmin ?? by), u => u.Disabled);
                }
                dbIds.Add(user.Id);
                dbAdmin ??= user.Role == Role.Admin && !user.Disabled ? user.Id : null;
                moved++;
            }

            MigrationMessage = $"이 PC 계정을 서버 DB로 옮김: {moved}개 옮김, {skipped}개 건너뜀 (이미 있거나 형식이 맞지 않음)";
            Directory.CreateDirectory(Path.GetDirectoryName(flag)!);
            File.WriteAllText(flag, $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} {MigrationMessage}{Environment.NewLine}");
        }
        catch (InvalidOperationException ex)
        {
            _migrationChecked = false;   // 다음에 다시 시도
            Debug.WriteLine($"[계정] 처음 옮기기 실패: {ex.Message}");
            throw new InvalidOperationException($"이 PC 계정을 서버 DB로 옮기지 못했습니다. {ex.Message}");
        }
    }

    private static bool IsHashShape(UserAccount u) => u.PasswordHash.Length == 44 && u.Salt.Length == 24;

    // ── 발행·확인 ─────────────────────────────────────────

    private string SignedInId() =>
        _session.User?.Id ?? throw new InvalidOperationException("로그인한 사람만 계정을 바꿀 수 있습니다.");

    private AccountChange NewChange(string op, string id, string by)
    {
        // ts는 저장 프로그램이 순서를 가리는 기준이라 같은 PC에서 겹치지 않게 1ms씩 늘린다
        var now = DateTime.Now;
        if (now <= _lastTs) now = _lastTs.AddMilliseconds(1);
        _lastTs = new DateTime(now.Ticks - now.Ticks % TimeSpan.TicksPerMillisecond);
        return new AccountChange
        {
            EventId = Guid.NewGuid().ToString("N"),
            Ts = _lastTs.ToString(Json.TimeFormat, CultureInfo.InvariantCulture),
            Op = op,
            Id = id,
            By = by,
            App = "admin",
        };
    }

    /// <summary>보낸 뒤 바꾸려던 값이 DB에 보일 때까지 기다린다 (저장 프로그램이 거부하면 시간 초과로 안내)</summary>
    private void PublishAndConfirm(AccountChange change, Func<UserAccount, bool> applied)
    {
        Publish(change);
        WaitUntil(() => FindRaw(change.Id) is { } u && applied(u));
    }

    private void Publish(AccountChange change)
    {
        var payload = JsonSerializer.Serialize(change, PayloadOptions);
        var message = new MqttApplicationMessageBuilder()
            .WithTopic(Topic)
            .WithPayload(payload)
            .WithQualityOfServiceLevel(MqttQualityOfServiceLevel.AtLeastOnce)
            .WithRetainFlag(false)   // 해시가 브로커에 남지 않게
            .Build();
        lock (_mqttLock)
        {
            try
            {
                if (!_mqtt.IsConnected)
                {
                    var options = new MqttClientOptionsBuilder()
                        .WithTcpServer(_settings.BrokerHost, _settings.BrokerPort)
                        .WithClientId(_settings.EffectiveClientId + "-accounts")
                        .WithCleanSession(true)
                        .WithTimeout(ConnectTimeout)
                        .Build();
                    Task.Run(() => _mqtt.ConnectAsync(options)).GetAwaiter().GetResult();
                }
                Task.Run(() => _mqtt.PublishAsync(message)).GetAwaiter().GetResult();
            }
            catch (Exception ex) when (ex is not InvalidOperationException)
            {
                throw new InvalidOperationException($"서버(MQTT {_settings.BrokerHost}:{_settings.BrokerPort})에 보내지 못했습니다. {ex.Message}");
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
            $"서버 DB에 저장되지 않았습니다 ({ConfirmTimeout.TotalSeconds:0}초). DB 저장 프로그램이 켜져 있는지, 권한이 있는지 확인하세요.");
    }

    // ── DB 읽기 ───────────────────────────────────────────

    private UserAccount? FindRaw(string id) => Query(SelectSql + " WHERE id = @id", id).FirstOrDefault();

    private List<UserAccount> Query(string sql, string? id)
    {
        try
        {
            using var conn = Open();
            using var cmd = new MySqlCommand(sql, conn);
            if (id != null) cmd.Parameters.AddWithValue("@id", id);
            using var rd = cmd.ExecuteReader();
            var list = new List<UserAccount>();
            while (rd.Read())
            {
                list.Add(new UserAccount
                {
                    Id = rd.GetString(0),
                    Name = rd.GetString(1),
                    Role = (Role)Convert.ToInt32(rd.GetValue(2), CultureInfo.InvariantCulture),
                    PasswordHash = rd.GetString(3),
                    Salt = rd.GetString(4),
                    MustChangePassword = Convert.ToBoolean(rd.GetValue(5), CultureInfo.InvariantCulture),
                    Disabled = Convert.ToBoolean(rd.GetValue(6), CultureInfo.InvariantCulture),
                    LastLoginAt = rd.IsDBNull(7) ? null : rd.GetDateTime(7),
                });
            }
            return list;
        }
        catch (MySqlException ex)
        {
            throw DbError(ex);
        }
    }

    private MySqlConnection Open()
    {
        var builder = new MySqlConnectionStringBuilder(_settings.MySqlConnection);
        if (builder.ConnectionTimeout > 5) builder.ConnectionTimeout = 5;   // 로그인 화면이 오래 멈추지 않게
        var conn = new MySqlConnection(builder.ConnectionString);
        conn.Open();
        return conn;
    }

    private static InvalidOperationException DbError(MySqlException ex) =>
        new($"서버 DB에서 계정을 읽지 못했습니다. 서버 연결과 설정의 MySQL 접속 문자열을 확인하세요. ({ex.Message})");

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

    /// <summary>admin/accounts 메시지 (Json.Options: snake_case, 값이 없는 칸은 빼고 보냄)</summary>
    private sealed class AccountChange
    {
        public string EventId { get; set; } = "";
        public string Ts { get; set; } = "";
        public string Op { get; set; } = "";
        public string Id { get; set; } = "";
        public string By { get; set; } = "";
        public string App { get; set; } = "admin";
        public string? Name { get; set; }
        public int? Role { get; set; }
        public string? PasswordHash { get; set; }
        public string? Salt { get; set; }
        public bool? MustChangePassword { get; set; }
    }
}
