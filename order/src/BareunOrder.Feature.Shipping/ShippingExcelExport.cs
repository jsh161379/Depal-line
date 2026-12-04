using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Text;
using System.Xml.Linq;

namespace BareunOrder.Feature.Shipping;

/// <summary>주문마다 시트를 나눈 .xlsx. 고객 입력은 수식이 아닌 문자열로 기록한다.</summary>
public static class ShippingExcelExport
{
    private static readonly XNamespace Main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main";
    private static readonly XNamespace Rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
    private static readonly XNamespace PackageRel = "http://schemas.openxmlformats.org/package/2006/relationships";
    private static readonly CultureInfo Invariant = CultureInfo.InvariantCulture;

    public static void Save(string path, IReadOnlyList<ShippingDocumentData> orders, bool statement, string staff, DateTime issuedAt)
    {
        if (orders.Count == 0) throw new ArgumentException("저장할 주문이 없습니다.", nameof(orders));
        using var stream = new FileStream(path, FileMode.Create, FileAccess.Write);
        using var zip = new ZipArchive(stream, ZipArchiveMode.Create);
        void Write(string name, XDocument document)
        {
            using var output = zip.CreateEntry(name).Open();
            document.Save(output);
        }
        var types = (XNamespace)"http://schemas.openxmlformats.org/package/2006/content-types";
        var content = new XElement(types + "Types",
            new XElement(types + "Default", new XAttribute("Extension", "rels"), new XAttribute("ContentType", "application/vnd.openxmlformats-package.relationships+xml")),
            new XElement(types + "Default", new XAttribute("Extension", "xml"), new XAttribute("ContentType", "application/xml")));
        void Type(string name, string value) => content.Add(new XElement(types + "Override", new XAttribute("PartName", "/" + name), new XAttribute("ContentType", value)));
        Type("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml");
        Type("xl/styles.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml");
        var sheets = new XElement(Main + "sheets");
        var relations = new XElement(PackageRel + "Relationships");
        for (var i = 0; i < orders.Count; i++)
        {
            var number = i + 1;
            var part = $"worksheets/sheet{number}.xml";
            Type("xl/" + part, "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml");
            var name = $"{number}_{orders[i].No}";
            name = new string(name.Where(c => !"[]:*?/\\".Contains(c)).Take(31).ToArray());
            sheets.Add(new XElement(Main + "sheet", new XAttribute("name", name), new XAttribute("sheetId", number), new XAttribute(Rel + "id", "rId" + number)));
            relations.Add(new XElement(PackageRel + "Relationship", new XAttribute("Id", "rId" + number), new XAttribute("Type", Rel.NamespaceName + "/worksheet"), new XAttribute("Target", part)));
            Write("xl/" + part, BuildSheet(orders[i], statement, staff, issuedAt));
        }
        relations.Add(new XElement(PackageRel + "Relationship", new XAttribute("Id", "styles"), new XAttribute("Type", Rel.NamespaceName + "/styles"), new XAttribute("Target", "styles.xml")));
        Write("[Content_Types].xml", new XDocument(content));
        Write("_rels/.rels", new XDocument(new XElement(PackageRel + "Relationships",
            new XElement(PackageRel + "Relationship", new XAttribute("Id", "workbook"), new XAttribute("Type", Rel.NamespaceName + "/officeDocument"), new XAttribute("Target", "xl/workbook.xml")))));
        Write("xl/_rels/workbook.xml.rels", new XDocument(relations));
        Write("xl/workbook.xml", new XDocument(new XElement(Main + "workbook", new XAttribute(XNamespace.Xmlns + "r", Rel),
            new XElement(Main + "bookViews", new XElement(Main + "workbookView", new XAttribute("activeTab",0))), sheets,
            new XElement(Main + "calcPr", new XAttribute("calcId", "191029"), new XAttribute("fullCalcOnLoad", "1")))));
        Write("xl/styles.xml", Styles());
    }

