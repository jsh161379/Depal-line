using DepalAdmin.Core.Pages;
using DepalAdmin.Core.Settings;
using Microsoft.Extensions.DependencyInjection;

namespace DepalAdmin.Feature.Assistant;

/// <summary>
/// 담당: 김초아 — AI 도우미 탭. 서버 PC에서 server/llm_agent.py --serve 가 켜져 있어야 실제로 답한다 (start_all.bat이 같이 켬).
/// settings UseFakeMqtt = true면 가짜 도우미로 화면만 확인.
/// </summary>
public static class AssistantModule
{
    public static IServiceCollection AddAssistantFeature(this IServiceCollection services)
    {
        services.AddSingleton<IAssistantClient>(sp =>
        {
            var settings = sp.GetRequiredService<AppSettings>();
            return settings.UseFakeMqtt ? new FakeAssistantClient() : new MqttAssistantClient(settings);
        });
        services.AddSingleton<AssistantViewModel>();
        services.AddSingleton<IPage, AssistantPage>();
        return services;
    }
}

public sealed class AssistantPage : PageBase<AssistantView>
{
    public AssistantPage(AssistantViewModel vm) : base(vm) { }
    public override string Title => "AI 도우미";
    public override int Order => 65;          // 채팅(60) 다음, 인수인계(70) 앞
}
