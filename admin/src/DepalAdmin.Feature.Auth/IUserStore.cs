using DepalAdmin.Core.Auth;

namespace DepalAdmin.Feature.Auth;

/// <summary>
/// 계정 저장소. 설정에 따라 둘 중 하나를 쓴다 (AuthModule에서 고름).
///   - JsonUserStore : 가짜 DB 또는 가짜 MQTT 모드. 이 PC의 data/users.json
///   - MySqlUserStore: 실제 DB 모드. 서버 DB depaladmin_users를 읽고(ui_reader),
///                     바꿀 때는 MQTT admin/accounts로 보내 DB 저장 프로그램이 저장한다 (통신 규약 "DB 쓰기는 저장 프로그램만").
/// 문제가 있으면 이유를 담은 InvalidOperationException을 던진다 (화면에 그대로 보여 줌).
/// </summary>
public interface IUserStore
{
    /// <summary>아이디 순서. DB 모드는 부를 때마다 서버에서 새로 읽는다.</summary>
    IReadOnlyList<UserAccount> All { get; }

    UserAccount? Find(string id);

    int ActiveAdminCount { get; }

    /// <summary>계정 삭제를 지원하는지. DB 모드는 기록을 남기려고 삭제 대신 사용 중지만 쓴다.</summary>
    bool CanDelete { get; }

    UserAccount Add(string id, string name, Role role, string password, bool mustChangePassword);

    bool CheckPassword(UserAccount user, string password);

    /// <summary>mustChangePassword가 false면 본인 변경, true면 관리자 초기화</summary>
    void SetPassword(UserAccount user, string password, bool mustChangePassword);

    void SetRole(UserAccount user, Role role);

    void SetDisabled(UserAccount user, bool disabled);

    /// <summary>마지막 로그인 시각. 실패해도 로그인을 막지 않는다.</summary>
    void RecordLogin(UserAccount user);

    void Delete(UserAccount user);
}

/// <summary>아이디·비밀번호 규칙. 두 저장소와 화면이 같이 쓴다.</summary>
public static class AccountRules
{
    public const int MinPasswordLength = 6;

    /// <summary>
    /// 아이디 최대 길이. 라인 명령 ui/cmd의 by(로그인 아이디, 통신 규약 v1.5.5 5장)를
    /// 라인 컨트롤러가 32자까지만 기록하므로 그보다 길게 만들지 않는다. admin/accounts도 같은 규칙(3~32자).
    /// </summary>
    public const int MaxIdLength = 32;

    public static bool IsValidId(string id) =>
        id.Length >= 3 && id.Length <= MaxIdLength && id.All(c => char.IsAsciiLetterOrDigit(c) || c == '_');

    public static string InvalidIdMessage => $"아이디는 영문·숫자·_ 로 3~{MaxIdLength}자여야 합니다.";
}
