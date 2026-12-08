using System.Globalization;
using BareunOrder.Feature.Stats;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] 보고서 데이터(PeriodReportBundle) → 사실 목록 — 담당: 유동호.
/// 증감·비율·순위 계산은 모두 여기(코드)에서 끝낸다. 새 DB 조회는 하지 않는다.
/// </summary>
public static class PeriodSummaryInputBuilder {
    private static readonly CultureInfo Ko = CultureInfo.GetCultureInfo("ko-KR");

    /// <summary>선택지(문장 수·중점)에 맞춰 사실을 골라 F1… 번호를 매긴 입력을 만든다.</summary>
    public static SummaryInput Build(PeriodReportBundle b, int sentences, SummaryFocus focus) {
        var period = new SummaryPeriod(
            Kind: b.KindLabel,
            Range: b.PeriodRangeText,
            HasPrevious: b.HasPreviousData,
            PreviousLabel: b.PreviousLabel,
            PreviousRange: b.PreviousRangeText);

        var all = BuildFacts(b);
        var picked = Select(all, focus, max: sentences <= 3 ? 4 : 8);
        var numbered = picked.Select((f, i) => f with { Id = $"F{i + 1}" }).ToList();
        // 사실이 적으면 문장 수도 줄인다 (남는 문장을 비교 표현 등으로 지어 채우지 않게)
        var count = Math.Max(PeriodSummaryOptions.MinSentences, Math.Min(sentences, numbered.Count));
        return new SummaryInput(period, count, focus, numbered, all, NoOrders: b.Now.OrderCount == 0);
    }

    /// <summary>보고서에서 만들 수 있는 사실 전체 (값이 없는 항목은 빠진다)</summary>
    public static List<SummaryFact> BuildFacts(PeriodReportBundle b) {
        var now = b.Now;
        var prev = b.Previous;
        var hasPrev = b.HasPreviousData;
        var list = new List<SummaryFact>();

        list.Add(IntFact("orders", "주문 수", now.OrderCount, prev.OrderCount, "건", hasPrev, FactGroup.Core));
        list.Add(IntFact("sales", "매출", now.Sales, prev.Sales, "원", hasPrev, FactGroup.Core));

        if (now.OrderCount > 0) {
            list.Add(IntFact("avg_order", "주문당 평균 매출", now.AverageOrder, prev.AverageOrder, "원", hasPrev, FactGroup.Sales));
            list.Add(IntFact("packs", "판매 팩 수", now.PackCount, prev.PackCount, "팩", hasPrev, FactGroup.Sales));
        }

        if (now.Orders.Count > 0) {
            var diff = Math.Round(now.CancelRate - prev.CancelRate, 1);
            var dir = !hasPrev ? FactDir.None : diff > 0 ? FactDir.Up : diff < 0 ? FactDir.Down : FactDir.Same;
            string? change = !hasPrev ? null : diff == 0 ? "변동 없음" : $"{Sign(diff)}{Math.Abs(diff).ToString("0.0", Ko)}%p";
            list.Add(new SummaryFact("cancel_rate", "취소율", $"{now.CancelRate.ToString("0.0", Ko)}%", FactGroup.Sales, change, dir));
        }

        var topProduct = now.ByProduct.Where(p => p.Sales > 0).OrderByDescending(p => p.Sales).FirstOrDefault();
        if (topProduct != null && now.Sales > 0)
            list.Add(new SummaryFact("top_product", "매출 1위 상품",
                $"{topProduct.Name} (매출의 {Share(topProduct.Sales, now.Sales)})", FactGroup.Sales));

        if (b.Days > 1) {
            var topDay = now.ByDay.Where(d => d.Sales > 0).OrderByDescending(d => d.Sales).FirstOrDefault();
            if (topDay != null)
                list.Add(new SummaryFact("top_day", "매출 최고일",
                    $"{topDay.Date.ToString("M월 d일", Ko)} ({topDay.Sales.ToString("N0", Ko)}원)", FactGroup.Sales));
        }

        if (now.OrderCount > 0) {
            var shipped = b.ShippedOrderCount;
            list.Add(new SummaryFact("ship_rate", "출고율",
                $"{Rate(shipped, now.OrderCount)} ({now.OrderCount.ToString("N0", Ko)}건 중 {shipped.ToString("N0", Ko)}건)", FactGroup.Shipping));
        }
        if (b.ShippedOrderCount > 0)
            list.Add(new SummaryFact("cert_rate", "성적서 발급률",
                $"{Rate(b.IssuedCertCount, b.ShippedOrderCount)} (출고 {b.ShippedOrderCount.ToString("N0", Ko)}건 중 발급 {b.IssuedCertCount.ToString("N0", Ko)}건)",
                FactGroup.Shipping));
        if (now.OrderCount > 0 && b.UnshippedOrderCount > 0)
            list.Add(new SummaryFact("unshipped", "미출고 주문", $"{b.UnshippedOrderCount.ToString("N0", Ko)}건", FactGroup.Shipping));

        if (now.Sales > 0) {
            var personal = b.CustomerTypes.FirstOrDefault(c => c.Label == "개인")?.Sales ?? 0;
            var company = b.CustomerTypes.FirstOrDefault(c => c.Label == "기업")?.Sales ?? 0;
            if (personal + company > 0)
                list.Add(new SummaryFact("customer_type", "개인·기업 매출 비중",
                    $"개인 {Share(personal, now.Sales)}, 기업 {Share(company, now.Sales)}", FactGroup.Customer));

            var topRegion = b.Regions.Where(r => r.Label != "선택 안 함" && r.Sales > 0).OrderByDescending(r => r.Sales).FirstOrDefault();
            if (topRegion != null)
                list.Add(new SummaryFact("top_region", "매출 1위 지역",
                    $"{topRegion.Label} (매출의 {Share(topRegion.Sales, now.Sales)})", FactGroup.Customer));

            var topAge = b.AgeGroups.Where(a => a.Label != "선택 안 함" && a.Sales > 0).OrderByDescending(a => a.Sales).FirstOrDefault();
            if (topAge != null)
                list.Add(new SummaryFact("top_age", "매출 1위 연령대",
                    $"{topAge.Label} (매출의 {Share(topAge.Sales, now.Sales)})", FactGroup.Customer));
        }

        return list;
    }

