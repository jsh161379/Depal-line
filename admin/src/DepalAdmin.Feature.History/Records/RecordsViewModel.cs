using System.Collections.ObjectModel;
using System.Windows;
using CommunityToolkit.Mvvm.ComponentModel;
using CommunityToolkit.Mvvm.Input;
using DepalAdmin.Core;
using DepalAdmin.Core.Auth;
using DepalAdmin.Core.Data;
using DepalAdmin.Core.Export;

namespace DepalAdmin.Feature.History.Records;

/// <summary>
/// 지난 결과 조회. 두 가지로 본다:
///   건전지별 — 한 줄에 건전지 하나
///   회차별   — 한 줄에 회차(팔레트 한 판) 하나, 등급별 개수와 걸린 시간
/// 건전지별 표에서 한 줄을 고르면 오른쪽에 상세(외관 검사·불량 목록·전기 측정·판정 기준·시각)가 나온다.
/// </summary>
public partial class RecordsViewModel : ObservableObject
{
    private const string All = "전체";
    private const int PalletCols = 3;   // 팔레트 2줄 × 3칸 (메시지_형식 v1.4.5)

    private readonly IHistoryRepository _repo;
    private readonly HistoryDetailReader _detailReader;
    private readonly Session _session;
    private CancellationTokenSource? _detailCts;

    public ObservableCollection<HistoryRow> Rows { get; } = new();
    public ObservableCollection<RunSummary> Runs { get; } = new();
    public string[] Grades { get; } = new[] { All }.Concat(DepalAdmin.Core.Grades.All).ToArray();

    [ObservableProperty] private DateTime _from = DateTime.Today;
    [ObservableProperty] private DateTime _to = DateTime.Today;
    [ObservableProperty] private string _grade = All;
    [ObservableProperty] private string _runFilter = "";
    [ObservableProperty] private string _status = "날짜를 고르고 [조회]를 누르세요.";
    [ObservableProperty] private int _tabIndex;
    /// <summary>
    /// 지금은 쓰지 않는 이전 등급(B: 11/25 폐지, NG: 11/10 이전)이 있는 기간이면 회차별에 "이전 등급" 칸을 보여 준다.
    /// 현재 등급은 A·외관 불량·전압 불량·재분류 4가지 (통신 규약 v1.5 4장)
    /// </summary>
    [ObservableProperty] private bool _hasOldGrade;
    [ObservableProperty] private string _runNote = "";

    [ObservableProperty]
    [NotifyCanExecuteChangedFor(nameof(ExportCommand))]
    private bool _canExport;

    private List<HistoryRow> _loaded = new();
    private RunExtras _runExtras = new();

    // ── 상세 패널 ──
    public ObservableCollection<DetailSection> DetailSections { get; } = new();
    [ObservableProperty] private HistoryRow? _selectedRow;
    [ObservableProperty] private bool _hasDetail;
    [ObservableProperty] private string _detailTitle = "";
    [ObservableProperty] private string _detailGrade = "";
    [ObservableProperty] private string _detailGradeText = "";
    [ObservableProperty] private string _detailStatus = "표에서 건전지를 고르면 자세한 검사 기록이 나옵니다.";

    public RecordsViewModel(IHistoryRepository repo, HistoryDetailReader detailReader, Session session)
    {
        _repo = repo;
        _detailReader = detailReader;
        _session = session;
        _session.Changed += (_, _) => CanExport = _session.Can(Permission.ExportData);
        CanExport = _session.Can(Permission.ExportData);
    }

    partial void OnRunFilterChanged(string value) => Fill();

    [RelayCommand]
    private void Today() => (From, To) = (DateTime.Today, DateTime.Today);

    [RelayCommand]
    private void LastWeek() => (From, To) = (DateTime.Today.AddDays(-6), DateTime.Today);

