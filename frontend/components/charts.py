import pandas as pd
import plotly.express as px


def ranking_chart(rankings: list[dict]):
    if not rankings:
        return None
    rows = []
    for item in rankings:
        components = item.get("component_scores") or {}
        rows.append({
            "Locality": item.get("locality_name", "Unknown"),
            "Overall score": item.get("score"),
            "Budget": components.get("budget_compatibility"),
            "Infrastructure": components.get("infrastructure"),
            "Connectivity": components.get("connectivity"),
            "Evidence quality": components.get("evidence_quality"),
        })
    df = pd.DataFrame(rows)
    fig = px.bar(
        df,
        x="Overall score",
        y="Locality",
        orientation="h",
        color="Overall score",
        color_continuous_scale=["#dce8df", "#1f7a4d"],
        text="Overall score",
    )
    fig.update_layout(
        height=max(280, len(rows) * 58),
        coloraxis_showscale=False,
        margin=dict(l=20, r=20, t=20, b=20),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    fig.update_traces(textposition="outside")
    return fig


def component_chart(rankings: list[dict]):
    if not rankings:
        return None
    rows = []
    for item in rankings:
        components = item.get("component_scores") or {}
        for name in ("budget_compatibility", "infrastructure", "connectivity", "evidence_quality"):
            value = components.get(name)
            if value is not None:
                rows.append({
                    "Locality": item.get("locality_name", "Unknown"),
                    "Component": name.replace("_", " ").title(),
                    "Score": value,
                })
    if not rows:
        return None
    fig = px.bar(
        pd.DataFrame(rows),
        x="Component",
        y="Score",
        color="Locality",
        barmode="group",
    )
    fig.update_layout(
        height=360,
        margin=dict(l=20, r=20, t=20, b=20),
        plot_bgcolor="white",
        paper_bgcolor="white",
    )
    return fig
