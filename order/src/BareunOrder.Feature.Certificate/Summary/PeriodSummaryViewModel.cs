using System.Globalization;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;

namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>선택지 한 개 (콤보 상자 표시 이름 + 값)</summary>
public sealed record SummaryChoice<T>(string Label, T Value) {
    public override string ToString() => Label;
}

/// <summary>
/// [LLM 요약] 보고서 탭의 요약 칸 상태 — 담당: 유동호.
/// CertificateViewModel은 이 객체 하나만 들고, 보고서가 바뀔 때 SetBundle만 불러 준다.
/// </summary>
public sealed partial class PeriodSummaryViewModel : ObservableObject {
    private static readonly CultureInfo Ko = CultureInfo.GetCultureInfo("ko-KR");

    private PeriodReportBundle? _bundle;
    private string _rangeKey = "";     // 보고서 종류·기간 (바뀌면 요약을 지움)
    private string _dataKey = "";      // 보고서 숫자 (바뀌면 요약은 남기고 '다시 생성' 안내)
    private string _genDataKey = "";   // 요약을 만들기 시작한 때의 숫자
    private CancellationTokenSource? _cts;
    private SummarySource? _source;

    /// <summary>확정·취소로 인쇄에 들어갈 요약이 바뀌었을 때 (보고서 미리보기를 다시 그리게)</summary>
    public event Action? ConfirmedChanged;

    public bool IsAvailable => PeriodSummaryOptions.Enabled;

    public IReadOnlyList<SummaryChoice<int>> LengthOptions { get; } = new[] {
        new SummaryChoice<int>("짧게 (3문장)", 3),
        new SummaryChoice<int>("자세히 (5문장)", 5),
    };

    public IReadOnlyList<SummaryChoice<SummaryFocus>> FocusOptions { get; } = new[] {
        new SummaryChoice<SummaryFocus>("전체", SummaryFocus.All),
        new SummaryChoice<SummaryFocus>("매출 중심", SummaryFocus.Sales),
        new SummaryChoice<SummaryFocus>("출고·성적서 중심", SummaryFocus.Shipping),
        new SummaryChoice<SummaryFocus>("고객 분석 중심", SummaryFocus.Customer),
    };

    public PeriodSummaryViewModel() {
        _selectedLength = LengthOptions[0];
        _selectedFocus = FocusOptions[0];
    }

    [ObservableProperty] private SummaryChoice<int> _selectedLength;
    [ObservableProperty] private SummaryChoice<SummaryFocus> _selectedFocus;

