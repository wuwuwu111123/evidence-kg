#!/usr/bin/env python3
"""Deterministic, evidence-preserving scientific plotting helpers."""

from __future__ import annotations

import hashlib
import json
import math
import platform
import re
import sqlite3
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
from PIL import Image

PALETTE = ["#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#F0E442", "#000000"]
MARKERS = ["o", "s", "^", "D", "v", "P", "X", "*"]
VERSION = "1.0.0"


class WorkflowError(Exception):
    """An input or analysis error that must be reported, not hidden."""


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def clean_value(value):
    if value is None or value is pd.NA:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        value = float(value)
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, np.ndarray):
        return [clean_value(item) for item in value.tolist()]
    if isinstance(value, dict):
        return {str(key): clean_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean_value(item) for item in value]
    return value


def json_value(value):
    return clean_value(value)


def is_sqlite(path):
    return Path(path).suffix.lower() in {".sqlite", ".sqlite3", ".db"}


def sqlite_schema(path):
    uri = f"file:{Path(path).resolve().as_posix()}?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    try:
        tables = [row[0] for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
        )]
        result = []
        for table in tables:
            safe_name = table.replace('"', '""')
            columns = [dict(zip(["cid", "name", "type", "notnull", "default", "primary_key"], row))
                       for row in connection.execute(f'PRAGMA table_info("{safe_name}")')]
            count = connection.execute(f'SELECT COUNT(*) FROM "{safe_name}"').fetchone()[0]
            result.append({"table": table, "row_count": count, "columns": columns})
        return result
    finally:
        connection.close()


def load_source(source):
    if not isinstance(source, dict) or not source.get("path"):
        raise WorkflowError("source.path is required")
    path = Path(source["path"])
    if not path.is_file():
        raise WorkflowError(f"Input not found: {path}")
    if is_sqlite(path):
        query = source.get("query")
        table = source.get("table")
        if not query and not table:
            raise WorkflowError("SQLite input requires source.table or source.query; inspect schema first")
        if not query:
            if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_ ]*", table):
                raise WorkflowError("Unsafe SQLite table name; use an explicit SELECT query instead")
            query = f'SELECT * FROM "{table}"'
        uri = f"file:{path.resolve().as_posix()}?mode=ro"
        connection = sqlite3.connect(uri, uri=True)
        try:
            frame = pd.read_sql_query(query, connection)
        except Exception as exc:
            raise WorkflowError(f"SQLite query failed: {exc}") from exc
        finally:
            connection.close()
        locator = {"query": query, "table": table}
    else:
        suffix = path.suffix.lower()
        try:
            if suffix in {".csv", ".txt", ".tsv"}:
                separator = "\t" if suffix == ".tsv" else source.get("separator", ",")
                encoding = source.get("encoding")
                if encoding:
                    frame = pd.read_csv(path, sep=separator, encoding=encoding, na_values=source.get("na_values"))
                else:
                    last_error = None
                    for candidate in ("utf-8-sig", "utf-8", "gb18030"):
                        try:
                            frame = pd.read_csv(path, sep=separator, encoding=candidate, na_values=source.get("na_values"))
                            encoding = candidate
                            break
                        except UnicodeDecodeError as exc:
                            last_error = exc
                    else:
                        raise WorkflowError(f"Text decoding failed: {last_error}")
                locator = {"encoding": encoding, "separator": separator}
            elif suffix == ".json":
                frame = pd.read_json(path)
                locator = {}
            elif suffix in {".xlsx", ".xls"}:
                frame = pd.read_excel(path, sheet_name=source.get("sheet", 0))
                locator = {"sheet": source.get("sheet", 0)}
            else:
                raise WorkflowError(f"Unsupported input type: {suffix}; use CSV, TSV, JSON, Excel or SQLite")
        except WorkflowError:
            raise
        except Exception as exc:
            raise WorkflowError(f"Table loading failed: {exc}") from exc
    if frame.columns.duplicated().any():
        duplicated = frame.columns[frame.columns.duplicated()].tolist()
        raise WorkflowError(f"Duplicate column names require manual resolution: {duplicated}")
    frame = frame.copy()
    frame.insert(0, "_source_row", np.arange(1, len(frame) + 1))
    return frame, {
        "path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size,
        "format": path.suffix.lower(), **locator,
        "source_row_definition": "1-based data row after loading; CSV header is not counted",
    }


