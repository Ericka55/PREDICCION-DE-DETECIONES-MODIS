"""Historical overview for the MODIS atlas."""
import altair as alt
import pandas as pd
import streamlit as st

from atlas import NATIONAL, cell_map


def format_count(value):
    return f"{int(value):,}".replace(",", ".")


def render_interpretation(root, panel, region, weekly):
    path = root / "reports/department_detection_summary.csv"
    st.subheader("Qué muestran los registros")
    if path.exists():
        departments = pd.read_csv(path).sort_values("presumed_vegetation_records_type0", ascending=False)
        total = departments.presumed_vegetation_records_type0.sum()
        if total > 0:
            if region == NATIONAL:
                first, second = list(departments.head(2).itertuples(index=False))
                share = (first.presumed_vegetation_records_type0 + second.presumed_vegetation_records_type0) / total
                st.markdown(
                    f"**{first.department} y {second.department}** concentraron el "
                    f"**{share:.1%}** de los registros históricos asignados a departamentos. "
                    f"Se registraron {format_count(first.presumed_vegetation_records_type0)} en {first.department} "
                    f"y {format_count(second.presumed_vegetation_records_type0)} en {second.department}."
                )
            else:
                match = departments.loc[departments.department.eq(region)]
                if not match.empty:
                    records = int(match.presumed_vegetation_records_type0.iloc[0])
                    st.markdown(f"**{region}** reunió **{format_count(records)} registros históricos** dentro de su límite "
                                f"administrativo, el **{records / total:.1%}** del total asignado en Bolivia.")
            st.caption("Referencia departamental del archivo histórico completo, independientemente del año elegido en el mapa.")
    peak = weekly.loc[weekly.detection_count.idxmax()]
    if peak.detection_count > 0:
        st.markdown(f"En el periodo elegido, la semana con más registros en las celdas visibles "
                    f"comenzó el **{peak.week:%d/%m/%Y}** y acumuló **{format_count(peak.detection_count)} detecciones**.")
    else:
        st.markdown("En el periodo elegido, el archivo no contiene detecciones en las celdas visibles.")
    complete = panel.loc[panel.year.between(panel.year.min() + 1, panel.year.max() - 1)]
    monthly = complete.groupby(complete.week.dt.month).detection_count.sum()
    if len(monthly) == 12 and monthly.sum() > 0:
        months = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                  "septiembre", "octubre", "noviembre", "diciembre")
        peak_month = months[monthly.idxmax() - 1]
        st.markdown(f"En el conjunto nacional, **{peak_month}** fue el mes con más registros acumulados "
                    f"entre {complete.year.min()} y {complete.year.max()}, agrupando las semanas por su fecha de inicio.")
    st.caption("Los conteos describen actividad térmica registrada. Cuantificar superficie quemada, daños o exposición de comunidades requiere datos adicionales.")


def render_presentation(root, panel, region, geometry):
    st.title("Fuego observado en Bolivia")
    st.markdown("Un atlas de las detecciones satelitales MODIS. Explora dónde y cuándo quedaron registradas.")
    years = sorted(panel.year.unique(), reverse=True)
    period = st.selectbox("Periodo del mapa histórico", ["Todo el histórico", *years])
    history = panel.loc[panel.cell_id.isin(geometry[0])]
    if period != "Todo el histórico":
        history = history.loc[history.year.eq(period)]
    counts = history.groupby("cell_id", as_index=False).detection_count.sum()
    weekly = history.groupby("week", as_index=False).detection_count.sum()

    with st.container(key="atlas-overview"):
        map_column, detail = st.columns([1.7, 1], gap="large")
        with map_column:
            st.subheader(region)
            st.altair_chart(cell_map(counts, geometry, "detection_count", "Detecciones por celda"),
                            width="stretch")
        with detail:
            st.subheader("Registros por semana")
            st.metric("Detecciones en las celdas visibles",
                      format_count(counts.detection_count.sum()))
            history_chart = alt.Chart(weekly).mark_area(
                color="#b8563a", opacity=.58, line={"color": "#bd5d43"},
            ).encode(
                x=alt.X("week:T", title=None, axis=alt.Axis(format="%m/%y")),
                y=alt.Y("detection_count:Q", title="Registros"),
                tooltip=[alt.Tooltip("week:T", title="Semana", format="%d/%m/%Y"),
                         alt.Tooltip("detection_count:Q", title="Detecciones", format=",.0f")],
            ).properties(height=195)
            st.altair_chart(history_chart, width="stretch")
            st.caption(f"Cobertura seleccionada: {weekly.week.min():%d/%m/%Y} al {weekly.week.max():%d/%m/%Y}, semanas de inicio.")
    st.caption("Las celdas de frontera se recortan en el mapa. Cada conteo corresponde a la celda completa. Una detección es un registro satelital de actividad térmica.")
    render_interpretation(root, panel, region, weekly)
    with st.expander("Fuentes y evaluación"):
        st.markdown(
            "El estudio combina detecciones MODIS de NASA FIRMS, meteorología de NASA POWER "
            "y cobertura terrestre ESA WorldCover 2021. El modelo semanal estima si se registrará "
            "al menos una detección en cada celda durante los siguientes siete días."
        )
        article = root / "reports/articulo_investigacion.pdf"
        if article.exists():
            st.download_button("Descargar informe del estudio", article.read_bytes(),
                               file_name=article.name, mime="application/pdf")
