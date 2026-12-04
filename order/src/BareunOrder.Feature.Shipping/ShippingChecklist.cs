using CommunityToolkit.Mvvm.ComponentModel;

namespace BareunOrder.Feature.Shipping;

/// <summary>주문별 출고 전 확인. 체크만 하거나 문서를 열기만 해서는 승인되지 않는다.</summary>
public sealed partial class ShippingChecklist : ObservableObject
{
    private readonly Func<bool> _eligible;
    private DateTime? _confirmedAt;
    private string _confirmedBy = "";
    private readonly Func<bool> _historical;
    private Action<ShippingReviewRecord>? _save;
    private string? _storageError;
    private bool _restoring;
    public ShippingChecklist(Func<bool> eligible, Func<bool>? historical = null)
    { _eligible = eligible; _historical = historical ?? (() => false); }

    [ObservableProperty] private bool _productChecked;
    [ObservableProperty] private bool _packagingChecked;
    [ObservableProperty] private bool _destinationChecked;
    public DateTime? ConfirmedAt => _confirmedAt;
    public string ConfirmedBy => _confirmedBy;
    public bool IsComplete => _storageError == null && _confirmedAt != null && ProductChecked && PackagingChecked && DestinationChecked;
    public bool CanEdit => _eligible();
    public bool CanComplete => ProductChecked && PackagingChecked && DestinationChecked && !IsComplete && _eligible();
    public string StatusText => _storageError ?? (IsComplete ? $"출고 지시서 확인 완료 · {ConfirmedBy} · {ConfirmedAt:yyyy-MM-dd HH:mm}"
        : _historical() ? "출고 완료 · 확인 기록 없음" : "출고 지시서 확인 필요");
    public event Action? Completed;

    partial void OnProductCheckedChanged(bool value) => Changed();
    partial void OnPackagingCheckedChanged(bool value) => Changed();
    partial void OnDestinationCheckedChanged(bool value) => Changed();

    private void Changed()
    {
        if (_restoring) return;
        _confirmedAt = null;
        _confirmedBy = "";
        Persist();
        Notify();
    }
    public bool Complete(string staff)
    {
        if (!CanComplete) return false;
        _confirmedAt = DateTime.Now;
        _confirmedBy = string.IsNullOrWhiteSpace(staff) ? "담당자" : staff;
        if (!Persist()) { _confirmedAt = null; _confirmedBy = ""; Notify(); return false; }
        Notify();
        Completed?.Invoke();
        return true;
    }
    public void Reset()
    {
        ProductChecked = false;
        PackagingChecked = false;
        DestinationChecked = false;
        Changed();
    }
    public void NotifyEligibilityChanged()
    {
        OnPropertyChanged(nameof(CanEdit));
        OnPropertyChanged(nameof(CanComplete));
        OnPropertyChanged(nameof(StatusText));
    }
    public void AttachStore(Action<ShippingReviewRecord> save) => _save = save;
    public void Restore(ShippingReviewRecord? review)
    {
        if (review?.IsComplete != true || string.IsNullOrWhiteSpace(review.By)) return;
        // 복원은 재저장하거나 새 확인 완료 이벤트를 발생시키지 않는다.
        _restoring = true;
        try { ProductChecked = review.Product; PackagingChecked = review.Packaging; DestinationChecked = review.Destination; }
        finally { _restoring = false; }
        _confirmedAt = review.At; _confirmedBy = review.By; _storageError = null;
        OnPropertyChanged(nameof(ProductChecked)); OnPropertyChanged(nameof(PackagingChecked)); OnPropertyChanged(nameof(DestinationChecked));
        Notify();
    }
    public void ReportLoadFailure()
    { _storageError = "확인 기록을 읽지 못했습니다. 출고 전 다시 확인해 주세요."; Notify(); }
    private bool Persist()
    {
        try { _save?.Invoke(ShippingReviewRecord.From(this)); _storageError = null; return true; }
        catch (Exception) { _storageError = "확인 기록을 저장하지 못했습니다. 저장 폴더를 확인한 뒤 다시 시도하세요."; return false; }
    }
    private void Notify()
    {
        foreach (var name in new[] { nameof(ConfirmedAt), nameof(ConfirmedBy), nameof(IsComplete), nameof(CanComplete), nameof(StatusText) })
            OnPropertyChanged(name);
    }
}

public sealed record ShippingReviewRecord(bool Product, bool Packaging, bool Destination, DateTime? At, string By)
{
    public bool IsComplete => Product && Packaging && Destination && At.HasValue;
    public static ShippingReviewRecord From(ShippingChecklist checklist) => new(checklist.ProductChecked,
        checklist.PackagingChecked, checklist.DestinationChecked, checklist.ConfirmedAt, checklist.ConfirmedBy);
}