def semantic_type(series):
    if pd.api.types.is_numeric_dtype(series):
        return "continuous_numeric"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    non_null = series.dropna()
    if not non_null.empty:
        sample = non_null.astype(str).head(20)
        if sample.str.contains(r"\d", regex=True).mean() >= 0.8 and sample.str.contains(r"[-/:TZ]", regex=True).mean() >= 0.8:
            parsed = pd.to_datetime(sample, errors="coerce", utc=True)
            if parsed.notna().mean() >= 0.9:
                return "datetime_like_string"
    return "categorical_or_text"


def profile_frame(frame, source):
    data = frame.drop(columns=["_source_row"], errors="ignore")
    fields = []
    for column in data.columns:
        series = data[column]
        non_null = series.dropna()
        field = {
            "name": str(column), "pandas_dtype": str(series.dtype),
            "semantic_type": semantic_type(series), "rows": int(len(series)),
            "non_null": int(series.notna().sum()), "missing": int(series.isna().sum()),
            "unique_non_null": int(series.nunique(dropna=True)),
            "sample_values": [str(value) for value in non_null.head(5).tolist()],
        }
        if pd.api.types.is_numeric_dtype(series) and not non_null.empty:
            field["numeric_summary"] = json_value({
                "mean": series.mean(), "sd_sample": series.std(), "min": series.min(),
                "q1": series.quantile(0.25), "median": series.median(),
                "q3": series.quantile(0.75), "max": series.max(),
                "zeros": int((series == 0).sum()), "negative": int((series < 0).sum()),
            })
        fields.append(field)
    return {
        "profile_schema_version": VERSION, "source": source,
        "rows": int(len(data)), "columns": int(len(data.columns)),
        "duplicate_rows_excluding_source_row": int(data.duplicated().sum()),
        "missing_cells": int(data.isna().sum().sum()), "fields": fields,
        "warnings": profile_warnings(data),
    }


def profile_warnings(data):
    warnings = []
    if data.empty:
        warnings.append("Input contains no data rows")
    duplicated = int(data.duplicated().sum())
    if duplicated:
        warnings.append(f"{duplicated} duplicate rows detected; do not remove without a stated rule")
    for column in data.columns:
        missing = int(data[column].isna().sum())
        if missing:
            warnings.append(f"Column {column} has {missing} missing values")
        if data[column].nunique(dropna=True) == 1 and data[column].notna().any():
            warnings.append(f"Column {column} is constant and cannot explain variation")
    return warnings


def apply_cleaning(frame, rules):
    rules = rules or {}
    data = frame.copy()
    report = {"input_rows": int(len(data)), "operations": [], "warnings": []}
    if rules.get("drop_duplicates"):
        subset = rules.get("duplicate_subset")
        before = len(data)
        data = data.drop_duplicates(subset=subset, keep="first")
        removed = before - len(data)
        report["operations"].append({"operation": "drop_duplicates", "subset": subset, "keep": "first", "rows_removed": int(removed)})
        report["warnings"].append("Duplicate removal is a case-specific assumption; retain this rule in the caption and result")
    for item in rules.get("filters", []):
        column = item["column"]
        require_columns(data, [column])
        operator = item["operator"]
        value = item.get("value")
        before = len(data)
        operations = {
            "==": lambda: data[column] == value, "!=": lambda: data[column] != value,
            ">": lambda: data[column] > value, ">=": lambda: data[column] >= value,
            "<": lambda: data[column] < value, "<=": lambda: data[column] <= value,
            "in": lambda: data[column].isin(value), "not_in": lambda: ~data[column].isin(value),
            "contains": lambda: data[column].astype(str).str.contains(str(value), na=False),
        }
        if operator not in operations:
            raise WorkflowError(f"Unsupported filter operator: {operator}")
        data = data[operations[operator]()]
        report["operations"].append({"operation": "filter", **item, "rows_removed": int(before - len(data))})
    dropna = rules.get("dropna", [])
    if dropna:
        require_columns(data, dropna)
        before = len(data)
        data = data.dropna(subset=dropna)
        report["operations"].append({"operation": "dropna", "columns": dropna, "rows_removed": int(before - len(data))})
    report["output_rows"] = int(len(data))
    report["rows_removed_total"] = int(report["input_rows"] - report["output_rows"])
    if data.empty:
        raise WorkflowError("No rows remain after cleaning; revise rules or report unresolved")
    return data, report


