using BareunOrder.Core.Pages;
using Microsoft.Extensions.DependencyInjection;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using BareunOrder.Core.Settings;

namespace BareunOrder.Feature.Shipping;

/// <summary>담당: 노원종 — F2 출고·배송</summary>
public static class ShippingModule
{
    public static IServiceCollection AddShippingFeature(this IServiceCollection services)
    {
        services.AddSingleton<IShippingDialogs, ShippingDialogs>();
        services.AddSingleton<IShippingReviewStore>(provider =>
        {
            var settings = provider.GetRequiredService<AppSettings>();
            var scope = settings.UseFakeOrders ? "demo" : Convert.ToHexString(SHA256.HashData(
                Encoding.UTF8.GetBytes(settings.MqttHost + ":" + settings.MqttPort)));
            return new ShippingReviewFileStore(Path.Combine(AppContext.BaseDirectory, "data", "shipping-reviews", scope));
        });
        services.AddSingleton<ShippingViewModel>();
        services.AddSingleton<IPage, ShippingPage>();
        return services;
    }
}

public sealed class ShippingPage : PageBase<ShippingView>
{
    public ShippingPage(ShippingViewModel vm) : base(vm) { }
    public override string Title => "출고·배송";
    public override int Order => 20;
}
