from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

ROOT = Path(__file__).resolve().parent
# The CSV transitions to codes 2, 3, 4, and 1 at the March, June, September, and December boundaries.
SEASONS = {2: "Spring", 3: "Summer", 4: "Fall", 1: "Winter"}
WEATHER = {1: "Clear or partly cloudy", 2: "Mist or cloud", 3: "Light rain or snow", 4: "Severe weather"}
DAY_TYPES = {1: "Working day", 0: "Weekend or holiday"}
BLUE = "#174bd1"
OCHRE = "#a65b12"
INK = "#1b293c"
MUTED = "#4e5f75"
GRID = "#e6edf6"


@st.cache_data
def load_data():
    daily = pd.read_csv(ROOT / "Dataset/day.csv", parse_dates=["dteday"])
    hourly = pd.read_csv(ROOT / "Dataset/hour.csv", parse_dates=["dteday"])

    for data in (daily, hourly):
        data["year"] = data["dteday"].dt.year
        data["season_name"] = data["season"].map(SEASONS)

    daily["weather"] = daily["weathersit"].map(WEATHER)
    daily["temperature_c"] = daily["temp"] * 41
    hourly["day_type"] = hourly["workingday"].map(DAY_TYPES)
    return daily, hourly


def render_chart(fig, key, height=340):
    fig.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=8, r=12, t=12, b=12),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font=dict(family="system-ui, sans-serif", size=12, color=MUTED),
        legend=dict(orientation="h", x=0, y=-0.22, title_text=""),
        hoverlabel=dict(bgcolor="#ffffff", font_color=INK),
    )
    fig.update_xaxes(automargin=True, gridcolor=GRID, zeroline=False)
    fig.update_yaxes(automargin=True, gridcolor=GRID, zeroline=False, tickformat=",")
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False}, key=key)


def render_hourly(hourly):
    with st.container(key="bike_panel_hourly", border=True):
        st.subheader("Rentals by hour")
        st.caption("Average rentals per recorded hour, grouped by working days and weekends or holidays.")
        hours = st.slider("Hours of day", 0, 23, (0, 23), format="%02d:00")
        by_hour = (
            hourly.loc[hourly["hr"].between(*hours)]
            .groupby(["hr", "day_type"], as_index=False)["cnt"].mean()
        )

        if by_hour.empty:
            st.info("No hourly records match this range. Try a wider range.")
            return

        fig = px.line(
            by_hour,
            x="hr",
            y="cnt",
            color="day_type",
            line_dash="day_type",
            markers=True,
            labels={"hr": "Hour of day", "cnt": "Average rentals", "day_type": "Day type"},
            color_discrete_map={"Working day": BLUE, "Weekend or holiday": OCHRE},
            category_orders={"day_type": list(DAY_TYPES.values())},
        )
        fig.update_traces(line_width=3, marker_size=5)
        ticks = sorted({*hours, *range(hours[0], hours[1] + 1, 3)})
        fig.update_xaxes(tickmode="array", tickvals=ticks, ticktext=[f"{hour:02d}:00" for hour in ticks])
        fig.update_layout(hovermode="x unified")
        render_chart(fig, "hourly", height=370)

        peaks = by_hour.loc[by_hour.groupby("day_type")["cnt"].idxmax()].set_index("day_type")
        peak_text = [
            f"{day_type} {peaks.loc[day_type, 'hr']:02d}:00 ({peaks.loc[day_type, 'cnt']:,.0f} rentals)"
            for day_type in DAY_TYPES.values() if day_type in peaks.index
        ]
        st.caption("Busiest hours in this selection · " + " · ".join(peak_text))


def render_seasonal(daily):
    season = daily.groupby("season_name", as_index=False)["cnt"].agg(mean="mean", std="std")
    season["std"] = season["std"].fillna(0)
    timeline = daily.set_index("dteday")["cnt"].resample("MS").mean().rename("average").reset_index()

    left, right = st.columns(2, gap="medium")
    with left:
        with st.container(key="bike_panel_seasons", border=True):
            st.subheader("Seasonal averages")
            st.caption("Whiskers show one standard deviation across observed days.")
            fig = px.bar(
                season, x="season_name", y="mean", error_y="std",
                category_orders={"season_name": list(SEASONS.values())},
                labels={"season_name": "Season", "mean": "Average daily rentals"},
                color_discrete_sequence=[BLUE],
            )
            fig.update_layout(bargap=0.37)
            render_chart(fig, "seasons")

    with right:
        with st.container(key="bike_panel_months", border=True):
            st.subheader("Month by month")
            st.caption("Average daily rentals for each month with matching records.")
            fig = px.line(
                timeline, x="dteday", y="average", markers=True,
                labels={"dteday": "Month", "average": "Average daily rentals"},
                color_discrete_sequence=[BLUE],
            )
            fig.update_traces(connectgaps=False, line_width=3, marker_size=6)
            fig.update_xaxes(tickformat="%b %y")
            render_chart(fig, "months")