def require_columns(frame, columns):
    missing = [column for column in columns if column and column not in frame.columns]
    if missing:
        raise WorkflowError(f"Required columns absent: {missing}; available columns: {frame.columns.tolist()}")


def numeric_view(frame, columns):
    data = frame.copy()
    report = {}
    for column in columns:
        if not column:
            continue
        require_columns(data, [column])
        if not pd.api.types.is_numeric_dtype(data[column]):
            converted = pd.to_numeric(data[column], errors="coerce")
            invalid = int((data[column].notna() & converted.isna()).sum())
            if invalid:
                raise WorkflowError(f"Column {column} contains {invalid} non-numeric values; clean explicitly before plotting")
            data[column] = converted
        report[column] = "numeric"
    return data, report


def configure_style(spec):
    plt.rcParams.update({
        "font.family": "sans-serif", "font.sans-serif": ["DejaVu Sans", "Arial", "Liberation Sans"],
        "font.size": spec.get("font_size", 8), "axes.labelsize": spec.get("font_size", 8),
        "axes.titlesize": spec.get("font_size", 8) + 1, "xtick.labelsize": spec.get("font_size", 8) - 0.5,
        "ytick.labelsize": spec.get("font_size", 8) - 0.5, "legend.fontsize": spec.get("font_size", 8) - 0.5,
        "axes.linewidth": 0.8, "lines.linewidth": 1.4, "pdf.fonttype": 42, "ps.fonttype": 42,
        "svg.fonttype": "path", "axes.unicode_minus": False, "figure.constrained_layout.use": True,
    })
    text = json.dumps({key: spec.get(key) for key in ("title", "x_label", "y_label", "caption")}, ensure_ascii=False)
    if re.search(r"[\u3400-\u9fff]", text):
        candidates = ["Noto Sans CJK SC", "Source Han Sans SC", "Microsoft YaHei", "SimHei", "WenQuanYi Zen Hei"]
        installed = {item.name for item in font_manager.fontManager.ttflist}
        selected = next((name for name in candidates if name in installed), None)
        if not selected:
            raise WorkflowError("Chinese labels detected but no supported CJK font is installed; install one or use English labels")
        plt.rcParams["font.sans-serif"] = [selected, "DejaVu Sans"]


def axis_label(spec, axis, column):
    explicit = spec.get(f"{axis}_label")
    if explicit:
        return explicit
    units = spec.get("units", {}).get(column)
    return f"{column} ({units})" if units else str(column)


def hue_groups(frame, hue):
    if not hue:
        return [(None, frame)]
    values = [value for value in pd.unique(frame[hue].dropna())]
    if len(values) > 8:
        raise WorkflowError(f"Hue has {len(values)} categories; use faceting, filtering or aggregation instead of >8 overlaid series")
    return [(value, frame[frame[hue] == value]) for value in values]


def check_category_count(frame, column, limit=20):
    if not column:
        return []
    count = int(frame[column].nunique(dropna=True))
    if count > limit:
        raise WorkflowError(f"Column {column} has {count} categories; aggregate, filter or facet before a readable plot")
    if count > 12:
        return [f"Column {column} has {count} categories; inspect readability at final physical size"]
    return []


def grouped_stats(frame, x, y, hue, agg, error):
    groups = [column for column in (x, hue) if column]
    if not groups:
        raise WorkflowError("Aggregated bar/box plots require a categorical x column")
    grouped = frame.groupby(groups, dropna=False, sort=False)[y]
    summary = grouped.agg(n="count", mean="mean", sd="std", median="median", min="min", max="max").reset_index()
    source_rows = frame.groupby(groups, dropna=False, sort=False)["_source_row"].apply(
        lambda values: [int(value) for value in values]
    ).rename("source_rows").reset_index()
    summary = summary.merge(source_rows, on=groups, how="left")
    if agg == "count":
        values = grouped.size().rename("value").reset_index()
    elif agg in {"mean", "median", "min", "max", "sum"}:
        values = grouped.agg(value=agg).reset_index()
    else:
        raise WorkflowError(f"Unsupported aggregation: {agg}")
    summary = summary.merge(values, on=groups, how="left")
    summary["se"] = summary["sd"] / np.sqrt(summary["n"])
    summary["ci95_half_width"] = 1.96 * summary["se"]
    error_column = {"sd": "sd", "se": "se", "ci95": "ci95_half_width"}.get(error)
    summary["error_value"] = summary[error_column] if error_column else np.nan
    summary.loc[summary["n"] < 2, ["sd", "se", "ci95_half_width", "error_value"]] = np.nan
    return summary