    [RelayCommand]
    private async Task SearchAsync()
    {
        if (To < From)
        {
            Status = "끝 날짜가 시작 날짜보다 빠릅니다.";
            return;
        }

        Status = "조회 중…";
        try
        {
            _loaded = (await _repo.GetResultsAsync(From.Date, To.Date.AddDays(1), Grade == All ? null : Grade)).ToList();
            _runExtras = await LoadRunExtrasAsync(_loaded);
            Fill();
        }
        catch (Exception ex)
        {
            Status = $"조회하지 못했습니다: {ex.Message}  (settings.json의 MySQL 접속 정보를 확인하세요)";
        }
    }

    /// <summary>판정 기준·출고 주문. 못 읽어도 나머지 칸은 보이게 빈 값으로</summary>
    private async Task<RunExtras> LoadRunExtrasAsync(IReadOnlyList<HistoryRow> rows)
    {
        try
        {
            var extras = await _detailReader.LoadRunExtrasAsync(rows);
            RunNote = string.Join("  ", extras.Notes);
            return extras;
        }
        catch (Exception ex)
        {
            RunNote = $"판정 기준·출고 주문을 읽지 못했습니다: {ex.Message}";
            return new RunExtras();
        }
    }

    private void Fill()
    {
        var rows = string.IsNullOrWhiteSpace(RunFilter)
            ? _loaded
            : _loaded.Where(r => r.RunId.Contains(RunFilter.Trim(), StringComparison.OrdinalIgnoreCase)).ToList();

        Rows.Clear();
        foreach (var r in rows) Rows.Add(r);

        Runs.Clear();
        foreach (var run in rows.GroupBy(r => r.RunId)
                                .Select(g => new RunSummary(g.Key, g.ToList(), _runExtras.Find(g.Key)))
                                .OrderByDescending(s => s.Start))
        {
            Runs.Add(run);
        }

        HasOldGrade = Runs.Any(r => r.OldGrade > 0);
        Status = $"건전지 {Rows.Count}개, 회차 {Runs.Count}개";
    }

    // ───────────────────────── 상세 패널 ─────────────────────────

    partial void OnSelectedRowChanged(HistoryRow? value) => _ = LoadDetailAsync(value);

    private async Task LoadDetailAsync(HistoryRow? row)
    {
        _detailCts?.Cancel();
        DetailSections.Clear();
        if (row == null)
        {
            HasDetail = false;
            DetailStatus = "표에서 건전지를 고르면 자세한 검사 기록이 나옵니다.";
            return;
        }

        var cts = _detailCts = new CancellationTokenSource();
        HasDetail = true;
        DetailTitle = $"{row.RunId}  ·  {row.BatteryId}번";
        DetailGrade = row.Grade;
        DetailGradeText = row.GradeText;
        DetailStatus = "불러오는 중…";
        try
        {
            var d = await _detailReader.LoadAsync(row, cts.Token);
            if (cts.IsCancellationRequested) return;
            Show(d);
            DetailStatus = d.Found ? "" : "DB에서 이 건전지의 자세한 기록을 찾지 못했습니다. 표에 있는 값만 보여 줍니다.";
        }
        catch (OperationCanceledException)
        {
            // 다른 줄을 골랐음
        }
        catch (Exception ex)
        {
            if (!cts.IsCancellationRequested) DetailStatus = $"자세한 기록을 읽지 못했습니다: {ex.Message}";
        }
    }

