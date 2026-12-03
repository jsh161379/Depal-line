using System.IO;
using System.Text.Encodings.Web;
using System.Text.Json;
using DepalAdmin.Core.Settings;

namespace DepalAdmin.Feature.Settings;

public interface ISettingsFileStore
{
    void Save(AppSettings settings);
}

/// <summary>같은 폴더에서 임시 파일을 완성한 뒤 교체한다. 실패 시 기존 파일을 유지한다.</summary>
public sealed class SettingsFileStore : ISettingsFileStore
{
    private readonly string _folder;
    public SettingsFileStore(string folder) => _folder = folder;

    public void Save(AppSettings settings)
    {
        var destination = Path.Combine(_folder, "settings.local.json");
        var temporary = Path.Combine(_folder, $"settings.local.{Guid.NewGuid():N}.tmp");
        try
        {
            var json = JsonSerializer.SerializeToUtf8Bytes(settings, new JsonSerializerOptions
            {
                WriteIndented = true,
                Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
            });
            using (var file = new FileStream(temporary, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                file.Write(json);
                file.Flush(flushToDisk: true);
            }
            if (File.Exists(destination)) File.Replace(temporary, destination, null);
            else File.Move(temporary, destination);
        }
        finally
        {
            try { if (File.Exists(temporary)) File.Delete(temporary); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }
}
