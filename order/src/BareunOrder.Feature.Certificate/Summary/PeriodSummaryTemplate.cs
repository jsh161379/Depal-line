namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] LLM을 쓸 수 없을 때의 기본 문장 — 담당: 유동호.
/// 같은 사실 목록을 코드가 그대로 끼워 넣으므로 숫자가 항상 맞다 (설계 초안 7번).
/// </summary>
public static class PeriodSummaryTemplate {
    public static List<string> Build(SummaryInput input) {
        var p = input.Period;
        var lines = new List<string>();

        var orders = input.Find("orders");
        var sales = input.Find("sales");

        if (input.NoOrders) {
            lines.Add("선택 기간에 접수된 주문이 없습니다.");
            return lines;
        }

        if (orders != null && sales != null)
            lines.Add($"선택 기간 주문은 {orders.Value}, 매출은 {sales.Value}입니다.");

        if (p.HasPrevious && sales?.Change != null) {
            var verb = sales.Dir switch {
                FactDir.Up => "늘었습니다",
                FactDir.Down => "줄었습니다",
                _ => "같았습니다",
            };
            lines.Add(sales.Dir == FactDir.Same
                ? $"매출은 {p.PreviousLabel}와 같았습니다."
                : $"{p.PreviousLabel} 대비 매출은 {Unsigned(sales.Change)} {verb}.");
        }

        var top = input.Find("top_product");
        if (top != null) lines.Add($"매출 1위 상품은 {top.Value}입니다.");

        var cert = input.Find("cert_rate");
        if (cert != null) lines.Add($"성적서 발급률은 {cert.Value}입니다.");
        else if (input.Find("ship_rate") is { } ship) lines.Add($"출고율은 {ship.Value}입니다.");

        return lines.Take(Math.Max(input.Sentences, 2)).ToList();
    }

    /// <summary>"-41,000원 (-3.2%)" → "41,000원(3.2%)" (방향은 동사로 쓰므로 부호를 뺀다)</summary>
    private static string Unsigned(string change) =>
        change.Replace("+", "").Replace("-", "").Replace(" (", "(");
}
