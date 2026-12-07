"""Optional privacy-safe dashboard: streamlit run dashboard.py"""
from pathlib import Path
import json
import streamlit as st

REPORT = Path("data/clean/cleaning_report.json")
st.set_page_config(page_title="Day 7 — CSV cleaning", layout="centered")
st.title("Day 7 — Автоматическая очистка данных")
if not REPORT.exists():
    st.warning("Сначала запустите: python clean_sales.py")
else:
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    total = report["input"]
    rejected = report["duplicates"] + report["quarantine"]
    st.metric("Доля отклонённых строк", f"{report['rejected_share']:.1%}")
    st.write(f"Принято: **{report['clean']:,}**")
    st.write(f"Карантин: **{report['quarantine']:,}**")
    st.write(f"Дубли: **{report['duplicates']:,}**")
    st.write(f"Всего входных строк: **{total:,}**")
    st.success("Баланс строк соблюдён" if report["balance_check"] else "Ошибка баланса строк")
    st.subheader("Причины")
    st.json(report["reason_counts"])
    st.download_button("Скачать JSON-отчёт", data=REPORT.read_bytes(),
                       file_name="cleaning_report.json", mime="application/json")
    st.caption("Личные данные и содержимое строк в dashboard не отображаются.")