def temperature_chart(daily):
    fig = px.scatter(
        daily, x="temperature_c", y="cnt", hover_data={"dteday": "|%d %b %Y"},
        labels={"temperature_c": "Temperature (°C)", "cnt": "Daily rentals", "dteday": "Date"},
        color_discrete_sequence=[BLUE], opacity=0.55,
    )
    temperatures = daily["temperature_c"].to_numpy()
    if np.unique(temperatures).size >= 2:
        limits = np.array([temperatures.min(), temperatures.max()])
        slope, intercept = np.polyfit(temperatures, daily["cnt"].to_numpy(), 1)
        fig.add_trace(go.Scatter(
            x=limits, y=slope * limits + intercept, mode="lines", name="Linear fit",
            line=dict(color=OCHRE, width=3),
            hovertemplate="Linear fit: %{y:,.0f} rentals<extra></extra>",
        ))
    return fig


def render_weather(daily):
    weather = daily.groupby("weather", as_index=False)["cnt"].agg(average="mean", days="size")
    left, right = st.columns(2, gap="medium")

    with left:
        with st.container(key="bike_panel_weather", border=True):
            st.subheader("Rentals by weather")
            st.caption("Average daily rentals in each observed weather category.")
            fig = px.bar(
                weather, x="average", y="weather", orientation="h", hover_data=["days"],
                category_orders={"weather": list(reversed(WEATHER.values()))},
                labels={"weather": "Weather", "average": "Average daily rentals", "days": "Days observed"},
                color_discrete_sequence=[BLUE],
            )
            fig.update_layout(bargap=0.37)
            render_chart(fig, "weather")

    with right:
        with st.container(key="bike_panel_temperature", border=True):
            st.subheader("Temperature and rentals")
            st.caption("One point per day. The linear fit describes the selected records.")
            render_chart(temperature_chart(daily), "temperature")


st.set_page_config(page_title="Capital Bikeshare | Rental Explorer", layout="wide")
st.html(ROOT / "dashboard.css")

all_days, all_hours = load_data()
st.html("""
<header class="bike-hero">
  <div class="bike-hero-copy">
    <p class="bike-kicker">WASHINGTON, DC</p>
    <h1>Capital Bikeshare</h1>
    <p class="bike-description">Explore how rentals varied by hour, season, and weather.</p>
  </div>
  <div class="bike-period">
    <span>HISTORICAL RECORDS</span>
    <strong>2011–2012</strong>
  </div>
</header>
""")

with st.container(key="bike_filters"):
    year_col, season_col = st.columns([1, 3], gap="medium")
    with year_col:
        years = sorted(all_days["year"].unique().tolist())
        year = st.selectbox("Year", years, format_func=str)
    with season_col:
        seasons = st.multiselect("Seasons", list(SEASONS.values()), default=list(SEASONS.values()))

daily = all_days.loc[all_days["year"].eq(year) & all_days["season_name"].isin(seasons)]
hourly = all_hours.loc[all_hours["year"].eq(year) & all_hours["season_name"].isin(seasons)]

if daily.empty:
    st.info("No days match the filters. Select at least one season to see rentals.")
else:
    with st.container(key="bike_metrics"):
        metrics = st.columns(4, gap="small")
        metrics[0].metric("Total rentals", f"{daily['cnt'].sum():,}", border=True)
        metrics[1].metric("Average per day", f"{daily['cnt'].mean():,.0f}", border=True)
        metrics[2].metric("Highest daily total", f"{daily['cnt'].max():,}", border=True)
        metrics[3].metric("Average temperature", f"{daily['temperature_c'].mean():.1f} °C", border=True)

    hourly_tab, seasons_tab, weather_tab = st.tabs(["Hourly patterns", "Season & month", "Weather"])
    with hourly_tab:
        render_hourly(hourly)
    with seasons_tab:
        render_seasonal(daily)
    with weather_tab:
        render_weather(daily)

st.caption(
    "Source: [UCI Bike Sharing Dataset](https://archive.ics.uci.edu/dataset/275/bike+sharing+dataset) "
    "· [Analysis notebook and code](https://github.com/AutoReXz/Analisis-data-dengan-python)"
)