def plot_bar(ax, frame, spec, warnings):
    x, y, hue = spec.get("x"), spec.get("y"), spec.get("hue")
    require_columns(frame, [x] + ([hue] if hue else []))
    warnings.extend(check_category_count(frame, x))
    agg = spec.get("agg") or ("count" if not y else None)
    if y:
        require_columns(frame, [y])
        frame, _ = numeric_view(frame, [y])
    if not agg:
        keys = [column for column in (x, hue) if column]
        if frame.duplicated(keys).any():
            raise WorkflowError("Bar x/hue groups contain repeated measurements; set agg explicitly (mean/median/sum/count)")
        stats = frame.copy()
        stats["value"] = stats[y]
        stats["error_value"] = np.nan
        stats["n"] = 1
    else:
        if agg == "count":
            stats = grouped_stats(frame.assign(_count_value=1.0), x, "_count_value", hue, "count", None)
        else:
            if not y:
                raise WorkflowError(f"agg={agg} requires y")
            stats = grouped_stats(frame, x, y, hue, agg, spec.get("error"))
    x_values = list(pd.unique(stats[x].dropna()))
    hue_values = list(pd.unique(stats[hue].dropna())) if hue else [None]
    positions = np.arange(len(x_values), dtype=float)
    width = 0.8 / max(1, len(hue_values))
    for hue_index, hue_value in enumerate(hue_values):
        subset = stats if hue is None else stats[stats[hue] == hue_value]
        mapping = {row[x]: row for _, row in subset.iterrows()}
        heights = [mapping[value]["value"] if value in mapping else np.nan for value in x_values]
        errors = [mapping[value]["error_value"] if value in mapping else np.nan for value in x_values]
        offset = (hue_index - (len(hue_values) - 1) / 2) * width
        ax.bar(positions + offset, heights, width=width * 0.92, yerr=errors, capsize=3,
               color=PALETTE[hue_index], edgecolor="black", linewidth=0.4,
               label=str(hue_value) if hue is not None else None)
    ax.set_xticks(positions, [str(value) for value in x_values])
    ax.set_ylabel("Count" if agg == "count" else axis_label(spec, "y", y or "value"))
    if spec.get("zero_baseline", True):
        ax.set_ylim(bottom=0)
    else:
        warnings.append("Non-zero bar baseline can exaggerate differences; justify it in the caption")
    if spec.get("error") and not spec.get("error_definition"):
        raise WorkflowError("Error bars require error_definition (SD, sample SE, or normal-approximation 95% CI)")
    return stats, {"aggregation": agg, "error": spec.get("error"), "zero_baseline": spec.get("zero_baseline", True)}


