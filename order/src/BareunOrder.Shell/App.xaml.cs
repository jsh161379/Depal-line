using System.Windows;
using BareunOrder.Core.Comm;
using BareunOrder.Core.Data;
using BareunOrder.Core.Pages;
using BareunOrder.Core.Settings;
using BareunOrder.Feature.Auth;
using BareunOrder.Feature.Customers;
using BareunOrder.Feature.Messages;
using BareunOrder.Feature.Orders;
using BareunOrder.Feature.Certificate;
using BareunOrder.Feature.Shipping;
using BareunOrder.Feature.Stats;
using BareunOrder.Feature.Stock;
using Microsoft.Extensions.DependencyInjection;

namespace BareunOrder.Shell;

/// <summary>담당: (미정) — 시작 코드. 모든 탭을 여기서 한 번씩 등록한다.</summary>
public partial class App : Application
{
    private ServiceProvider? _services;
    private AccountClient? _accounts;

    protected override async void OnStartup(StartupEventArgs e)
    {
        base.OnStartup(e);

        DispatcherUnhandledException += (_, args) =>
        {
            MessageBox.Show(args.Exception.Message, "오류", MessageBoxButton.OK, MessageBoxImage.Warning);
            args.Handled = true;
        };

        var settings = AppSettings.Load(AppContext.BaseDirectory);
        if (settings.LoadWarning != null)   // 설정 파일이 깨졌으면 켜자마자 알림 (포트폴리오 ㊳)
            MessageBox.Show(settings.LoadWarning + "\n\n고친 뒤 프로그램을 다시 켜세요.", "설정 파일 확인",
                MessageBoxButton.OK, MessageBoxImage.Warning);
        // ── 로그인 (12/05: 관리자 프로그램과 같은 계정, 작업자·관리자만. 가짜 모드·DB 연결 없음이면 건너뜀) ──
        var accounts = _accounts = new AccountClient(settings);
        var session = new AuthSession { Required = AccountClient.IsLoginRequired(settings) };
        if (session.Required)
        {
            ShutdownMode = ShutdownMode.OnExplicitShutdown;   // 로그인 창을 닫아도 메인 창 전에 꺼지지 않게
            var user = LoginWindow.Run(accounts);
            if (user == null)
            {
                Shutdown();
                return;
            }
            session.SignIn(user);
            settings.Operator = user.Name;   // 담당자 이름이 들어가던 곳(주문 처리자, 성적서, 채팅 등)이 로그인한 사람으로
        }

        var services = new ServiceCollection();

        // ── 공통 ──
        services.AddSingleton(settings);
        services.AddSingleton(accounts);
        services.AddSingleton(session);
        services.AddSingleton<Navigator>();
        services.AddSingleton<IOrderClient>(_ => settings.UseFakeOrders
            ? new FakeOrderClient()
            : new MqttOrderClient(settings));
        services.AddSingleton<OrderStore>();
        services.AddSingleton<IChatClient>(_ => settings.UseFakeOrders
            ? new FakeChatClient()
            : new MqttChatClient(settings));
        services.AddSingleton<ChatStore>();
        services.AddSingleton<LineSupplyReader>();   // 라인 A 등급 남은 수 (F2·F3 공통, 규약 v1.0.2 6장)

        // ── 탭 (순서는 각 페이지의 Order) ──
        services.AddOrdersFeature();      // F1 주문
        services.AddShippingFeature();    // F2 출고·배송
        services.AddStockFeature();       // F3 재고
        services.AddStatsFeature();       // F4 통계
        services.AddCustomersFeature();   // F5 고객·문의
        services.AddCertificateFeature(); // F6 검사 성적서
        services.AddMessagesFeature();    // F7 라인 메시지

        // ── 메인 창 ──
        services.AddSingleton<MainViewModel>();
        services.AddSingleton<MainWindow>();

        _services = services.BuildServiceProvider();

        var window = _services.GetRequiredService<MainWindow>();
        MainWindow = window;
        ShutdownMode = ShutdownMode.OnMainWindowClose;
        window.Show();

        var store = _services.GetRequiredService<OrderStore>();
        store.Write($"설정: {settings.LoadedFrom}{(settings.UseFakeOrders ? " (가짜 모드)" : "")}" +
                    (settings.LoadWarning != null ? " — 설정 파일 경고 있음" : ""), "시스템");
        store.Write(session.User is { } u ? $"로그인: {u.Name} ({u.Id}, {u.RoleText})" : "로그인 건너뜀 (가짜 모드 또는 DB 연결 없음)", "시스템");
        await store.StartAsync();
        await _services.GetRequiredService<ChatStore>().StartAsync();
        await _services.GetRequiredService<LineSupplyReader>().StartAsync();
    }

    protected override void OnExit(ExitEventArgs e)
    {
        if (_services != null)
        {
            var store = _services.GetRequiredService<OrderStore>();
            var chat = _services.GetRequiredService<ChatStore>();
            _services.GetRequiredService<LineSupplyReader>().Stop();
            Task.Run(async () =>
            {
                await chat.StopAsync();
                await store.StopAsync();
            }).Wait(TimeSpan.FromSeconds(2));
            _services.Dispose();
        }
        _accounts?.Dispose();   // 직접 만든 인스턴스는 컨테이너가 정리하지 않음
        base.OnExit(e);
    }
}
