namespace BareunOrder.Feature.Auth;

/// <summary>depaladmin_users 한 줄 (주문 관리 프로그램에 필요한 칸만)</summary>
public sealed class OrderAccount
{
    public const int ViewerRole = 0;    // 보기만 — 주문 관리 프로그램은 못 씀 (팀 결정 12/05)
    public const int OperatorRole = 1;  // 작업자
    public const int AdminRole = 2;     // 관리자

    public required string Id { get; init; }
    public required string Name { get; init; }
    public int Role { get; init; }
    public string PasswordHash { get; set; } = "";
    public string Salt { get; set; } = "";
    public bool MustChangePassword { get; set; }
    public bool Disabled { get; init; }

    public string RoleText => Role switch
    {
        AdminRole => "관리자",
        OperatorRole => "작업자",
        _ => "보기만",
    };
}

/// <summary>지금 로그인한 사람. 가짜 모드(로그인 건너뜀)면 User가 null</summary>
public sealed class AuthSession
{
    public OrderAccount? User { get; private set; }

    /// <summary>로그인 창을 거쳐야 하는 실행인가 (가짜 모드나 DB 연결이 없으면 false)</summary>
    public bool Required { get; init; }

    public event Action? Changed;

    public void SignIn(OrderAccount user)
    {
        User = user;
        Changed?.Invoke();
    }
}