    private static XDocument BuildSheet(ShippingDocumentData order, bool statement, string staff, DateTime issuedAt)
    {
        var last = statement ? "E" : "C";
        var data = new XElement(Main + "sheetData");
        var merges = new XElement(Main + "mergeCells");
        XElement Text(string cell, string? text, int style = 0) => new(Main + "c", new XAttribute("r", cell), new XAttribute("s", style),
            new XAttribute("t", "inlineStr"), new XElement(Main + "is", new XElement(Main + "t", new XAttribute(XNamespace.Xml + "space", "preserve"), text ?? "")));
        XElement Number(string cell, double value, int style, string? formula = null) => new(Main + "c", new XAttribute("r", cell), new XAttribute("s", style),
            formula == null ? null : new XElement(Main + "f", formula), new XElement(Main + "v", value.ToString("R", Invariant)));
        void Merge(string range) => merges.Add(new XElement(Main + "mergeCell", new XAttribute("ref", range)));
        void Row(int r, params XElement[] cells) => data.Add(new XElement(Main + "row", new XAttribute("r", r), cells));
        Row(1, Text("A1", statement ? "거래명세서" : "출고 지시서", 1)); Merge("A1:" + last + "1");
        void Info(int r, string label, string value)
        {
            var lines = Math.Max(1, value.Split('\n').Sum(line => Math.Max(1, (int)Math.Ceiling(line.Sum(c => c > 127 ? 2.0 : 1.0) / (statement ? 58 : 40)))));
            data.Add(new XElement(Main + "row", new XAttribute("r", r), new XAttribute("ht", Math.Min(409, Math.Max(22, lines * 16))), new XAttribute("customHeight", 1), Text("A" + r, label), Text("B" + r, value)));
            Merge($"B{r}:{last}{r}");
        }
        Info(2, "주문번호", order.No); Info(3, "접수 시각", order.ReceivedAt.ToString("yyyy-MM-dd HH:mm", Invariant));
        Info(4, "상태", order.Status); Info(5, "받는 분", order.Name); Info(6, "연락처", order.Phone);
        Info(7, "배송지", order.Address); Info(8, "요청사항", order.Memo); Info(9, "택배사", order.Courier);
        Info(10, "송장 번호", order.Tracking);
        var review = order.Review;
        Info(11, "지시서 확인", review?.IsComplete == true ? $"{review.By} · {review.At:yyyy-MM-dd HH:mm}"
            : (order.Status is "배송 중" or "배송 완료") ? "출고 완료 · 확인 기록 없음" : "확인 미완료");
        Info(12, "발행", $"{issuedAt:yyyy-MM-dd HH:mm} · {staff}");
        var headers = statement ? new[] { "상품", "팩 수", "건전지 수", "단가", "금액" } : new[] { "상품", "팩 수", "건전지 수" };
        Row(14, headers.Select((h, i) => Text($"{(char)('A' + i)}14", h, 2)).ToArray());
        var row = 15;
        foreach (var item in order.Items)
        {
            var cells = new List<XElement> { Text("A" + row, item.Name, 7), Number("B" + row, item.Qty, 8), Number("C" + row, item.BatteryCount, 8) };
            if (statement) { cells.Add(Number("D" + row, item.Price, 9)); cells.Add(Number("E" + row, item.Amount, 9, $"B{row}*D{row}")); }
            var lines = Math.Max(1, (int)Math.Ceiling(item.Name.Sum(c => c > 127 ? 2.0 : 1.0) / 42));
            data.Add(new XElement(Main + "row", new XAttribute("r",row++), new XAttribute("ht",Math.Min(409,Math.Max(22,lines*16))), new XAttribute("customHeight",1),cells));
        }
        var end = row - 1;
        string Sum(string col) => end < 15 ? "0" : $"SUM({col}15:{col}{end})";
        var totals = new List<XElement> { Text("A" + row, "합계", 6), Number("B" + row, order.Items.Sum(i => i.Qty), 10, Sum("B")),
            Number("C" + row, order.Items.Sum(i => i.BatteryCount), 10, Sum("C")) };
        if (statement) { totals.Add(Text("D" + row, "", 6)); totals.Add(Number("E" + row, order.Items.Sum(i => i.Amount), 11, Sum("E"))); }
        Row(row, totals.ToArray());
        var widths = statement ? new[] { 45, 13, 16, 17, 19 } : new[] { 45, 18, 25 };
        return new XDocument(new XElement(Main + "worksheet",
            new XElement(Main + "sheetPr", new XElement(Main + "pageSetUpPr", new XAttribute("fitToPage", 1))),
            new XElement(Main + "sheetViews", new XElement(Main + "sheetView", new XAttribute("workbookViewId", 0), new XAttribute("showGridLines", 0))),
            new XElement(Main + "sheetFormatPr", new XAttribute("defaultRowHeight", 22)),
            new XElement(Main + "cols", widths.Select((w, i) => new XElement(Main + "col", new XAttribute("min", i + 1), new XAttribute("max", i + 1), new XAttribute("width", w), new XAttribute("customWidth", 1)))),
            data, merges, new XElement(Main + "pageMargins", new XAttribute("left", 0.3), new XAttribute("right", 0.3), new XAttribute("top", 0.5), new XAttribute("bottom", 0.5), new XAttribute("header", 0.2), new XAttribute("footer", 0.2)),
            new XElement(Main + "pageSetup", new XAttribute("paperSize", 9), new XAttribute("orientation", "portrait"), new XAttribute("fitToWidth", 1), new XAttribute("fitToHeight", 0))));
    }