    /// <summary>편집 가능한 요약 초안</summary>
    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(HasDraft))]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    [NotifyCanExecuteChangedFor(nameof(ClearCommand))]
    private string _draft = "";

    /// <summary>초안 출처·검증 결과 안내 (예: AI 초안 — 확인 후 사용 · 검증 통과 3/3 · 2.1초)</summary>
    [ObservableProperty] private string _sourceText = "";

    /// <summary>검증에서 버린 문장과 이유 (안내 글 툴팁). 없으면 null → 툴팁 안 뜸</summary>
    [ObservableProperty] private string? _rejectedText;

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(GenerateCommand))]
    [NotifyPropertyChangedFor(nameof(GenerateButtonText))]
    private bool _isBusy;

    [ObservableProperty]
    [NotifyPropertyChangedFor(nameof(ConfirmButtonText))]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    private bool _isConfirmed;

    /// <summary>요약을 만든 뒤 보고서 숫자가 바뀜 (새 주문 등) → 확정 불가, 다시 생성 필요</summary>
    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ConfirmCommand))]
    private bool _isStale;

    public bool HasDraft => !string.IsNullOrWhiteSpace(Draft);
    public string GenerateButtonText => IsBusy ? "요약 생성 중…" : HasDraft ? "다시 생성" : "요약 생성";
    public string ConfirmButtonText => IsConfirmed ? "확정됨 (인쇄에 포함)" : "확정";

    /// <summary>인쇄·PDF에 넣을 요약. 확정하지 않았으면 null (넣지 않음).</summary>
    public string? PrintText => IsAvailable && IsConfirmed && HasDraft ? Draft.Trim() : null;

    /// <summary>인쇄 요약 칸 아래 작은 글씨</summary>
    public string PrintNote => _source == SummarySource.Llm
        ? "※ 로컬 LLM 초안을 코드로 검증한 뒤 담당자가 확인한 문장입니다. 숫자는 아래 표가 기준입니다."
        : "※ 보고서 수치로 자동 작성한 문장입니다. 숫자는 아래 표가 기준입니다.";

    /// <summary>
    /// 보고서가 다시 만들어질 때마다 호출.
    /// 기간·종류가 바뀌면 이전 요약을 지우고, 같은 기간에서 숫자만 바뀌면(새 주문 등) 요약은 남겨 두고 '다시 생성'을 안내한다.
    /// (12/8 시험: 가짜 주문이 30초마다 들어와 요약이 계속 지워지던 문제)
    /// </summary>
    public void SetBundle(PeriodReportBundle? bundle) {
        _bundle = bundle;
        var rk = RangeKey(bundle);
        var dk = DataKey(bundle);
        if (rk != _rangeKey) {
            _rangeKey = rk;
            _dataKey = dk;
            Reset();
        } else if (dk != _dataKey) {
            _dataKey = dk;
            if (HasDraft && !IsBusy) MarkStale();
        }
        GenerateCommand.NotifyCanExecuteChanged();
    }

    private bool CanGenerate() => !IsBusy && _bundle != null;

    [RelayCommand(CanExecute = nameof(CanGenerate))]
    private async Task GenerateAsync() {
        if (_bundle == null) return;
        _cts?.Cancel();
        _cts = new CancellationTokenSource();
        var token = _cts.Token;

        var input = PeriodSummaryInputBuilder.Build(_bundle, SelectedLength.Value, SelectedFocus.Value);
        _genDataKey = _dataKey;
        IsBusy = true;
        SourceText = "요약 생성 중… (로컬 LLM)";
        try {
            var result = await PeriodSummaryGenerator.GenerateAsync(input, token);
            if (token.IsCancellationRequested) return;
            _source = result.Source;
            if (IsConfirmed) {
                IsConfirmed = false;
                ConfirmedChanged?.Invoke();
            }
            Draft = result.Text;
            var secs = result.Elapsed.TotalSeconds.ToString("0.0", Ko);
            var dropped = result.Rejected?.Count ?? 0;
            SourceText = (result.Source == SummarySource.Llm
                ? $"AI 초안 — 확인 후 사용 · {result.Note} · {secs}초"
                : $"기본 문장(템플릿) — {result.Note}")
                + (dropped > 0 ? $" · 버린 문장 {dropped}개 (마우스를 올려 보기)" : "");
            RejectedText = dropped > 0 ? result.RejectedText : null;
            IsStale = false;
            if (_genDataKey != _dataKey) MarkStale();   // 만드는 동안 숫자가 바뀜
        } catch (OperationCanceledException) {
            // 기간을 바꿔서 취소됨 → Reset에서 이미 정리
        } finally {
            if (!token.IsCancellationRequested) IsBusy = false;
            OnPropertyChanged(nameof(GenerateButtonText));
        }
    }

    private bool CanConfirm() => HasDraft && !IsConfirmed && !IsStale;

    [RelayCommand(CanExecute = nameof(CanConfirm))]
    private void Confirm() {
        IsConfirmed = true;
        ConfirmedChanged?.Invoke();
    }

    private bool CanClear() => HasDraft;

    [RelayCommand(CanExecute = nameof(CanClear))]
    private void Clear() {
        var wasConfirmed = IsConfirmed;
        Reset();
        if (wasConfirmed) ConfirmedChanged?.Invoke();
    }

    partial void OnDraftChanged(string value) {
        OnPropertyChanged(nameof(GenerateButtonText));
        // 확정 뒤에 고치면 다시 확정해야 인쇄에 들어간다
        if (IsConfirmed) {
            IsConfirmed = false;
            ConfirmedChanged?.Invoke();
        }
    }

    /// <summary>숫자가 바뀐 요약: 글은 남기되 확정을 풀고 다시 생성하도록 안내</summary>
    private void MarkStale() {
        IsStale = true;
        if (IsConfirmed) {
            IsConfirmed = false;
            ConfirmedChanged?.Invoke();
        }
        SourceText = "⚠ 요약을 만든 뒤 보고서 숫자가 바뀌었습니다 (새 주문 등). [다시 생성]을 눌러 주세요. 이 문장은 확정할 수 없습니다.";
        RejectedText = null;
    }

    private void Reset() {
        _cts?.Cancel();
        _cts = null;
        _source = null;
        IsBusy = false;
        IsConfirmed = false;
        IsStale = false;
        Draft = "";
        SourceText = "";
        RejectedText = null;
        OnPropertyChanged(nameof(GenerateButtonText));
    }

    private static string RangeKey(PeriodReportBundle? b) => b == null
        ? ""
        : string.Join('|', b.Kind, b.IsCustomRange, b.Start.ToString("yyyyMMdd"), b.End.ToString("yyyyMMdd"));

    private static string DataKey(PeriodReportBundle? b) => b == null
        ? ""
        : string.Join('|', b.Now.Orders.Count, b.Now.OrderCount, b.Now.Sales, b.Now.CancelCount,
            b.Previous.OrderCount, b.Previous.Sales, b.ShippedOrderCount, b.IssuedCertCount);
}
