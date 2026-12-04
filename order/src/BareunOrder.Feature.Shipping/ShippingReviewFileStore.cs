using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace BareunOrder.Feature.Shipping;

public interface IShippingReviewStore
{
    ShippingReviewRecord? Load(ShippingRow row);
    void Save(ShippingRow row, ShippingReviewRecord review);
}

/// <summary>이 PC의 확인 기록. 주문·송장 내용이 달라지면 이전 확인을 복원하지 않는다.</summary>
public sealed class ShippingReviewFileStore(string folder) : IShippingReviewStore
{
    private sealed record Entry(string Fingerprint, ShippingReviewRecord Review);
    private static string Hash(string text) => Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(text)));
    private string FileName(ShippingRow row) => Path.Combine(folder, Hash(row.Order.No) + ".json");
    private static string Fingerprint(ShippingRow row) => Hash(JsonSerializer.Serialize(new
    {
        row.Order.No, row.Order.Name, row.Order.Phone, row.Order.Address, row.Order.Memo,
        row.Order.Items, row.Order.Total, row.Courier, Tracking = row.NormalizedTracking,
    }));

    public ShippingReviewRecord? Load(ShippingRow row)
    {
        var file = FileName(row);
        if (!File.Exists(file)) return null;
        var entry = JsonSerializer.Deserialize<Entry>(File.ReadAllText(file));
        return entry?.Fingerprint == Fingerprint(row) && entry.Review.IsComplete
            && !string.IsNullOrWhiteSpace(entry.Review.By) ? entry.Review : null;
    }

    public void Save(ShippingRow row, ShippingReviewRecord review)
    {
        Directory.CreateDirectory(folder);
        var file = FileName(row);
        var temporary = Path.Combine(folder, Guid.NewGuid().ToString("N") + ".tmp");
        try
        {
            var bytes = JsonSerializer.SerializeToUtf8Bytes(new Entry(Fingerprint(row), review));
            using (var stream = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                stream.Write(bytes);
                stream.Flush(true);
            }
            if (File.Exists(file)) File.Replace(temporary, file, null);
            else File.Move(temporary, file);
        }
        finally
        {
            if (File.Exists(temporary)) File.Delete(temporary);
        }
    }
}