    private void Show(BatteryDetail d)
    {
        DetailSections.Clear();

        // 건전지
        var battery = new DetailSection("건전지");
        battery.Add("회차", d.RunId);
        battery.Add("번호", $"{d.BatteryId}번");
        battery.Add("팔레트 칸", SlotText(d.PalletSlot));
        battery.Add("등급", Labels.Grade(d.Grade), strong: true);
        battery.Add("사유", string.IsNullOrWhiteSpace(d.Reason) ? "-" : d.Reason);
        battery.Add("배출 위치", Labels.Dest(d.Dest), strong: d.Dest == null);
        DetailSections.Add(battery);

        // 외관 검사 (YOLO)
        var vision = new DetailSection("외관 검사 (YOLO)");
        vision.Add("판정", d.VisualResult switch
        {
            "PASS" => "정상",
            "FAIL" => "불량",
            "ERROR" => "검사 실패 (카메라·모델 오류 또는 결과 없음)",
            null => "기록 없음",
            _ => d.VisualResult,
        }, strong: d.VisualResult is "FAIL" or "ERROR");
        vision.Add("신뢰도", d.VisualConfidence is double c ? $"{c * 100:0.0}%" : "-");
        vision.Add("극 방향 (카메라)", Labels.VisionPolarity(d.VisualPolarity), strong: d.VisualPolarity == "plus_up");
        vision.AddIf("모델", d.ModelVersion);
        vision.Defects = d.Defects;
        vision.DefectNote = d.DefectNote ?? (d.VisualResult == "FAIL" && d.Defects.Count == 0 ? "불량 종류 기록 없음" : null);
        DetailSections.Add(vision);

        // 전기 측정
        var elec = new DetailSection("전기 측정");
        elec.Add("측정", d.ElectricalStatus switch
        {
            "COMPLETED" => "완료",
            "SKIPPED" => "생략 (외관 불량·재분류는 측정 안 함)",
            "FAILED" => "측정 실패",
            "PENDING" => "대기",
            null => "-",
            _ => d.ElectricalStatus,
        });
        if (d.ElectricalStatus is "COMPLETED" or null || d.VOpen != null)
        {
            elec.Add("측정 극성", Labels.Polarity(d.MeasuredPolarity), strong: d.MeasuredPolarity is "reversed" or "abnormal");
            elec.Add("무부하 전압", Volt(d.VOpen));
            elec.Add("부하 전압", Volt(d.VLoad));
            elec.Add("부하 저항", Ohm(d.RLoad));
            elec.Add("내부저항", Ohm(d.RInt));
        }
        DetailSections.Add(elec);

        // 판정 기준
        var rule = new DetailSection("판정 기준");
        rule.Add("기준 버전", d.RuleVersion ?? "-");
        if (d.RuleA is { } ra) rule.Add("A", $"무부하 ≥ {ra.VOpenMin:0.00} V, 내부저항 ≤ {ra.RIntMax:0.0##} Ω");
        if (d.RuleB is { } rb) rule.Add("B (이전 기준)", $"무부하 ≥ {rb.VOpenMin:0.00} V, 내부저항 ≤ {rb.RIntMax:0.0##} Ω");
        if (d.RuleOrder == "v_open_first") rule.Add("판정 순서", "무부하 전압 먼저 → 내부저항");
        if (Basis(d) is { } basis) rule.Add("이 건전지", basis, strong: true);
        rule.Note = d.RuleNote;
        DetailSections.Add(rule);

        // 시각
        var time = new DetailSection("시각");
        time.AddIf("집기 시작", Clock(d.PickedAt));
        time.AddIf("외관 검사", Clock(d.InspectedAt));
        time.AddIf("전압 측정", Clock(d.MeasuredAt));
        time.AddIf("판정", Clock(d.GradedAt));
        time.AddIf("배출", Clock(d.SortedAt));
        time.AddIf("결과 확정", Clock(d.FinishedAt));
        if (d.PickedAt is DateTime p && d.FinishedAt is DateTime f && f >= p)
            time.Add("걸린 시간", $"{(f - p).TotalSeconds:0.0}초");
        DetailSections.Add(time);
    }

    /// <summary>
    /// 통신 규약 v1.5 4장 판정 순서 5~7 (무부하 전압 먼저)로 이 건전지가 왜 그 등급인지 한 줄로.
    /// 측정값과 기준값이 다 있을 때만. 기준에 B가 들어 있으면 11/25 이전 회차라 그때 순서(B 포함)로 설명한다.
    /// </summary>
    private static string? Basis(BatteryDetail d)
    {
        if (d.VOpen is not double v || d.RInt is not double r || d.RuleA is not { } a) return null;
        if (d.RuleB is { } b) return OldBasis(v, r, a, b);

        if (v < a.VOpenMin) return $"무부하 {v:0.000} V < {a.VOpenMin:0.00} V → 전압 낮음";
        if (r <= a.RIntMax) return $"무부하 {v:0.000} V ≥ {a.VOpenMin:0.00} V, 내부저항 {r:0.000} Ω ≤ {a.RIntMax:0.0##} Ω → A";
        return $"무부하 {v:0.000} V ≥ {a.VOpenMin:0.00} V, 내부저항 {r:0.000} Ω > {a.RIntMax:0.0##} Ω → 내부저항 큼";
    }

