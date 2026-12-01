using System.Windows;

namespace DepalAdmin.Feature.History.Records;

/// <summary>
/// DataGrid 칸(DataGridColumn)은 화면 트리에 없어서 DataContext를 못 받는다.
/// 리소스에 이걸 두고 Data="{Binding}"으로 ViewModel을 넘겨, 칸의 Visibility 등을 ViewModel 값에 묶을 때 쓴다.
/// </summary>
public sealed class BindingProxy : Freezable
{
    public static readonly DependencyProperty DataProperty =
        DependencyProperty.Register(nameof(Data), typeof(object), typeof(BindingProxy));

    public object? Data
    {
        get => GetValue(DataProperty);
        set => SetValue(DataProperty, value);
    }

    protected override Freezable CreateInstanceCore() => new BindingProxy();
}
