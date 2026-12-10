using CommunityToolkit.Mvvm.ComponentModel;
using QL.Desktop.Core.Services;

namespace QL.Desktop.Core.ViewModels;

/// <summary>
/// Base des écrans : état occupé, message d'erreur et message de succès.
/// RunAsync centralise la gestion des erreurs : l'API inaccessible donne un message
/// clair au lieu d'un plantage (exigence A.8.3).
/// </summary>
public abstract class ViewModelBase : ObservableObject
{
    private bool _isBusy;
    private string? _error;
    private string? _info;

    public Localizer Loc => Localizer.Instance;

    public bool IsBusy
    {
        get => _isBusy;
        set => SetProperty(ref _isBusy, value);
    }

    public string? Error
    {
        get => _error;
        set => SetProperty(ref _error, value);
    }

    public string? Info
    {
        get => _info;
        set => SetProperty(ref _info, value);
    }

    protected async Task<bool> RunAsync(Func<Task> action)
    {
        if (IsBusy) return false;
        IsBusy = true;
        Error = null;
        Info = null;
        try
        {
            await action();
            return true;
        }
        catch (ApiUnavailableException)
        {
            Error = Loc.Error("api_unavailable");
        }
        catch (ApiException ex)
        {
            Error = DescribeError(ex);
        }
        finally
        {
            IsBusy = false;
        }
        return false;
    }

    /// <summary>Peut être redéfini pour des messages plus précis (ex. cueillette).</summary>
    protected virtual string DescribeError(ApiException ex) => Loc.Error(ex.Code);
}
