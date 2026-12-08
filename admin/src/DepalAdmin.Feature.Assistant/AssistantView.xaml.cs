using System.Windows.Controls;
using System.Windows.Threading;

namespace DepalAdmin.Feature.Assistant;

public partial class AssistantView : UserControl
{
    public AssistantView()
    {
        InitializeComponent();
        DataContextChanged += (_, e) =>
        {
            if (e.NewValue is not AssistantViewModel vm) return;
            vm.ScrollToEndRequested += (_, _) =>
                Dispatcher.InvokeAsync(() => Scroller.ScrollToEnd(), DispatcherPriority.Background);
        };
    }
}
