using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Documents;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace BareunOrder.Feature.Shipping;

/// <summary>기존 통계 PDF와 같은 페이지 이미지 방식. 프린터 없이 A4 문서를 저장한다.</summary>
public static class ShippingDocumentExport
{
    public static void SaveAtomically(string destination, Action<string> save)
    {
        var temporary = Path.Combine(Path.GetDirectoryName(Path.GetFullPath(destination))!, Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            save(temporary);
            if (File.Exists(destination)) File.Replace(temporary, destination, null);
            else File.Move(temporary, destination);
        }
        finally { if (File.Exists(temporary)) File.Delete(temporary); }
    }
    public static void SavePdf(FlowDocument document, string path)
    {
        const double width = 793.7, height = 1122.5, scale = 2;
        document.PageWidth = width; document.PageHeight = height; document.ColumnWidth = width;
        var paginator = ((IDocumentPaginatorSource)document).DocumentPaginator;
        paginator.PageSize = new Size(width,height);
        paginator.ComputePageCount();
        var pages = new List<(byte[] Jpeg, int W, int H)>();
        for (var i=0;i<paginator.PageCount;i++)
        {
            using var page = paginator.GetPage(i);
            var w=(int)Math.Ceiling(width*scale);var h=(int)Math.Ceiling(height*scale);
            var bitmap = new RenderTargetBitmap(w,h,96*scale,96*scale,PixelFormats.Pbgra32);
            var white = new DrawingVisual();
            using(var drawing=white.RenderOpen()) drawing.DrawRectangle(Brushes.White,null,new Rect(0,0,width,height));
            bitmap.Render(white);bitmap.Render(page.Visual);
            var jpeg = new JpegBitmapEncoder { QualityLevel = 95 };
            jpeg.Frames.Add(BitmapFrame.Create(bitmap));
            using var stream = new MemoryStream();jpeg.Save(stream);
            pages.Add((stream.ToArray(),w,h));
        }
        WritePdf(path,pages);
    }
    private static void WritePdf(string path, IReadOnlyList<(byte[] Jpeg, int W, int H)> pages)
    {
        const string a4 = "595.28 841.89";   // A4 (pt)
        using var fs = new FileStream(path, FileMode.Create, FileAccess.Write);
        var offsets = new List<long>();

        void Ascii(string text)
        {
            var b = Encoding.ASCII.GetBytes(text);
            fs.Write(b, 0, b.Length);
        }
        void BeginObj() { offsets.Add(fs.Position); Ascii($"{offsets.Count} 0 obj\n"); }

        // 번호: 1 카탈로그, 2 페이지 목록, 페이지마다 3개 (페이지, 그림, 내용)
        int PageObj(int i) => 3 + i * 3;

        Ascii("%PDF-1.4\n");
        BeginObj(); Ascii("<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
        BeginObj();
        Ascii($"<< /Type /Pages /Count {pages.Count} /Kids [{string.Join(" ", pages.Select((_, i) => $"{PageObj(i)} 0 R"))}] >>\nendobj\n");

        for (var i = 0; i < pages.Count; i++)
        {
            var (jpeg, w, h) = pages[i];
            var content = $"q {a4.Split(' ')[0]} 0 0 {a4.Split(' ')[1]} 0 0 cm /Im0 Do Q";

            BeginObj();
            Ascii($"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {a4}] " +
                  $"/Resources << /XObject << /Im0 {PageObj(i) + 1} 0 R >> >> /Contents {PageObj(i) + 2} 0 R >>\nendobj\n");

            BeginObj();
            Ascii($"<< /Type /XObject /Subtype /Image /Width {w} /Height {h} /ColorSpace /DeviceRGB " +
                  $"/BitsPerComponent 8 /Filter /DCTDecode /Length {jpeg.Length} >>\nstream\n");
            fs.Write(jpeg, 0, jpeg.Length);
            Ascii("\nendstream\nendobj\n");

            BeginObj();
            Ascii($"<< /Length {content.Length} >>\nstream\n{content}\nendstream\nendobj\n");
        }

        var xref = fs.Position;
        Ascii($"xref\n0 {offsets.Count + 1}\n0000000000 65535 f \n");
        foreach (var o in offsets) Ascii($"{o:D10} 00000 n \n");
        Ascii($"trailer\n<< /Size {offsets.Count + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n");
    }

}