    /// <summary>B 등급이 있던 기준 (11/25 이전 rule_version)</summary>
    private static string OldBasis(double v, double r, RuleGrade a, RuleGrade b)
    {
        if (v < b.VOpenMin) return $"무부하 {v:0.000} V < {b.VOpenMin:0.00} V → 전압 낮음";
        if (v >= a.VOpenMin && r <= a.RIntMax) return $"무부하 {v:0.000} V ≥ {a.VOpenMin:0.00} V, 내부저항 {r:0.000} Ω ≤ {a.RIntMax:0.0##} Ω → A";
        if (r <= b.RIntMax)
        {
            var why = v < a.VOpenMin ? $"무부하 {v:0.000} V < {a.VOpenMin:0.00} V" : $"내부저항 {r:0.000} Ω > {a.RIntMax:0.0##} Ω";
            return $"A 미달 ({why}), 내부저항 ≤ {b.RIntMax:0.0##} Ω → B (이전 등급)";
        }
        return $"내부저항 {r:0.000} Ω > {b.RIntMax:0.0##} Ω → 내부저항 큼";
    }

    private static string SlotText(int? slot) => slot is int s && s > 0
        ? $"{s}번 ({(s - 1) / PalletCols + 1}줄 {(s - 1) % PalletCols + 1}칸)"
        : "-";

    private static string Volt(double? v) => v is double x ? $"{x:0.000} V" : "-";
    private static string Ohm(double? v) => v is double x ? $"{x:0.000} Ω" : "-";
    private static string? Clock(DateTime? t) => t?.ToString("yyyy-MM-dd HH:mm:ss.fff");

    [RelayCommand(CanExecute = nameof(CanExport))]
    private void Export()
    {
        string? path;
        if (TabIndex == 0)
        {
            path = CsvExport.Save($"이력_{From:yyyyMMdd}-{To:yyyyMMdd}.csv", Rows,
                ("끝난 시각", r => r.FinishedAt),
                ("회차", r => r.RunId),
                ("번호", r => r.BatteryId),
                ("칸", r => r.PalletSlot),
                ("등급", r => r.GradeText),
                ("무부하 전압(V)", r => r.VOpen),
                ("내부저항(Ω)", r => r.RInt),
                ("배출 위치", r => r.DestText),
                ("사유", r => r.Reason));
        }
        else
        {
            path = CsvExport.Save($"회차_{From:yyyyMMdd}-{To:yyyyMMdd}.csv", Runs,
                ("회차", s => s.RunId),
                ("시작", s => s.Start),
                ("끝", s => s.End),
                ("걸린 시간", s => s.DurationText),
                ("개수", s => s.Count),
                ("A", s => s.A),
                ("외관 불량", s => s.NgVisual),
                ("전압 불량", s => s.NgVoltage),
                ("이전 등급(B·NG)", s => s.OldGrade),
                ("재분류", s => s.Resort),
                ("배출 실패", s => s.SortFailed),
                ("A 비율", s => s.ARatio),
                ("평균 무부하(V)", s => s.AvgVOpen),
                ("판정 기준", s => s.RuleVersion),
                ("출고 주문", s => s.OrdersFull));
        }
        if (path != null) Status = $"저장함: {path}";
    }
}

