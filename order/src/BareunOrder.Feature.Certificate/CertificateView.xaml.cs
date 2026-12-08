using System.Windows.Controls;
using System.Windows.Input;

namespace BareunOrder.Feature.Certificate;

public partial class CertificateView : UserControl {
    public CertificateView() {
        InitializeComponent();
        DataContextChanged += (_, e) =>
        {
            if (e.OldValue is CertificateViewModel oldVm)
                oldVm.ReportBundleChanged -= RefreshReportPreview;
            if (e.NewValue is CertificateViewModel newVm)
                newVm.ReportBundleChanged += RefreshReportPreview;

            RefreshReportPreview();
        };
    }

    /// <summary>
    /// 보고서 탭 휠 스크롤. 미리보기(FlowDocumentScrollViewer)와 요약 입력칸이 휠을 가져가서
    /// 마우스가 종이 위에 있으면 바깥 스크롤이 안 움직이던 문제를 막는다.
    /// </summary>
    private void ReportScroll_PreviewMouseWheel(object sender, MouseWheelEventArgs e) {
        ReportScroll.ScrollToVerticalOffset(ReportScroll.VerticalOffset - e.Delta * 0.4);   // 한 칸(120)에 약 48px
        e.Handled = true;
    }

    private void RefreshReportPreview() {
        if (DataContext is not CertificateViewModel vm || vm.ReportBundle == null) {
            ReportPreviewViewer.Document = null;
            return;
        }
        if (!vm.IsReportTab) return;

        var doc = OrderPeriodReportPrinter.BuildDocument(vm.ReportBundle, vm.OperatorName, vm.Summary.PrintText, vm.Summary.PrintNote);   // [LLM 요약]
        doc.PageWidth = double.NaN;
        doc.ColumnWidth = double.NaN;
        ReportPreviewViewer.Document = doc;
    }
}