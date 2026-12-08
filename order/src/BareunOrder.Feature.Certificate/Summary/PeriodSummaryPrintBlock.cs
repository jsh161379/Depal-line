using System.Windows;
using System.Windows.Documents;
using System.Windows.Media;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] 인쇄·PDF용 "요약" 칸 — 담당: 유동호.
/// OrderPeriodReportPrinter가 1번 표 앞에 이 블록 하나만 넣는다 (요약이 없으면 아무것도 넣지 않음).
/// </summary>
public static class PeriodSummaryPrintBlock {
    private static readonly Brush Ink = new SolidColorBrush(Color.FromRgb(0x1B, 0x23, 0x30));
    private static readonly Brush Sub = new SolidColorBrush(Color.FromRgb(0x56, 0x61, 0x73));
    private static readonly Brush Fill = new SolidColorBrush(Color.FromRgb(0xF0, 0xF4, 0xFA));
    private static readonly Brush Edge = new SolidColorBrush(Color.FromRgb(0x1D, 0x5F, 0xD1));

    /// <summary>확정된 요약 문장으로 블록을 만들어 doc에 넣는다. 요약이 비어 있으면 아무것도 하지 않는다.</summary>
    public static void AddTo(FlowDocument doc, string? summary, string sourceNote) {
        if (!PeriodSummaryOptions.Enabled || string.IsNullOrWhiteSpace(summary)) return;

        var section = new Section {
            Background = Fill,
            BorderBrush = Edge,
            BorderThickness = new Thickness(3, 0, 0, 0),
            Padding = new Thickness(10, 6, 10, 6),
            Margin = new Thickness(0, 10, 0, 4),
        };
        section.Blocks.Add(new Paragraph(new Run("요약")) {
            FontSize = 12,
            FontWeight = FontWeights.Bold,
            Foreground = Ink,
            Margin = new Thickness(0, 0, 0, 3),
        });
        section.Blocks.Add(new Paragraph(new Run(summary.Trim())) {
            FontSize = 11,
            Foreground = Ink,
            LineHeight = 17,
            Margin = new Thickness(0),
        });
        section.Blocks.Add(new Paragraph(new Run(sourceNote)) {
            FontSize = 9,
            Foreground = Sub,
            Margin = new Thickness(0, 3, 0, 0),
        });
        doc.Blocks.Add(section);
    }
}
