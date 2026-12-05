using System.IO;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Serialization;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Settings;

namespace DepalAdmin.Feature.Auth;

/// <summary>
/// 계정을 data/users.json에 저장한다 (가짜 DB·가짜 MQTT 모드).
/// 처음 실행하면 관리자 계정(admin / admin1234)을 만들고, 첫 로그인 때 비밀번호를 바꾸게 한다.
/// 실제 DB 모드는 MySqlUserStore (2026-12-05, 계정 DB 이전). 그때 이 파일의 계정은 한 번 DB로 옮겨진다.
/// </summary>
public sealed class JsonUserStore : IUserStore
{
    public const string DefaultAdminId = "admin";
    public const string DefaultAdminPassword = "admin1234";
    public const int MinPasswordLength = AccountRules.MinPasswordLength;
    public const int MaxIdLength = AccountRules.MaxIdLength;

    internal static readonly JsonSerializerOptions Options = new()
    {
        WriteIndented = true,
        Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
        Converters = { new JsonStringEnumConverter() },
    };

    private readonly string _path;
    private readonly List<UserAccount> _users;

    public JsonUserStore(AppSettings settings)
    {
        _path = settings.DataPath("users.json");
        _users = Load();
        if (_users.Count == 0)
        {
            Add(DefaultAdminId, "관리자", Role.Admin, DefaultAdminPassword, mustChangePassword: true);
        }
    }

    public IReadOnlyList<UserAccount> All => _users.OrderBy(u => u.Id).ToList();

    public UserAccount? Find(string id) =>
        _users.FirstOrDefault(u => string.Equals(u.Id, id.Trim(), StringComparison.OrdinalIgnoreCase));

    public int ActiveAdminCount => _users.Count(u => u.Role == Role.Admin && !u.Disabled);

    public bool CanDelete => true;

    /// <summary>문제가 있으면 이유를 담은 InvalidOperationException</summary>
    public UserAccount Add(string id, string name, Role role, string password, bool mustChangePassword)
    {
        id = id.Trim();
        if (!AccountRules.IsValidId(id))
            throw new InvalidOperationException(AccountRules.InvalidIdMessage);
        if (Find(id) != null)
            throw new InvalidOperationException($"'{id}' 아이디가 이미 있습니다.");
        if (string.IsNullOrWhiteSpace(name))
            throw new InvalidOperationException("이름을 입력하세요.");

        var (hash, salt) = PasswordHasher.Hash(password);
        var user = new UserAccount
        {
            Id = id,
            Name = name.Trim(),
            Role = role,
            PasswordHash = hash,
            Salt = salt,
            MustChangePassword = mustChangePassword,
        };
        _users.Add(user);
        Save();
        return user;
    }

    public bool CheckPassword(UserAccount user, string password) =>
        PasswordHasher.Verify(password, user.PasswordHash, user.Salt);

    public void SetPassword(UserAccount user, string password, bool mustChangePassword)
    {
        (user.PasswordHash, user.Salt) = PasswordHasher.Hash(password);
        user.MustChangePassword = mustChangePassword;
        Save();
    }

    public void SetRole(UserAccount user, Role role)
    {
        user.Role = role;
        Save();
    }

    public void SetDisabled(UserAccount user, bool disabled)
    {
        user.Disabled = disabled;
        Save();
    }

    public void RecordLogin(UserAccount user)
    {
        user.LastLoginAt = DateTime.Now;
        Save();
    }

    public void Delete(UserAccount user)
    {
        _users.Remove(user);
        Save();
    }

    private List<UserAccount> Load() => ReadFile(_path);

    /// <summary>users.json 읽기만 (기본 관리자를 만들지 않음). MySqlUserStore가 처음 옮길 때도 쓴다.</summary>
    internal static List<UserAccount> ReadFile(string path)
    {
        if (!File.Exists(path)) return new List<UserAccount>();
        return JsonSerializer.Deserialize<List<UserAccount>>(File.ReadAllText(path), Options) ?? new List<UserAccount>();
    }

    private void Save()
    {
        Directory.CreateDirectory(Path.GetDirectoryName(_path)!);
        File.WriteAllText(_path, JsonSerializer.Serialize(_users, Options));
    }
}
