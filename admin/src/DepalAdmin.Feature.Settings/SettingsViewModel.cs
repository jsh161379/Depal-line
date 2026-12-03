using System.Reflection;
using System.Data.Common;
using System.Text.Json;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Settings;

namespace DepalAdmin.Feature.Settings;

/// <summary>
/// 설정 (관리자만). 저장하면 settings.local.json에 쓴다.
/// 자동 로그아웃·알람 소리는 바로 적용, 연결 관련 값은 다시 시작해야 적용.
/// </summary>
public partial class SettingsViewModel : ObservableObject
{
    private readonly AppSettings _settings;
    private readonly IAuditLog _audit;
    private readonly ISettingsFileStore _files;

    [ObservableProperty] private string _stationName = "";
    [ObservableProperty] private bool _useFakeMqtt;
    [ObservableProperty] private bool _useFakeDb;
    [ObservableProperty] private string _brokerHost = "";
    [ObservableProperty] private string _brokerPort = "";
    [ObservableProperty] private string _mySqlConnection = "";
    [ObservableProperty] private string _autoLogoutMinutes = "";
    [ObservableProperty] private bool _alarmSound;
    [ObservableProperty] private string _maxRows = "";

    [ObservableProperty] private string _message = "";
    [ObservableProperty] private bool _isError;

    public string DataFolder => _settings.DataPath();
    public string Version => Assembly.GetEntryAssembly()?.GetName().Version?.ToString() ?? "-";

    public SettingsViewModel(AppSettings settings, IAuditLog audit)
        : this(settings, audit, new SettingsFileStore(AppContext.BaseDirectory)) { }

    public SettingsViewModel(AppSettings settings, IAuditLog audit, ISettingsFileStore files)
    {
        _settings = settings;
        _audit = audit;
        _files = files;
        Revert();
    }

    [RelayCommand]
    private void Revert()
    {
        StationName = _settings.StationName;
        UseFakeMqtt = _settings.UseFakeMqtt;
        UseFakeDb = _settings.UseFakeDb;
        BrokerHost = _settings.BrokerHost;
        BrokerPort = _settings.BrokerPort.ToString();
        MySqlConnection = _settings.MySqlConnection;
        AutoLogoutMinutes = _settings.AutoLogoutMinutes.ToString();
        AlarmSound = _settings.AlarmSound;
        MaxRows = _settings.MaxRowsInMemory.ToString();
        Message = "";
        IsError = false;
    }

    [RelayCommand]
    private void Save()
    {
        var station = StationName.Trim();
        var host = BrokerHost.Trim();
        var connection = MySqlConnection.Trim();
        if (string.IsNullOrWhiteSpace(station))
        {
            Show("ライン 이름을 입력하세요.", true);
            return;
        }
        if (!UseFakeMqtt && (string.IsNullOrWhiteSpace(host) || Uri.CheckHostName(host) == UriHostNameType.Unknown))
        {
            Show("브로커 주소에 서버 IP 또는 호스트 이름을 입력하세요. 포트·http://·경로는 제외하세요.", true);
            return;
        }
        if (!UseFakeDb && !ValidConnection(connection)) return;
        if (!int.TryParse(BrokerPort, out var port) || port is < 1 or > 65535)
        {
            Show("브로커 포트는 1~65535 사이 숫자여야 합니다.", true);
            return;
        }
        if (!int.TryParse(AutoLogoutMinutes, out var minutes) || minutes < 0)
        {
            Show("자동 로그아웃은 0 이상의 분이어야 합니다 (0 = 끔).", true);
            return;
        }
        if (!int.TryParse(MaxRows, out var rows) || rows < 50)
        {
            Show("목록 보관 줄 수는 50 이상이어야 합니다.", true);
            return;
        }

        // 화면에 없는 AdminNo·ClientId·DataFolder 등도 보존한다.
        var candidate = JsonSerializer.Deserialize<AppSettings>(JsonSerializer.Serialize(_settings))!;
        candidate.StationName = station;
        candidate.UseFakeMqtt = UseFakeMqtt;
        candidate.UseFakeDb = UseFakeDb;
        candidate.BrokerHost = host;
        candidate.BrokerPort = port;
        candidate.MySqlConnection = connection;
        candidate.AutoLogoutMinutes = minutes;
        candidate.AlarmSound = AlarmSound;
        candidate.MaxRowsInMemory = rows;

        var needsRestart =
            UseFakeMqtt != _settings.UseFakeMqtt || UseFakeDb != _settings.UseFakeDb ||
            host != _settings.BrokerHost || port != _settings.BrokerPort ||
            connection != _settings.MySqlConnection || rows != _settings.MaxRowsInMemory;

        try
        {
            _files.Save(candidate);
        }
        catch (Exception)
        {
            // 예외 원문에는 접속 문자열 등 민감한 값이 포함될 수 있으므로 표시하지 않는다.
            Show("저장하지 못했습니다. 실행 폴더의 쓰기 권한과 파일 사용 여부를 확인하세요. 기존 설정은 유지됩니다.", true);
            return;
        }

        _settings.StationName = candidate.StationName;
        _settings.UseFakeMqtt = candidate.UseFakeMqtt;
        _settings.UseFakeDb = candidate.UseFakeDb;
        _settings.BrokerHost = candidate.BrokerHost;
        _settings.BrokerPort = candidate.BrokerPort;
        _settings.MySqlConnection = candidate.MySqlConnection;
        _settings.AutoLogoutMinutes = candidate.AutoLogoutMinutes;
        _settings.AlarmSound = candidate.AlarmSound;
        _settings.MaxRowsInMemory = candidate.MaxRowsInMemory;
        _audit.Write("설정 변경", needsRestart ? "연결 설정 포함" : "화면 설정");
        Show(needsRestart
            ? "저장했습니다. 연결·데이터 설정은 프로그램을 다시 시작해야 적용됩니다. 서버·DB 접속 성공을 뜻하지는 않습니다."
            : "저장했습니다. 바로 적용됩니다.", false);
    }

    private bool ValidConnection(string connection)
    {
        if (string.IsNullOrWhiteSpace(connection))
        {
            Show("실제 이력 데이터를 사용하려면 MySQL 접속 문자열을 입력하세요.", true);
            return false;
        }
        try
        {
            // 기본 문법·필수 항목만 검사한다. 실제 인증·DB 존재 여부는 접속 후 확인한다.
            var builder = new DbConnectionStringBuilder { ConnectionString = connection };
            bool Has(params string[] keys) => keys.Any(key => builder.TryGetValue(key, out var value)
                && !string.IsNullOrWhiteSpace(value?.ToString()));
            if (!Has("Server", "Host", "Data Source", "DataSource", "Address", "Addr", "Network Address")
                || !Has("Database", "Initial Catalog") || !Has("User ID", "UserID", "Username", "User", "UID", "User name"))
            {
                Show("MySQL 접속 문자열에 서버(Server), 데이터베이스(Database), 사용자(User ID)를 입력하세요.", true);
                return false;
            }
            if (builder.TryGetValue("Port", out var portValue)
                && (!int.TryParse(portValue.ToString(), out var dbPort) || dbPort is < 1 or > 65535))
            {
                Show("MySQL Port는 1~65535 사이 숫자여야 합니다.", true);
                return false;
            }
            return true;
        }
        catch (ArgumentException)
        {
            Show("MySQL 접속 문자열 형식을 확인하세요. Server=서버;Database=DB명;User ID=계정;Password=비밀번호; 형식입니다.", true);
            return false;
        }
    }

    private void Show(string message, bool error)
    {
        Message = message;
        IsError = error;
    }
}