    private static XDocument Styles() => XDocument.Parse("""
    <styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
      <numFmts count="1"><numFmt numFmtId="165" formatCode="#,##0&quot;원&quot;"/></numFmts>
      <fonts count="3"><font><sz val="10"/><name val="Malgun Gothic"/></font><font><b/><sz val="14"/><name val="Malgun Gothic"/></font><font><b/><sz val="10"/><name val="Malgun Gothic"/></font></fonts>
      <fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FFE3ECFB"/><bgColor indexed="64"/></patternFill></fill></fills>
      <borders count="2"><border/><border><left style="thin"><color rgb="FFD5DAE1"/></left><right style="thin"><color rgb="FFD5DAE1"/></right><top style="thin"><color rgb="FFD5DAE1"/></top><bottom style="thin"><color rgb="FFD5DAE1"/></bottom></border></borders>
      <cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>
      <cellXfs count="12">
        <xf numFmtId="0" fontId="0" fillId="0" borderId="0"><alignment vertical="top" wrapText="1"/></xf>
        <xf numFmtId="0" fontId="1" fillId="0" borderId="0"/>
        <xf numFmtId="0" fontId="2" fillId="2" borderId="1"><alignment horizontal="center"/></xf>
        <xf numFmtId="0" fontId="0" fillId="0" borderId="0"/>
        <xf numFmtId="3" fontId="0" fillId="0" borderId="0"/>
        <xf numFmtId="165" fontId="0" fillId="0" borderId="0"/>
        <xf numFmtId="0" fontId="2" fillId="2" borderId="1"/>
        <xf numFmtId="0" fontId="0" fillId="0" borderId="1"><alignment vertical="top" wrapText="1"/></xf>
        <xf numFmtId="3" fontId="0" fillId="0" borderId="1"/>
        <xf numFmtId="165" fontId="0" fillId="0" borderId="1"/>
        <xf numFmtId="3" fontId="2" fillId="2" borderId="1"/>
        <xf numFmtId="165" fontId="2" fillId="2" borderId="1"/>
      </cellXfs>
      <cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>
    </styleSheet>
    """);
}
