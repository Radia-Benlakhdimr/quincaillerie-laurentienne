using System.Text.Json;

namespace QL.Desktop.Core.Services;

/// <summary>
/// Configuration de l'application. L'URL de l'API est configurable (cahier 6.3) :
/// 1) variable d'environnement QL_API_URL, sinon 2) appsettings.json à côté de l'exécutable.
/// Aucun secret n'est stocké ici.
/// </summary>
public sealed class AppSettings
{
    public string ApiBaseUrl { get; set; } = "http://localhost:8000";
    public string Language { get; set; } = "fr";
    public int RequestTimeoutSeconds { get; set; } = 20;

    public static AppSettings Load(string? directory = null)
    {
        var settings = new AppSettings();
        var path = Path.Combine(directory ?? AppContext.BaseDirectory, "appsettings.json");
        if (File.Exists(path))
        {
            try
            {
                var loaded = JsonSerializer.Deserialize<AppSettings>(File.ReadAllText(path),
                    new JsonSerializerOptions { PropertyNameCaseInsensitive = true });
                if (loaded != null) settings = loaded;
            }
            catch (JsonException)
            {
                // Fichier invalide : on garde les valeurs par défaut plutôt que de planter.
            }
        }
        var env = Environment.GetEnvironmentVariable("QL_API_URL");
        if (!string.IsNullOrWhiteSpace(env)) settings.ApiBaseUrl = env;
        settings.ApiBaseUrl = settings.ApiBaseUrl.TrimEnd('/');
        return settings;
    }
}
