using System.Windows;

namespace BareunOrder.Feature.Auth;

/// <summary>
/// 로그인 창. Run()이 로그인한 계정을 돌려준다 (끝내기·창 닫기면 null).
/// DB 읽기·MQTT 보내기는 화면이 멈추지 않게 백그라운드에서 한다.
/// </summary>
public partial class LoginWindow : Window
{
    private readonly AccountClient _client;
    private OrderAccount? _user;          // 비밀번호 확인까지 끝난 계정 (첫 로그인이면 변경 대기)
    private string _currentPassword = "";

    private LoginWindow(AccountClient client, string? lastId)
    {
        InitializeComponent();
        _client = client;
        IdBox.Text = lastId ?? "";
        Loaded += (_, _) =>
        {
            if (IdBox.Text.Length > 0) PasswordBox.Focus();
            else IdBox.Focus();
        };
    }

    /// <param name="lastId">로그아웃 뒤 다시 띄울 때 아이디 칸에 미리 넣을 값</param>
    public static OrderAccount? Run(AccountClient client, Window? owner = null, string? lastId = null)
    {
        var window = new LoginWindow(client, lastId);
        if (owner is { IsVisible: true }) window.Owner = owner;
        return window.ShowDialog() == true ? window._user : null;
    }

    private async void OnOk(object sender, RoutedEventArgs e)
    {
        ShowError(null);
        SetBusy(true);
        try
        {
            if (_user == null)
            {
                var id = IdBox.Text;
                var password = PasswordBox.Password;
                var user = await Task.Run(() => _client.SignIn(id, password));
                _currentPassword = password;
                _user = user;
                if (user.MustChangePassword)
                {
                    ShowChangePanel(user);
                    return;
                }
            }
            else
            {
                string current = _currentPassword, next = NewBox.Password, confirm = ConfirmBox.Password;
                var user = _user;
                await Task.Run(() => _client.ChangeOwnPassword(user, current, next, confirm));
            }

            var signedIn = _user!;
            _ = Task.Run(() => _client.RecordLogin(signedIn));
            _currentPassword = "";
            DialogResult = true;
        }
        catch (InvalidOperationException ex)
        {
            ShowError(ex.Message);
            if (_user == null)
            {
                PasswordBox.Clear();
                PasswordBox.Focus();
            }
        }
        finally
        {
            SetBusy(false);
        }
    }

    private void OnCancel(object sender, RoutedEventArgs e) => DialogResult = false;

    private void ShowChangePanel(OrderAccount user)
    {
        LoginPanel.Visibility = Visibility.Collapsed;
        ChangePanel.Visibility = Visibility.Visible;
        SubTitle.Text = $"{user.Name} ({user.Id}) · {user.RoleText}";
        SubTitle.Visibility = Visibility.Visible;
        ChangeNotice.Text = "처음 로그인했거나 관리자가 비밀번호를 초기화했습니다. 새 비밀번호를 정해야 계속할 수 있습니다.";
        OkButton.Content = "비밀번호 바꾸고 시작";
        NewBox.Focus();
    }

    private void SetBusy(bool busy)
    {
        OkButton.IsEnabled = !busy;
        CancelButton.IsEnabled = !busy;
        Cursor = busy ? System.Windows.Input.Cursors.Wait : null;
    }

    private void ShowError(string? message)
    {
        ErrorText.Text = message ?? "";
        ErrorText.Visibility = message == null ? Visibility.Collapsed : Visibility.Visible;
    }
}
