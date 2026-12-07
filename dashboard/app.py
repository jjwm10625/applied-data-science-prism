"""Hilingual 관리자용 발송 대상 조회 화면."""

from html import escape
from io import BytesIO
import base64
import math
import os
from pathlib import Path
import re
import xml.etree.ElementTree as ET
import zipfile

import pandas as pd
import streamlit as st

from data import filter_targets, load_decisions


PROJECT_ROOT = Path(__file__).resolve().parents[1]
LOCAL_CSV = PROJECT_ROOT / "processed_kst" / "발송대상판정_전체일자.csv"
DOWNLOAD_CSV = Path.home() / "Downloads" / "발송대상판정_전체일자.csv"
STYLE_PATH = Path(__file__).with_name("styles.css")
LOGO_PATH = PROJECT_ROOT / "assets" / "images" / "hilingual-branding.svg"
USER_COLUMN_WIDTHS = [2.1, 2.7, 1.25, 1.4, 1.3, 1.3, 1.35]
PROFILE_COLUMNS = ["preferred_hour", "preferred_weekday", "preferred_feature"]
FEATURE_LABELS = {"diary": "일기", "vocabulary": "단어", "pronunciation": "발음", "social": "소셜", "Unknown": "확인 불가"}
WEEKDAY_LABELS = dict(zip(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"], ["월요일", "화요일", "수요일", "목요일", "금요일", "토요일", "일요일"]))
SCREEN_STYLE = """
:root { --mint: #e45425; --ink: #242424; }
header[data-testid="stHeader"] {
    background: transparent;
    box-shadow: none;
    border-bottom: none;
}
[data-testid="stAppDeployButton"] { display: none; }
.stApp { background: #f5f8fa; }
[data-testid="stMainBlockContainer"] {
    padding-top: 3.5rem;
    max-width: 1460px;
}
[data-testid="stMain"] h1 {
    font-size: 1.8rem !important;
    font-weight: 750;
    letter-spacing: -.04em;
    padding-top: 0;
    padding-bottom: .35rem;
    color: #242424;
}
[data-testid="stMain"] h3 {
    font-size: 1.25rem !important;
    font-weight: 700;
    padding-top: .2rem;
    padding-bottom: .35rem;
}
[data-testid="stMain"] p { font-size: .94rem; line-height: 1.55; }
[data-testid="stCaptionContainer"] p { font-size: .8rem; color: #7b8794; }
[data-testid="stSidebarUserContent"] { padding-top: 1.5rem; }
.brand {
    display: flex;
    align-items: center;
    gap: .6rem;
    font-size: 1.4rem;
    letter-spacing: -.03em;
    margin: .25rem 0 1.6rem;
    color: #242424;
}
.brand img { width: 45px; height: 45px; flex-shrink: 0; object-fit: contain; }
[data-testid="stSidebar"] [role="radiogroup"] label {
    padding: .65rem .8rem;
    margin-bottom: .2rem;
}
[data-testid="stSidebar"] [role="radiogroup"] label > div:first-child {
    display: none;
}
[data-testid="stSidebar"] [role="radiogroup"] label:focus-within {
    outline: 2px solid #ec9a7d;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    color: #7b341c;
    background: #fff0e8;
    box-shadow: inset 3px 0 #ff6b3b;
}
.st-key-summary_people, .st-key-summary_targets, .st-key-summary_ratio {
    background: white;
    border: 1px solid #e1e3e6;
    border-radius: 12px 11px 13px 10px;
    box-shadow: 0 2px 0 #24242408;
}
.st-key-summary_targets { border-top: 3px solid #ff6b3b; }
[data-testid="stMetricValue"] { font-size: 1.85rem; letter-spacing: -.04em; }
.st-key-summary_targets [data-testid="stMetricValue"],
.st-key-summary_ratio [data-testid="stMetricValue"] { color: #b34721; }
.st-key-risk_list {
    border: 1px solid #dedfe2;
    border-radius: 13px 12px 15px 11px;
    box-shadow: 0 2px 0 #24242408;
}
.st-key-risk_list [data-testid="stVerticalBlock"] { gap: .65rem; }
.st-key-risk_list [data-testid="stButton"] button {
    font-size: .85rem;
    min-height: 2.15rem;
    color: #5e2e1d !important;
    border-color: #ead7cc;
    background: #fffaf7;
}
.st-key-risk_list [data-testid="stButton"] button:hover {
    background: #fff0e6;
    border-color: #e38a69;
}
.risk-track { height: 8px; background: #edf1f3; }
.risk-fill { background: #ff6b3b; }
.risk-cell { gap: .6rem; min-height: 2.15rem; }
.risk-cell strong { font-size: .9rem; min-width: 3.5rem; }
.criterion { font-size: .85rem; letter-spacing: normal; }
.st-key-user_details { background: #fff7f1; border: 1px solid #efddcf; }
[data-testid="stTextInput"] [data-baseweb="input"]:focus-within {
    border-color: #e46b40;
}
@media (min-width: 900px) {
    [data-testid="stSidebar"] { min-width: 15rem !important; max-width: 15rem !important; }
}
@media (max-width: 850px) {
    [data-testid="stMainBlockContainer"] { padding: 3.5rem 1rem 1.5rem; }
}
"""


def logo_svg() -> str:
    """공식 벡터의 H! 영역을 흰색 정사각형 아이콘으로 구성한다."""
    root = ET.fromstring(LOGO_PATH.read_text(encoding="utf-8"))
    wordmark = root.find(".//{http://www.w3.org/2000/svg}path")
    if wordmark is None:
        raise ValueError("공식 브랜딩 파일에서 로고 경로를 찾을 수 없습니다.")
    # 첫 번째 경로는 전체 워드마크이다. H와 느낌표가 있는 영역만 잘라 표시한다.
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="1040 445 280 280" '
        'width="64" height="64" style="overflow:hidden">'
        '<rect x="1040" y="445" width="280" height="280" rx="44" fill="white"/>'
        f'<path d="{escape(wordmark.attrib["d"], quote=True)}" fill="#242424"/></svg>'
    )


def brand_markup() -> str:
    """SVG를 이미지로 삽입해 HTML 처리 과정에서도 로고를 보존한다."""
    encoded = base64.b64encode(logo_svg().encode("utf-8")).decode("ascii")
    return (
        '<div class="brand">'
        f'<img src="data:image/svg+xml;base64,{encoded}" alt="Hilingual 로고" '
        'width="45" height="45">Hilingual</div>'
    )


def default_csv() -> str:
    configured = os.environ.get("HILINGUAL_DECISIONS_CSV")
    if configured:
        return configured
    return str(LOCAL_CSV if LOCAL_CSV.is_file() else DOWNLOAD_CSV)


@st.cache_data(show_spinner=False, max_entries=2)
def cached_decisions(path: str, modified_ns: int, size: int) -> pd.DataFrame:
    # 수정 시각과 용량도 캐시 키에 포함해 같은 경로의 파일 교체를 감지한다.
    return load_decisions(Path(path))


@st.cache_data(show_spinner=False, max_entries=2)
def cached_profiles(path: str, modified_ns: int, size: int) -> pd.DataFrame:
    """날짜별 앱 연동용 CSV를 압축 해제 없이 읽는다."""
    frames = []
    summary = None
    with zipfile.ZipFile(path) as archive:
        for member in archive.infolist():
            name = Path(member.filename).name
            if name == "batch_validation_summary.csv":
                if summary is not None:
                    raise ValueError("ZIP에 개인화 검증 요약표가 중복되어 있습니다.")
                summary = pd.read_csv(BytesIO(archive.read(member)), encoding="utf-8-sig")
            match = re.fullmatch(r"personalized_notification_app_(\d{4}-\d{2}-\d{2})\.csv", name)
            if not match:
                continue
            frame = pd.read_csv(BytesIO(archive.read(member)), encoding="utf-8-sig", dtype="string")
            required = {"user_id", *PROFILE_COLUMNS}
            if not required.issubset(frame.columns):
                raise ValueError(f"{name}의 개인화 필수 컬럼을 확인해 주세요.")
            frame = frame[["user_id", *PROFILE_COLUMNS]].copy()
            frame["user_id"] = frame["user_id"].str.strip()
            if frame["user_id"].isna().any() or frame["user_id"].eq("").any():
                raise ValueError(f"{name}에 비어 있는 사용자 ID가 있습니다.")
            frame["reference_date"] = pd.to_datetime(match[1], format="%Y-%m-%d")
            for column in PROFILE_COLUMNS:
                frame[column] = frame[column].str.strip().replace("", pd.NA)
            hours = pd.to_numeric(frame["preferred_hour"], errors="coerce")
            invalid_hour = frame["preferred_hour"].notna() & (
                hours.isna() | ~hours.between(0, 23) | hours.mod(1).ne(0)
            )
            if invalid_hour.any():
                raise ValueError(f"{name}의 선호 시간은 0~23의 정수여야 합니다.")
            if (frame["preferred_weekday"].notna() & ~frame["preferred_weekday"].isin(WEEKDAY_LABELS)).any():
                raise ValueError(f"{name}의 요일 표기를 확인해 주세요.")
            frame["preferred_hour"] = hours.astype("Int64")
            frames.append(frame)
    if not frames:
        raise ValueError("날짜별 personalized_notification_app_YYYY-MM-DD.csv 파일이 없습니다.")
    profiles = pd.concat(frames, ignore_index=True)
    if profiles.empty:
        raise ValueError("개인화 CSV에 사용자 데이터가 없습니다.")
    if profiles.duplicated(["user_id", "reference_date"]).any():
        raise ValueError("개인화 ZIP에 동일한 사용자·파일 기준일이 중복되어 있습니다.")

    # 실제 프로필 기준일은 제공된 검증표에서 당일 사용이 확인되는 경우만 표시한다.
    profiles["profile_reference_date"] = pd.NaT
    summary_columns = {"reference_date", "generated_rows", "exact_date_profile", "previous_date_profile", "no_profile", "duplicate_user_id"}
    if summary is not None and summary_columns.issubset(summary.columns):
        summary["reference_date"] = pd.to_datetime(summary["reference_date"], errors="coerce")
        if summary["reference_date"].isna().any() or summary["reference_date"].duplicated().any():
            raise ValueError("개인화 검증표의 기준일이 올바르지 않거나 중복되어 있습니다.")
        counts = profiles.groupby("reference_date").size()
        for column in summary_columns - {"reference_date"}:
            summary[column] = pd.to_numeric(summary[column], errors="coerce")
        exact = summary.loc[
            summary["generated_rows"].eq(summary["reference_date"].map(counts))
            & summary["exact_date_profile"].eq(summary["generated_rows"])
            & summary["previous_date_profile"].eq(0)
            & summary["no_profile"].eq(0)
            & summary["duplicate_user_id"].eq(0), "reference_date"
        ]
        matched = profiles["reference_date"].isin(exact)
        profiles.loc[matched, "profile_reference_date"] = profiles.loc[matched, "reference_date"]
    return profiles


def personal_summary(user: pd.Series) -> tuple[str, str, str]:
    """목록과 상세에서 동일한 한글 선호 정보 표기를 사용한다."""
    if pd.isna(user.get("_profile_match", pd.NA)):
        return ("개인화 없음",) * 3
    feature = user.get("preferred_feature")
    weekday = user.get("preferred_weekday")
    hour = user.get("preferred_hour")
    return (
        "확인 불가" if pd.isna(feature) else FEATURE_LABELS.get(str(feature), str(feature)),
        "확인 불가" if pd.isna(weekday) else WEEKDAY_LABELS[str(weekday)],
        "확인 불가" if pd.isna(hour) else f"{int(hour):02d}시",
    )


def show_details(user: pd.Series) -> None:
    feature, weekday, hour = (escape(value) for value in personal_summary(user))
    profile_date = user.get("profile_reference_date", pd.NaT)
    file_date = user.get("profile_file_date", pd.NaT)
    if pd.notna(profile_date):
        profile_note = f"프로필 기준일 {profile_date:%Y-%m-%d} · 제공 검증표에서 당일 프로필 사용 확인"
    elif pd.notna(file_date):
        profile_note = f"개인화 파일 기준일 {file_date:%Y-%m-%d} · 실제 프로필 기준일은 분석용 데이터 확인 필요"
    else:
        profile_note = "해당 기준일·사용자의 개인화 결과가 연결되어 있지 않습니다."
    with st.container(key="user_details"):
        st.html(
            '<div style="padding:12px 16px;" '
            f'aria-label="{escape(str(user["user_id"]))} 개인화 정보">'
            '<div style="font-weight:700;margin-bottom:10px;">사용자 이용 패턴</div>'
            '<div style="display:flex;flex-wrap:wrap;gap:12px 28px;font-size:14px;">'
            '<div style="flex:1;min-width:160px;">'
            f'<strong>선호 학습 기능</strong><br>{feature}</div>'
            '<div style="flex:1;min-width:160px;">'
            f'<strong>주요 이용 요일</strong><br>{weekday}</div>'
            '<div style="flex:1;min-width:160px;">'
            f'<strong>주요 이용 시간</strong><br>{hour}{" KST" if pd.notna(user.get("preferred_hour")) else ""}</div>'
            '</div>'
            '<div style="margin-top:12px;color:#536477;font-size:14px;">'
            f'{profile_note}<br>'
            f'판정 기준일 {user["reference_date"]:%Y-%m-%d} · '
            f'적용 임계값 {user["threshold"]:.2%}'
            '</div></div>'
        )


def render_user_row(user: pd.Series) -> None:
    user_id = str(user["user_id"])
    columns = st.columns(USER_COLUMN_WIDTHS, vertical_alignment="center", gap="small")
    columns[0].markdown(f"**{escape(user_id)}**")
    probability = float(user["churn_prob"])
    with columns[1]:
        st.html(
            '<div class="risk-cell">'
            '<div class="risk-track"><div class="risk-fill" '
            f'style="width:{probability * 100:.3f}%"></div></div>'
            f'<strong>{probability:.1%}</strong></div>'
        )
    recency = user.get("recency_days", float("nan"))
    columns[2].write("정보 없음" if pd.isna(recency) else f"{recency:g}일 전")
    for column, value in zip(columns[3:6], personal_summary(user)):
        column.write(value)
    with columns[6]:
        is_open = st.session_state.detail_user == user_id
        if st.button(
            "닫기" if is_open else "정보 보기", key=f"detail_{user_id}",
            width="stretch",
        ):
            st.session_state.detail_user = None if is_open else user_id
            st.rerun()
    if st.session_state.detail_user == user_id:
        show_details(user)


def render_targets(data: pd.DataFrame, dataset_key: tuple, profiles: pd.DataFrame | None) -> None:
    title, date_control = st.columns([3, 1], vertical_alignment="center")
    with title:
        st.title("이탈 위험 사용자")
        st.write("위험 기준에 해당하는 사용자의 예측 결과와 이용 정보를 확인합니다")
    dates = sorted(data["reference_date"].unique(), reverse=True)
    with date_control:
        reference_date = pd.Timestamp(st.selectbox(
            "기준일", dates, format_func=lambda value: f"{value:%Y-%m-%d}",
            key=f"reference_date_{dataset_key}",
        ))

    context = (*dataset_key, reference_date.isoformat())
    day_data, all_targets = filter_targets(data, reference_date)
    if profiles is not None:
        day_profiles = profiles.loc[profiles["reference_date"].eq(reference_date)].copy()
        day_profiles["profile_file_date"] = day_profiles["reference_date"]
        day_profiles["_profile_match"] = True
        all_targets = all_targets.merge(
            day_profiles, on=["user_id", "reference_date"], how="left", validate="one_to_one", sort=False
        )
    if st.session_state.get("date_context") != context:
        st.session_state.date_context = context
        st.session_state.detail_user = None
        st.session_state.result_page = 1
        st.session_state.search_user = ""

    people, targets, ratio = st.columns(3)
    with people.container(border=True, key="summary_people"):
        st.metric("분석 사용자", f"{day_data['user_id'].nunique():,}명")
    with targets.container(border=True, key="summary_targets"):
        st.metric("이탈 위험 사용자", f"{len(all_targets):,}명")
    with ratio.container(border=True, key="summary_ratio"):
        st.metric("위험 사용자 비율", f"{len(all_targets) / len(day_data):.1%}")

    thresholds = sorted(day_data["threshold"].unique())
    threshold_text = " · ".join(f"{value:.2%}" for value in thresholds)
    st.caption(
        f"데이터 기준일 {reference_date:%Y-%m-%d} · 판정 임계값 {threshold_text}"
        " · 위험군은 제공된 CSV의 판정 결과를 따릅니다"
    )

    with st.container(border=True, key="risk_list"):
        st.subheader("위험 사용자 목록")
        search, criterion = st.columns([2, 1])
        with search:
            query = st.text_input(
                "사용자 ID 검색", placeholder="사용자 ID 검색", key="search_user",
                label_visibility="collapsed",
            )
        with criterion:
            sort_order = st.selectbox(
                "예측 확률 정렬",
                ["내림차순", "오름차순"],
                key="probability_order", label_visibility="collapsed",
            )
        filtered = all_targets
        if query.strip():
            filtered = filtered.loc[filtered["user_id"].str.contains(query.strip(), regex=False)]
        filtered = filtered.sort_values(
            ["churn_prob", "user_id"],
            ascending=[sort_order == "오름차순", True],
            kind="stable",
        )
        # 날짜·검색·정렬 조건이 바뀌면 첫 페이지로 이동하고 상세를 접는다.
        filter_key = (context, query.strip(), sort_order)
        if st.session_state.get("filter_context") != filter_key:
            st.session_state.filter_context = filter_key
            st.session_state.result_page = 1
            st.session_state.detail_user = None

        st.caption(f"선택한 기준일의 이탈 위험 사용자 {len(filtered):,}명")
        if profiles is None:
            st.caption("개인화 ZIP을 연결하면 선호 기능·요일·시간을 표시합니다.")
        elif all_targets.get("_profile_match", pd.Series(dtype=bool)).isna().any():
            missing_count = int(all_targets["_profile_match"].isna().sum())
            st.caption(f"이 날짜의 개인화 정보가 없는 사용자 {missing_count:,}명은 ‘개인화 없음’으로 표시합니다.")
        st.divider()
        headers = st.columns(USER_COLUMN_WIDTHS, gap="small")
        labels = ("사용자 ID", "7일 미접속 예측 확률", "최근 활동", "선호 기능", "주요 요일", "주요 시간", "상세")
        for column, label in zip(headers, labels):
            column.markdown(f"**{label}**")

        page_size = 10
        pages = max(1, math.ceil(len(filtered) / page_size))
        page = min(st.session_state.result_page, pages)
        start = (page - 1) * page_size
        if filtered.empty:
            st.info("조건에 맞는 이탈 위험 사용자가 없습니다.")
        else:
            for _, user in filtered.iloc[start:start + page_size].iterrows():
                with st.container(key=f"row_{user['user_id']}"):
                    render_user_row(user)
                st.divider()

        previous, position, following = st.columns([1, 6, 1], vertical_alignment="center")
        with previous:
            if st.button("이전", disabled=page == 1, width="stretch"):
                st.session_state.result_page = page - 1
                st.rerun()
        with position:
            end = min(start + page_size, len(filtered))
            st.caption(f"{start + 1 if len(filtered) else 0}–{end} / {len(filtered):,}명 · {page}/{pages}페이지")
        with following:
            if st.button("다음", disabled=page == pages, width="stretch"):
                st.session_state.result_page = page + 1
                st.rerun()


def render_data_guide(data: pd.DataFrame, profiles: pd.DataFrame | None) -> None:
    st.title("데이터 안내")
    st.write("기준일별 이탈 위험과 개인화 이용 패턴을 해석할 때 확인하는 기준입니다.")
    with st.container(border=True):
        st.subheader("현재 연결된 데이터")
        start, end = data["reference_date"].agg(["min", "max"])
        st.write(f"기준일 범위: {start:%Y-%m-%d} ~ {end:%Y-%m-%d}")
        period, observations, users = st.columns(3)
        period.metric("선택 가능한 기준일", f"{data['reference_date'].nunique():,}개")
        observations.metric("전체 관측 행", f"{len(data):,}행")
        users.metric("전체 고유 사용자", f"{data['user_id'].nunique():,}명")
        st.caption(
            f"선택 가능한 기준일 {data['reference_date'].nunique():,}개. "
            "같은 사용자가 여러 기준일에 등장하므로 전체 관측 행 수와 사용자 수는 다릅니다."
        )
        if "version" in data:
            versions = ", ".join(sorted(data["version"].dropna().astype(str).unique()))
            st.write(f"예측에 사용한 관찰 기간: {versions}")

    with st.container(border=True):
        st.subheader("목록과 지표를 읽는 방법")
        st.markdown(
            "- **기준일**은 예측 결과가 작성된 날짜입니다. 최근 활동의 ‘N일 전’도 이 날짜를 기준으로 읽습니다.\n"
            "- **7일 미접속 예측 확률**은 기준일 이후 7일 동안 앱에 접속하지 않을 위험의 모델 추정값입니다.\n"
            "- **분석 사용자**는 선택한 날짜의 전체 사용자, **이탈 위험 사용자**는 해당 날짜에서 위험군으로 판정된 사용자입니다.\n"
            "- **위험 사용자 비율**은 이탈 위험 사용자 수 ÷ 분석 사용자 수입니다.\n"
            "- 검색은 위험 사용자 목록에만 적용됩니다. 상단 지표는 해당 날짜 전체 기준을 유지합니다."
        )
        thresholds = " · ".join(f"{value:.2%}" for value in sorted(data["threshold"].unique()))
        st.write(f"현재 데이터에 포함된 판정 임계값: {thresholds}")
        st.caption(
            "화면은 CSV의 위험군 판정 결과를 사용합니다. 확률이 반올림되어 저장됐을 수 있어 "
            "표시 확률이 임계값과 같아도 판정은 다를 수 있습니다."
        )

    with st.container(border=True):
        st.subheader("개인화 정보 확인 방법")
        st.markdown(
            "- 목록에는 **선호 기능·주요 요일·주요 시간**을 요약해 표시합니다.\n"
            "- **정보 보기**에서는 이용 패턴과 개인화 파일·프로필 기준일을 확인합니다.\n"
            "- 날짜별 앱 연동용 CSV를 ZIP에서 읽어 **사용자 ID와 파일 기준일이 모두 일치할 때만** 연결합니다.\n"
            "- 다른 날짜의 개인화 결과는 자동으로 대신 사용하지 않습니다.\n"
            "- **개인화 없음**은 해당 날짜·사용자의 결과가 연결되어 있지 않다는 뜻입니다.\n"
            "- **확인 불가**는 결과 행은 있지만 해당 선호 값이 없거나 기능이 Unknown으로 제공된 경우입니다.\n"
            "- 시각은 KST 시간 단위로 표시합니다. 알림 발송 시각을 정한 값은 아닙니다."
        )
        if profiles is None:
            st.info("개인화 ZIP 연결 전입니다. 데이터 연결 설정에서 파일 경로를 지정해 주세요.")
        else:
            start, end = profiles["reference_date"].agg(["min", "max"])
            st.write(
                f"연결된 개인화 파일: {profiles['reference_date'].nunique():,}개 날짜, "
                f"{len(profiles):,}행 ({start:%Y-%m-%d} ~ {end:%Y-%m-%d})"
            )
            risk = data.loc[data["send_flag"].eq(1), ["user_id", "reference_date"]]
            coverage = risk.merge(
                profiles[["user_id", "reference_date"]], on=["user_id", "reference_date"],
                how="left", validate="one_to_one", indicator=True,
            )
            missing = coverage.loc[coverage["_merge"].eq("left_only")]
            st.write(f"위험 사용자 관측 행 중 개인화 연결 {len(coverage) - len(missing):,}건 · 미연결 {len(missing):,}건")
            if not missing.empty:
                dates = sorted(missing["reference_date"].dt.strftime("%Y-%m-%d").unique())
                st.caption("개인화 미연결 사용자가 있는 기준일: " + ", ".join(dates))
            st.caption(
                "앱 연동용 데이터에는 활동 비중·기록 수가 없습니다. "
                "추가 분석에는 분석용 CSV가 필요합니다. "
                "실제 프로필 기준일은 제공 검증표에서 당일 프로필 사용이 확인된 경우만 표시합니다."
            )

    with st.expander("화면 이용 순서와 데이터 갱신"):
        st.markdown(
            "1. 기준일을 선택합니다.\n"
            "2. 사용자 ID를 검색하고 예측 확률이 높은 순 또는 낮은 순으로 목록을 정렬합니다.\n"
            "3. 정보 보기를 눌러 해당 사용자 행 아래의 상세정보를 확인합니다.\n"
            "4. 다른 사용자를 열면 기존 상세정보가 접힙니다.\n\n"
            "새 CSV를 받으면 왼쪽 데이터 연결 설정에서 경로를 지정합니다. "
            "같은 경로의 파일을 교체한 경우에는 페이지를 새로고침하면 수정 시각과 용량을 확인해 다시 읽습니다."
        )


def main() -> None:
    st.set_page_config(page_title="Hilingual · 이탈 위험 사용자", page_icon=logo_svg(), layout="wide")
    st.html(f"<style>{STYLE_PATH.read_text(encoding='utf-8')}{SCREEN_STYLE}</style>")
    with st.sidebar:
        st.html(brand_markup())
        menu = st.radio("관리 메뉴", ["이탈 위험 사용자", "데이터 안내"], label_visibility="collapsed")
        with st.expander("데이터 연결 설정"):
            csv_input = st.text_input("발송 대상 CSV 경로", value=default_csv(), key="csv_path")
            local_profiles = PROJECT_ROOT / "processed_kst" / "results_batch.zip"
            profiles_input = st.text_input(
                "개인화 ZIP 경로 (선택)",
                value=os.environ.get(
                    "HILINGUAL_PROFILES_ZIP",
                    str(local_profiles if local_profiles.is_file() else Path.home() / "Downloads" / "results_batch.zip"),
                ),
                key="profiles_path",
            )
            st.caption("상대 경로는 프로젝트 루트 기준입니다. 파일 교체 시 수정 시각과 용량으로 갱신합니다.")
        st.caption("Hilingual 운영자")

    if not csv_input.strip():
        st.info("왼쪽 데이터 연결 설정에서 발송 대상 CSV 경로를 입력해 주세요.")
        return
    path = Path(csv_input.strip().strip('"')).expanduser()
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    try:
        path = path.resolve()
        stat = path.stat()
        with st.spinner("발송 대상 데이터를 확인하고 있습니다…"):
            data = cached_decisions(str(path), stat.st_mtime_ns, stat.st_size)
    except (OSError, UnicodeError, ValueError, pd.errors.ParserError) as exc:
        st.error(f"데이터를 불러올 수 없습니다. {exc}")
        st.info("왼쪽 데이터 연결 설정에서 전체일자 발송 대상 판정 CSV를 지정해 주세요.")
        return
    profiles = None
    profile_key = (None,)
    if profiles_input.strip():
        profiles_path = Path(profiles_input.strip().strip('"')).expanduser()
        if not profiles_path.is_absolute():
            profiles_path = PROJECT_ROOT / profiles_path
        try:
            profiles_path = profiles_path.resolve()
            profile_stat = profiles_path.stat()
            with st.spinner("날짜별 개인화 정보를 확인하고 있습니다…"):
                profiles = cached_profiles(str(profiles_path), profile_stat.st_mtime_ns, profile_stat.st_size)
            profile_key = (str(profiles_path), profile_stat.st_mtime_ns, profile_stat.st_size)
        except (OSError, UnicodeError, ValueError, pd.errors.ParserError, zipfile.BadZipFile, RuntimeError) as exc:
            st.warning(f"개인화 정보를 연결할 수 없습니다. 위험 사용자 목록만 표시합니다. {exc}")

    if menu == "데이터 안내":
        render_data_guide(data, profiles)
    else:
        render_targets(data, (str(path), stat.st_mtime_ns, stat.st_size, *profile_key), profiles)


if __name__ == "__main__":
    main()
