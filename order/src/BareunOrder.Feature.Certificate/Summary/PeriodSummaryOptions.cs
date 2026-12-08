namespace BareunOrder.Feature.Certificate.Summary;

/// <summary>
/// [LLM 요약] 기간 보고서 요약 문장 설정 — 담당: 유동호.
///
/// 끄기: Enabled = false → 보고서 화면의 요약 칸과 인쇄·PDF의 "요약" 칸이 모두 사라진다 (나머지 보고서는 그대로).
/// 완전 제거: README의 "LLM 요약 제거 방법"을 따른다 (이 Summary 폴더 삭제 + [LLM 요약] 표시 줄 삭제).
/// </summary>
public static class PeriodSummaryOptions {
    /// <summary>요약 기능 사용 여부. false면 화면·인쇄 어디에도 나오지 않는다.</summary>
    public static readonly bool Enabled = true;

    /// <summary>
    /// Ollama 주소. 환경 변수 DEPAL_OLLAMA_URL이 있으면 그 값을 쓴다
    /// (예: 서버 PC Ollama를 쓸 때 http://192.168.1.9:11434).
    /// </summary>
    public static string OllamaUrl =>
        Environment.GetEnvironmentVariable("DEPAL_OLLAMA_URL") is { Length: > 0 } url
            ? url.TrimEnd('/')
            : "http://127.0.0.1:11434";

    /// <summary>모델 이름 (ollama list로 확인). 환경 변수 DEPAL_OLLAMA_MODEL로 바꿀 수 있다.</summary>
    public static string Model =>
        Environment.GetEnvironmentVariable("DEPAL_OLLAMA_MODEL") is { Length: > 0 } m ? m : "exaone3.5:2.4b";

    /// <summary>LLM 응답 제한 시간. 넘으면 기본 문장(템플릿)으로 대체한다. 첫 호출은 모델을 메모리에 올리느라 느릴 수 있다.</summary>
    public static readonly TimeSpan Timeout = TimeSpan.FromSeconds(20);

    /// <summary>증감률 절댓값이 이 값 이상이면 important (먼저 쓰게 함)</summary>
    public const double ImportantChangePercent = 10.0;

    /// <summary>한 문장 최대 글자 수</summary>
    public const int MaxSentenceLength = 120;

    /// <summary>검증 뒤 남은 문장이 이보다 적으면 기본 문장(템플릿)으로 대체</summary>
    public const int MinSentences = 2;
}
