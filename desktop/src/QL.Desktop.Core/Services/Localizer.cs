using System.ComponentModel;
using System.Globalization;
using System.Reflection;
using System.Text.Json;

namespace QL.Desktop.Core.Services;

/// <summary>
/// Traductions FR/EN (ENF-10) chargées depuis i18n/fr.json et i18n/en.json (ressources incorporées).
/// Aucune chaîne d'interface codée en dur : la vue lie {Binding Loc[cle]}.
/// Le français est la langue par défaut (Charte de la langue française).
/// Changer de langue rafraîchit toute l'interface sans redémarrer.
/// </summary>
public sealed class Localizer : INotifyPropertyChanged
{
    private readonly Dictionary<string, Dictionary<string, string>> _tables = new();

    public event PropertyChangedEventHandler? PropertyChanged;

    public static Localizer Instance { get; } = new();

    public string Language { get; private set; } = "fr";
    public CultureInfo Culture => CultureInfo.GetCultureInfo(Language == "en" ? "en-CA" : "fr-CA");

    public Localizer()
    {
        var asm = typeof(Localizer).Assembly;
        foreach (var lang in new[] { "fr", "en" })
        {
            var name = asm.GetManifestResourceNames().FirstOrDefault(n => n.EndsWith($"i18n.{lang}.json", StringComparison.Ordinal));
            if (name is null) continue;
            using var stream = asm.GetManifestResourceStream(name)!;
            _tables[lang] = JsonSerializer.Deserialize<Dictionary<string, string>>(stream) ?? new();
        }
    }

    public string this[string key] => Get(key);

    public string Get(string key)
    {
        if (_tables.TryGetValue(Language, out var t) && t.TryGetValue(key, out var v)) return v;
        if (_tables.TryGetValue("fr", out var fr) && fr.TryGetValue(key, out var f)) return f;
        return key; // clé manquante : visible pendant le développement
    }

    public string Format(string key, params object?[] args) => string.Format(Culture, Get(key), args);

    public IEnumerable<string> Keys(string lang) => _tables.TryGetValue(lang, out var t) ? t.Keys : Enumerable.Empty<string>();

    public void SetLanguage(string lang)
    {
        Language = lang == "en" ? "en" : "fr";
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs("Item[]"));
        PropertyChanged?.Invoke(this, new PropertyChangedEventArgs(nameof(Language)));
    }

    public string Money(int cents) => (cents / 100m).ToString("C", Culture);

    public string Date(DateTimeOffset? value) =>
        value is null ? "—" : value.Value.ToLocalTime().ToString("g", Culture);

    /// <summary>Message clair pour un code d'erreur de l'API (clé errors.&lt;code&gt;).</summary>
    public string Error(string code)
    {
        var key = "errors." + code;
        var text = Get(key);
        return text == key ? Get("errors.generic") : text;
    }

    public string Status(string status) => Get("status." + status);
}