def plot_scatter(ax, frame, spec, warnings):
    x, y, hue = spec.get("x"), spec.get("y"), spec.get("hue")
    require_columns(frame, [x, y] + ([hue] if hue else []))
    frame, _ = numeric_view(frame, [x, y])
    frame = frame.dropna(subset=[x, y])
    if frame.empty:
        raise WorkflowError("No complete numeric x/y rows remain")
    for index, (value, subset) in enumerate(hue_groups(frame, hue)):
        ax.scatter(subset[x], subset[y], s=spec.get("point_size", 24), alpha=spec.get("alpha", 0.75),
                   color=PALETTE[index], marker=MARKERS[index], edgecolor="white", linewidth=0.35,
                   label=str(value) if hue else None)
    stats = {"n_complete_xy": int(len(frame)), "pearson_r": float(frame[x].corr(frame[y], method="pearson"))}
    if hue:
        stats["pearson_r_by_group"] = {str(value): float(subset[x].corr(subset[y], method="pearson"))
                                       for value, subset in hue_groups(frame, hue)}
    if spec.get("trendline"):
        fit_groups = hue_groups(frame, hue) if hue else [(None, frame)]
        fits = {}
        for index, (value, subset) in enumerate(fit_groups):
            if len(subset) < 2 or subset[x].nunique() < 2:
                warnings.append(f"Linear fit skipped for group {value}: need at least two distinct x values")
                continue
            slope, intercept = np.polyfit(subset[x], subset[y], 1)
            grid = np.linspace(subset[x].min(), subset[x].max(), 100)
            ax.plot(grid, slope * grid + intercept, color=PALETTE[index] if hue else "#333333",
                    linestyle="--", linewidth=1.1, label="_nolegend_" if hue else "Linear fit")
            fits[str(value) if hue else "pooled"] = {"slope": float(slope), "intercept": float(intercept), "n": int(len(subset))}
        stats["linear_fit_by_group" if hue else "linear_fit"] = fits if hue else fits["pooled"]
        stats["linear_fit_scope"] = "separate ordinary least-squares fit per hue group" if hue else "pooled ordinary least-squares fit"
    if spec.get("identity_line"):
        low = min(frame[x].min(), frame[y].min())
        high = max(frame[x].max(), frame[y].max())
        ax.plot([low, high], [low, high], color="#555555", linestyle="--", linewidth=1.0, label="y = x")
        errors = frame[y] - frame[x]
        stats["prediction_metrics_y_minus_x"] = {
            "mae": float(errors.abs().mean()), "rmse": float(np.sqrt((errors ** 2).mean())),
            "r_squared": float(frame[x].corr(frame[y]) ** 2), "bias_mean_error": float(errors.mean()),
        }
    if len(frame) > 2000:
        warnings.append("Overplotting is likely with >2000 points; consider alpha, sampling disclosure, density or faceting")
    ax.set_xlabel(axis_label(spec, "x", x))
    ax.set_ylabel(axis_label(spec, "y", y))
    return frame, stats


def plot_line(ax, frame, spec, warnings):
    x, y, hue = spec.get("x"), spec.get("y"), spec.get("hue")
    require_columns(frame, [x, y] + ([hue] if hue else []))
    frame, _ = numeric_view(frame, [y])
    if spec.get("x_type") == "datetime":
        frame[x] = pd.to_datetime(frame[x], errors="raise")
    stats_records = []
    if spec.get("agg"):
        stats = grouped_stats(frame, x, y, hue, spec["agg"], spec.get("error"))
        frame = stats.rename(columns={"value": y})
        stats_records = stats.to_dict("records")
    for index, (value, subset) in enumerate(hue_groups(frame, hue)):
        subset = subset.sort_values(x)
        ax.plot(subset[x], subset[y], color=PALETTE[index], marker=MARKERS[index], markersize=3.5,
                label=str(value) if hue else None)
    ax.set_xlabel(axis_label(spec, "x", x))
    ax.set_ylabel(axis_label(spec, "y", y))
    if not spec.get("x_type") and not pd.api.types.is_numeric_dtype(frame[x]):
        warnings.append("Line chart x is not declared datetime or numeric; confirm that category order is meaningful")
    return frame, {"n_plotted": int(len(frame)), "groups": json_value(stats_records)}


def plot_hist(ax, frame, spec, warnings):
    x, hue = spec.get("x"), spec.get("hue")
    require_columns(frame, [x] + ([hue] if hue else []))
    frame, _ = numeric_view(frame, [x])
    bins = spec.get("bins", 20)
    for index, (value, subset) in enumerate(hue_groups(frame, hue)):
        ax.hist(subset[x].dropna(), bins=bins, alpha=0.55 if hue else 0.8, color=PALETTE[index],
                edgecolor="black", linewidth=0.4, label=str(value) if hue else None)
    ax.set_xlabel(axis_label(spec, "x", x))
    ax.set_ylabel(spec.get("y_label", "Count"))
    return frame, {"bins": bins, "n_non_missing": int(frame[x].notna().sum())}