/// <summary>
/// 회차(팔레트 한 판) 1줄. 등급 이름·배출 실패 세는 법은 메시지_형식 v1.4.5 3장 그대로.
/// </summary>
public sealed class RunSummary
{
    public RunSummary(string runId, IReadOnlyList<HistoryRow> rows, RunExtra? extra = null)
    {
        RunId = runId;
        Start = rows.Min(r => r.StartedAt ?? r.FinishedAt);
        End = rows.Max(r => r.FinishedAt);
        Count = rows.Count;
        A = rows.Count(r => r.Grade == DepalAdmin.Core.Grades.A);
        NgVisual = rows.Count(r => r.Grade == DepalAdmin.Core.Grades.NgVisual);
        NgVoltage = rows.Count(r => r.Grade == DepalAdmin.Core.Grades.NgVoltage);
        // 이전 등급: B(11/25 폐지)와 NG(11/10 이전). 현재 등급 4가지에 넣지 않고 따로 센다
        OldGrade = rows.Count(r => r.Grade is DepalAdmin.Core.Grades.B or DepalAdmin.Core.Grades.Ng);
        Resort = rows.Count(r => r.Grade == DepalAdmin.Core.Grades.Resort);
        // 배출 실패: 등급은 그대로, 사유에 "배출 실패(ARM2_FAILED)" 같은 문장이 붙는다 (3장 "배출 실패 reason")
        SortFailed = rows.Count(r => r.Reason?.Contains("배출 실패(", StringComparison.Ordinal) == true);

        // 평균 무부하 전압: 정상 측정(A·전압 불량, 이전 회차의 B)만. 접촉 불량(abnormal)은 v_open이 0 근처라 빼야 평균이 맞다
        var volts = rows.Where(r => r.VOpen != null && r.Grade is DepalAdmin.Core.Grades.A or DepalAdmin.Core.Grades.B or DepalAdmin.Core.Grades.NgVoltage)
                        .Select(r => r.VOpen!.Value).ToList();
        AvgVOpen = volts.Count == 0 ? null : Math.Round(volts.Average(), 3);

        RuleVersion = extra?.RuleVersion;
        Orders = extra?.Orders ?? (IReadOnlyList<RunOrder>)Array.Empty<RunOrder>();
    }

    public string RunId { get; }
    public DateTime? Start { get; }
    public DateTime? End { get; }
    public int Count { get; }
    public int A { get; }
    public int NgVisual { get; }
    public int NgVoltage { get; }
    /// <summary>이전 등급 개수 (B·NG)</summary>
    public int OldGrade { get; }
    public int Resort { get; }
    public int SortFailed { get; }
    public double? AvgVOpen { get; }
    public string? RuleVersion { get; }
    public IReadOnlyList<RunOrder> Orders { get; }

    public string ARatio => Count == 0 ? "-" : $"{A * 100.0 / Count:0}%";

    public string DurationText => Start is DateTime s && End is DateTime e
        ? (e - s).TotalHours >= 1 ? (e - s).ToString(@"h\:mm\:ss") : (e - s).ToString(@"mm\:ss")
        : "-";

    public string RuleText => string.IsNullOrEmpty(RuleVersion) ? "-" : RuleVersion;

    /// <summary>표: 첫 주문 + "외 n건"</summary>
    public string OrdersText => Orders.Count switch
    {
        0 => "-",
        1 => Orders[0].OrderNo,
        _ => $"{Orders[0].OrderNo} 외 {Orders.Count - 1}건",
    };

    /// <summary>마우스를 올리면·CSV: 주문마다 건전지 수까지</summary>
    public string OrdersFull => Orders.Count == 0 ? "출고 전" : string.Join(", ", Orders.Select(o => $"{o.OrderNo} ({o.BatteryCount}개)"));
}

/// <summary>상세 패널의 한 묶음 (제목 + 이름·값 줄들 + 외관 불량 목록)</summary>
public sealed class DetailSection
{
    public DetailSection(string title) => Title = title;

    public string Title { get; }
    public List<DetailItem> Items { get; } = new();
    public IReadOnlyList<DefectItem> Defects { get; set; } = Array.Empty<DefectItem>();
    public string? DefectNote { get; set; }
    public string? Note { get; set; }

    public bool HasDefects => Defects.Count > 0;

    public void Add(string label, string value, bool strong = false) => Items.Add(new DetailItem(label, value, strong));

    /// <summary>값이 없으면 줄을 넣지 않는다 (DB에 아직 채워지지 않는 칸)</summary>
    public void AddIf(string label, string? value)
    {
        if (!string.IsNullOrWhiteSpace(value)) Add(label, value);
    }
}

public sealed record DetailItem(string Label, string Value, bool Strong)
{
    public FontWeight Weight => Strong ? FontWeights.SemiBold : FontWeights.Normal;
}
