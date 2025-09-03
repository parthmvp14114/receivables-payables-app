import streamlit as st
import pandas as pd
import os
from fpdf import FPDF
import zipfile
import io
from babel.numbers import format_currency
from PyPDF2 import PdfMerger
from textwrap import wrap

# PDF landscape layout class
class PDF(FPDF):
    def __init__(self):
        super().__init__(orientation='L', unit='mm', format='A4')
        self.set_auto_page_break(auto=True, margin=10)

    def header(self):
        self.set_font("Arial", "B", 12)
        self.cell(0, 10, "RECEIVABLES & PAYABLES REPORT", 0, 1, "C")

    def footer(self):
        self.set_y(-15)
        self.set_font("Arial", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", 0, 0, "C")


def format_cells(df):
    for col in df.columns:
        if "date" in col:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.strftime("%d-%m-%Y")
        elif df[col].dtype in ["float64", "int64"]:
            df[col] = df[col].apply(lambda x: f"Rs. {x:,.2f}")
        else:
            df[col] = df[col].astype(str).str.upper()
    return df


def create_pdf(df, title, path):
    pdf = PDF()
    pdf.add_page()
    pdf.set_font("Arial", size=8)

    col_widths = [max(pdf.get_string_width(str(val)) for val in df[col].astype(str)) + 5 for col in df.columns]
    headers = [col.upper() for col in df.columns]
    col_widths = [max(width, pdf.get_string_width(header) + 5) for width, header in zip(col_widths, headers)]
    row_height = 5

    # Header
    pdf.set_fill_color(47, 85, 151)
    pdf.set_text_color(255)
    for i, header in enumerate(headers):
        pdf.cell(col_widths[i], row_height, header, 1, 0, 'C', fill=True)
    pdf.ln()
    pdf.set_text_color(0)

    # Rows
    for _, row in df.iterrows():
        lines = [wrap(str(row[col]), int(col_widths[i] / 2)) for i, col in enumerate(df.columns)]
        max_lines = max(len(cell) for cell in lines)
        for l in range(max_lines):
            for i, cell in enumerate(lines):
                pdf.cell(col_widths[i], row_height, cell[l] if l < len(cell) else '', 1)
            pdf.ln()


def process_and_merge_pdf(df, group_col, selected_cols, output_dir, report_name):
    os.makedirs(output_dir, exist_ok=True)
    files = []
    groups = df[group_col].dropna().unique()
    for group in groups:
        group_df = df[df[group_col] == group][selected_cols].copy()
        if group_df.empty:
            continue
        group_df = format_cells(group_df)
        safe = str(group).replace('/', '_').strip().upper()
        fpath = os.path.join(output_dir, f"{safe}.pdf")
        create_pdf(group_df, group, fpath)
        files.append(fpath)

    merger = PdfMerger()
    for f in files:
        merger.append(f)
    merged_path = os.path.join(output_dir, f"{report_name}_Merged.pdf")
    merger.write(merged_path)
    merger.close()

    return merged_path, files


# Streamlit app
st.set_page_config(page_title="Receivables & Payables Automation", layout="wide")
st.title("📊 Receivables & Payables Report Generator")
uploaded_file = st.file_uploader("📂 Upload Excel File", type=["xlsx"])

if uploaded_file:
    df = pd.read_excel(uploaded_file, usecols="A:N", header=1)
    df.columns = df.columns.str.strip().str.lower()
    df.fillna("", inplace=True)

    idx_recv = df[df.iloc[:, 2].astype(str).str.contains("total material receivable", case=False)].index.min()
    idx_pay = df[df.iloc[:, 11].astype(str).str.contains("total material payable", case=False)].index.min()
    cutoff = min([i for i in [idx_recv, idx_pay] if pd.notna(i)], default=len(df))
    df = df.iloc[:cutoff]

    df_recv = df[df["buyer name"].astype(str).str.strip() != ""]
    df_pay = df[df["suppliers"].astype(str).str.strip() != ""]

    st.success("✅ File uploaded and processed.")
    st.dataframe(df.head())

    all_cols = df.columns.tolist()
    recv_default = [c for c in ["saqps", "invoice", "buyer name", "arrival date", "receivables", "duedate", "received"] if c in all_cols]
    pay_default = [c for c in ["saqps", "date", "pur invoice", "payables", "pur duedate", "suppliers", "paid"] if c in all_cols]

    sel_recv = st.multiselect("Select columns for Receivables", all_cols, default=recv_default)
    sel_pay = st.multiselect("Select columns for Payables", all_cols, default=pay_default)

    if st.button("⚡ Generate Reports"):
        with st.spinner("Generating PDFs..."):
            recv_merged, recv_individuals = process_and_merge_pdf(df_recv, "buyer name", sel_recv, "output/receivables", "RECEIVABLES")
            pay_merged, pay_individuals = process_and_merge_pdf(df_pay, "suppliers", sel_pay, "output/payables", "PAYABLES")

            zip_buffer = io.BytesIO()
            with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zipf:
                zipf.write(recv_merged, arcname=os.path.basename(recv_merged))
                zipf.write(pay_merged, arcname=os.path.basename(pay_merged))
                for f in recv_individuals + pay_individuals:
                    zipf.write(f, arcname=os.path.basename(f))
            zip_buffer.seek(0)

        st.success("🎉 All Reports Generated Successfully!")
        st.download_button("⬇️ Download All Reports (ZIP)", data=zip_buffer, file_name="Receivables_Payables_Reports.zip", mime="application/zip")