def plot_box(ax, frame, spec, warnings):
    x, y = spec.get("x"), spec.get("y")
    require_columns(frame, [y] + ([x] if x else []))
    frame, _ = numeric_view(frame, [y])
    if spec.get("hue"):
        raise WorkflowError("Grouped box with hue is not implemented; create explicit panels or filter groups")
    if x:
        warnings.extend(check_category_count(frame, x))
        levels = list(pd.unique(frame[x].dropna()))
        groups = [frame.loc[frame[x] == level, y].dropna().to_numpy() for level in levels]
        stats = grouped_stats(frame, x, y, None, "mean", None)
    else:
        levels, groups = [y], [frame[y].dropna().to_numpy()]
        stats = frame[y].describe().to_dict()
    ax.boxplot(groups, tick_labels=[str(level) for level in levels], showmeans=spec.get("showmeans", True),
               medianprops={"color": "black"}, meanprops={"marker": "D", "markerfacecolor": "#D55E00", "markersize": 4})
    if spec.get("show_points", True):
        for index, values in enumerate(groups, start=1):
            if len(values) > 2000:
                warnings.append("Raw points disabled for a group >2000 rows to avoid overplotting")
                continue
            jitter = np.linspace(-0.06, 0.06, len(values)) if len(values) > 1 else np.array([0.0])
            ax.scatter(np.full(len(values), index) + jitter, values, s=8, alpha=0.4, color="#0072B2", edgecolor="none")
    ax.set_ylabel(axis_label(spec, "y", y))
    if x:
        ax.set_xlabel(axis_label(spec, "x", x))
    if any(len(values) < 3 for values in groups):
        warnings.append("At least one group has n<3; distribution shape and variance are unstable")
    return frame, {"group_summary": json_value(stats.to_dict("records") if hasattr(stats, "to_dict") else stats), "points_shown": spec.get("show_points", True)}


def plot_correlation(ax, frame, spec, warnings):
    columns = spec.get("columns") or [column for column in frame.columns if column != "_source_row" and pd.api.types.is_numeric_dtype(frame[column])]
    require_columns(frame, columns)
    if len(columns) < 2:
        raise WorkflowError("Correlation plot requires at least two numeric columns")
    frame, _ = numeric_view(frame, columns)
    method = spec.get("method", "pearson")
    matrix = frame[columns].corr(method=method, min_periods=3)
    image = ax.imshow(matrix.to_numpy(), vmin=-1, vmax=1, cmap="coolwarm")
    ax.set_xticks(range(len(columns)), columns, rotation=45, ha="right")
    ax.set_yticks(range(len(columns)), columns)
    if len(columns) <= 12:
        for row in range(len(columns)):
            for column in range(len(columns)):
                value = matrix.iat[row, column]
                if pd.notna(value):
                    ax.text(column, row, f"{value:.2f}", ha="center", va="center", fontsize=6,
                            color="white" if abs(value) > 0.55 else "black")
    colorbar = ax.figure.colorbar(image, ax=ax, shrink=0.85)
    colorbar.set_label(f"{method.title()} correlation (pairwise complete, min n=3)")
    warnings.append("Correlation does not establish causation; missingness is pairwise and sample sizes can differ by cell")
    return frame, {"method": method, "correlation_matrix": matrix.to_dict(), "color_scale": [-1, 1]}