    /// <summary>
    /// 중점에 맞는 사실을 고른다. 주문 수·매출은 항상 넣고, 나머지는 중점 묶음 → important → 원래 순서로 채운다.
    /// </summary>
    public static List<SummaryFact> Select(IReadOnlyList<SummaryFact> all, SummaryFocus focus, int max) {
        var want = focus switch {
            SummaryFocus.Sales => FactGroup.Sales,
            SummaryFocus.Shipping => FactGroup.Shipping,
            SummaryFocus.Customer => FactGroup.Customer,
            _ => (FactGroup?)null,
        };
        var core = all.Where(f => f.Group == FactGroup.Core);
        var rest = all.Where(f => f.Group != FactGroup.Core)
            .Select((f, i) => (f, i))
            .OrderByDescending(x => want != null && x.f.Group == want)
            .ThenByDescending(x => x.f.Important)
            .ThenBy(x => x.i)
            .Select(x => x.f);
        // 중점이 정해졌으면 그 묶음만 (전체일 때만 섞어서)
        if (want != null) rest = rest.Where(f => f.Group == want);
        return core.Concat(rest).Take(max).ToList();
    }

    // ───────────── 숫자 문구 ─────────────

    private static SummaryFact IntFact(string key, string label, int nowVal, int prevVal, string unit, bool hasPrev, FactGroup group) {
        var value = $"{nowVal.ToString("N0", Ko)}{unit}";
        if (!hasPrev) return new SummaryFact(key, label, value, group);

        var diff = nowVal - prevVal;
        if (diff == 0) return new SummaryFact(key, label, value, group, "변동 없음", FactDir.Same);

        var dir = diff > 0 ? FactDir.Up : FactDir.Down;
        var diffText = $"{Sign(diff)}{Math.Abs(diff).ToString("N0", Ko)}{unit}";
        if (prevVal <= 0)   // 비교 기간 0 → 증감률 없이 증감 값만
            return new SummaryFact(key, label, value, group, diffText, dir);

        var pct = 100.0 * diff / prevVal;
        var pctText = $"{Sign(pct)}{Math.Abs(pct).ToString("0.0", Ko)}%";
        return new SummaryFact(key, label, value, group, $"{diffText} ({pctText})", dir,
            Important: Math.Abs(pct) >= PeriodSummaryOptions.ImportantChangePercent);
    }

    private static string Sign(double v) => v > 0 ? "+" : "-";

    /// <summary>비중 (정수 %). 예: 41%</summary>
    private static string Share(int part, int total) =>
        total <= 0 ? "0%" : $"{Math.Round(100.0 * part / total).ToString("0", Ko)}%";

    /// <summary>비율 (소수 1자리, .0이면 생략). 예: 95%, 86.7%</summary>
    private static string Rate(int part, int total) =>
        total <= 0 ? "0%" : $"{(100.0 * part / total).ToString("0.#", Ko)}%";
}
