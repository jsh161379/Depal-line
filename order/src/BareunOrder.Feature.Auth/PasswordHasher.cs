using System.Security.Cryptography;

namespace BareunOrder.Feature.Auth;

/// <summary>
/// 관리자 프로그램(DepalAdmin.Feature.Auth.PasswordHasher)과 같은 설정이어야 같은 계정으로 로그인된다.
/// PBKDF2(SHA-256, 10만 번 반복), salt 16바이트, 해시 32바이트, 둘 다 Base64.
/// </summary>
internal static class PasswordHasher
{
    private const int Iterations = 100_000;
    private const int SaltSize = 16;
    private const int HashSize = 32;

    public static (string Hash, string Salt) Hash(string password)
    {
        var salt = RandomNumberGenerator.GetBytes(SaltSize);
        var hash = Rfc2898DeriveBytes.Pbkdf2(password, salt, Iterations, HashAlgorithmName.SHA256, HashSize);
        return (Convert.ToBase64String(hash), Convert.ToBase64String(salt));
    }

    public static bool Verify(string password, string hash, string salt)
    {
        try
        {
            var expected = Convert.FromBase64String(hash);
            var actual = Rfc2898DeriveBytes.Pbkdf2(password, Convert.FromBase64String(salt), Iterations,
                                                   HashAlgorithmName.SHA256, expected.Length);
            return CryptographicOperations.FixedTimeEquals(actual, expected);
        }
        catch (FormatException)
        {
            return false;
        }
    }
}