def render_figure(spec, output_dir):
    if not isinstance(spec, dict):
        raise WorkflowError("Figure spec must be a JSON object")
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    name = spec.get("name", "figure")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", name):
        raise WorkflowError("Figure name may contain only letters, numbers, underscore and hyphen")
    frame, source = load_source(spec.get("source"))
    raw_profile = profile_frame(frame, source)
    frame, cleaning = apply_cleaning(frame, spec.get("cleaning"))
    configure_style(spec)
    warnings = list(raw_profile["warnings"])
    chart = spec.get("chart")
    width_mm, height_mm = spec.get("width_mm", 85), spec.get("height_mm", 65)
    if width_mm <= 0 or height_mm <= 0:
        raise WorkflowError("Figure dimensions must be positive")
    fig, ax = plt.subplots(figsize=(width_mm / 25.4, height_mm / 25.4))
    plotters = {"bar": plot_bar, "scatter": plot_scatter, "line": plot_line,
                "hist": plot_hist, "box": plot_box, "correlation": plot_correlation}
    if chart not in plotters:
        raise WorkflowError(f"Unsupported chart {chart}; choose from {sorted(plotters)}")
    plotted, stats = plotters[chart](ax, frame, spec, warnings)
    if chart not in {"bar", "scatter", "line", "hist", "box", "correlation"}:
        raise WorkflowError("No plotter executed")
    if spec.get("title"):
        ax.set_title(spec["title"])
    if spec.get("x_label") and chart not in {"correlation"}:
        ax.set_xlabel(spec["x_label"])
    if spec.get("y_label") and chart not in {"correlation", "bar"}:
        ax.set_ylabel(spec["y_label"])
    if spec.get("log_x") or spec.get("log_y"):
        column = spec.get("x") if spec.get("log_x") else spec.get("y")
        if column and column in plotted and (pd.to_numeric(plotted[column], errors="coerce") <= 0).any():
            raise WorkflowError(f"Log axis requested but {column} contains zero or negative values")
        if spec.get("log_x"):
            ax.set_xscale("log")
        if spec.get("log_y"):
            ax.set_yscale("log")
        if not spec.get("log_note"):
            raise WorkflowError("Log axes require log_note explaining the transformation")
    if spec.get("grid", True):
        ax.grid(axis="y" if chart in {"bar", "box", "hist"} else "both", color="#DDDDDD", linewidth=0.5, alpha=0.7)
        ax.set_axisbelow(True)
    if spec.get("hue") and chart != "correlation":
        ax.legend(title=spec.get("legend_title", spec["hue"]), frameon=False)
    elif chart == "scatter" and (spec.get("identity_line") or spec.get("trendline")):
        ax.legend(frameon=False)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    dpi = spec.get("dpi", 600)
    if dpi < 300:
        raise WorkflowError("PNG export requires dpi >= 300")
    png_path, svg_path, pdf_path = [output_dir / f"{name}.{suffix}" for suffix in ("png", "svg", "pdf")]
    fig.savefig(png_path, dpi=dpi, bbox_inches="tight", facecolor="white", metadata={"Software": "research-figure-audit"})
    fig.savefig(svg_path, bbox_inches="tight", facecolor="white", metadata={"Date": None})
    fig.savefig(pdf_path, bbox_inches="tight", facecolor="white", metadata={"CreationDate": None})
    plt.close(fig)
    used_columns = []
    for key in ("x", "y", "hue"):
        if spec.get(key) and spec[key] in plotted.columns:
            used_columns.append(spec[key])
    used_columns.extend(column for column in spec.get("columns", []) if column in plotted.columns)
    export_columns = ["_source_row"] + list(dict.fromkeys(used_columns))
    if "source_rows" in plotted.columns:
        export_columns.append("source_rows")
    if chart == "bar" and "value" in plotted.columns:
        export_columns = list(dict.fromkeys(export_columns + ["n", "value", "sd", "se", "ci95_half_width", "error_value"]))
    export_columns = [column for column in export_columns if column in plotted.columns]
    plotted_data = plotted[export_columns] if export_columns else plotted
    data_path = output_dir / f"{name}_plot_data.csv"
    plotted_data.to_csv(data_path, index=False)
    stats_path = output_dir / f"{name}_stats.json"
    write_json(stats_path, json_value(stats))
    spec_path = output_dir / f"{name}_spec.json"
    write_json(spec_path, json_value(spec))
    with Image.open(png_path) as image:
        png_info = {"width_px": image.width, "height_px": image.height, "dpi_metadata": list(image.info.get("dpi", []))}
    files = {}
    for path in (png_path, svg_path, pdf_path, data_path, stats_path, spec_path):
        files[path.name] = {"sha256": sha256(path), "bytes": path.stat().st_size}
    error_definition = spec.get("error_definition")
    caption_lines = [
        f"**{spec.get('title', name)}.** Chart type: {chart}.",
        f"Data: {source['path']} (SHA-256 {source['sha256']}).",
        f"Rows: {cleaning['input_rows']} loaded; {cleaning['output_rows']} retained after declared cleaning.",
        f"Encoding: {json.dumps({key: spec.get(key) for key in ('x', 'y', 'hue') if spec.get(key)}, ensure_ascii=False)}.",
        f"Error bars: {error_definition or 'none'}. Sample sizes and group statistics are in {stats_path.name} and {data_path.name}.",
        f"Cleaning: {json.dumps(cleaning['operations'], ensure_ascii=False)}.",
        f"Statistical note: {str(spec.get('statistical_note', 'Descriptive visualization; no inferential significance claim unless separately computed and reported')).rstrip('.')}.",
        f"Export: {width_mm} x {height_mm} mm canvas before tight bounding; PNG {dpi} dpi; SVG and PDF vector versions.",
    ]
    if spec.get("trendline"):
        caption_lines.append(f"Fit lines: {stats.get('linear_fit_scope', 'ordinary least-squares linear fit')}; coefficients are in {stats_path.name}.")
    if spec.get("identity_line"):
        caption_lines.append("Reference line: y=x. Prediction metrics use y minus x; see statistics JSON for MAE, RMSE, R squared and bias.")
    if spec.get("log_note"):
        caption_lines.append(f"Axis transformation: {spec['log_note']}.")
    if spec.get("caption"):
        caption_lines.append(str(spec["caption"]))
    if warnings:
        caption_lines.append("Quality notes: " + " | ".join(dict.fromkeys(warnings)))
    caption_path = output_dir / f"{name}_caption.md"
    caption_path.write_text("\n\n".join(caption_lines) + "\n", encoding="utf-8")
    files[caption_path.name] = {"sha256": sha256(caption_path), "bytes": caption_path.stat().st_size}
    manifest = {
        "manifest_schema_version": VERSION, "synthetic_example": bool(spec.get("synthetic_example", False)),
        "figure": name, "chart": chart, "source": source, "raw_profile": raw_profile,
        "cleaning": cleaning, "encoding": {key: spec.get(key) for key in ("x", "y", "hue", "columns") if spec.get(key)},
        "units": spec.get("units", {}), "analysis": json_value(stats),
        "canvas_mm": [width_mm, height_mm], "png": png_info, "files": files,
        "quality": {"warnings": list(dict.fromkeys(warnings)), "status": "warning" if warnings else "pass"},
        "environment": {"python": platform.python_version(), "pandas": pd.__version__, "numpy": np.__version__, "matplotlib": matplotlib.__version__},
        "reproduce": f"python /skills/weekly-skill/scripts/plot_figure.py --spec {spec_path.name} --output-dir <output-directory>",
    }
    manifest_path = output_dir / f"{name}_figure_manifest.json"
    write_json(manifest_path, manifest)
    return manifest


def validate_case_output(output_dir, case=None, require_figure=False):
    output_dir = Path(output_dir)
    failures, warnings, checks = [], [], []
    result_path = output_dir / "result.json"
    if not result_path.is_file():
        failures.append("Missing result.json")
        result = {}
    else:
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except Exception as exc:
            failures.append(f"Invalid result.json: {exc}")
            result = {}
    for field in ("case_id", "status", "sources", "uncertainty", "change_records"):
        if field not in result:
            failures.append(f"result.json missing required field: {field}")
    if result.get("status") not in {"success", "partial", "unresolved", "refused", "failed"}:
        failures.append("result.json status must be success, partial, unresolved, refused or failed")
    contract = (case or {}).get("output_contract", {})
    required = []
    if isinstance(contract, list):
        required = contract
    elif isinstance(contract, dict):
        if isinstance(contract.get("required"), list):
            required = contract["required"]
        elif isinstance(contract.get("fields"), dict):
            required = list(contract["fields"])
        elif isinstance(contract.get("fields"), list):
            required = contract["fields"]
    for field in required:
        if isinstance(field, str) and field not in result:
            failures.append(f"Original output_contract field missing from result.json: {field}")
    if case and result.get("case_id") and case.get("case_id") and result["case_id"] != case["case_id"]:
        failures.append("case_id differs from input case.json")
    manifests = list(output_dir.rglob("*_figure_manifest.json"))
    if require_figure and not manifests:
        failures.append("No figure manifest found although a figure is required")
    for manifest_path in manifests:
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for filename, record in manifest.get("files", {}).items():
                path = manifest_path.parent / filename
                if not path.is_file():
                    failures.append(f"Missing figure artifact: {path}")
                elif sha256(path) != record.get("sha256"):
                    failures.append(f"Hash mismatch: {path}")
            png_name = f"{manifest.get('figure')}.png"
            png_path = manifest_path.parent / png_name
            if png_path.is_file():
                with Image.open(png_path) as image:
                    dpi = image.info.get("dpi", (0, 0))
                    if not dpi or min(dpi) < 299:
                        failures.append(f"PNG lacks >=300 dpi metadata: {png_path}")
            checks.append({"manifest": str(manifest_path.relative_to(output_dir)), "artifacts_verified": len(manifest.get("files", {}))})
        except Exception as exc:
            failures.append(f"Manifest validation failed for {manifest_path}: {exc}")
    if result.get("status") == "success" and result.get("uncertainty"):
        warnings.append("Success result contains uncertainty entries; confirm they are limitations rather than unresolved required outputs")
    report = {"validation_schema_version": VERSION, "status": "fail" if failures else "pass",
              "failures": failures, "warnings": warnings, "figure_checks": checks}
    return report
