import streamlit as st
import pandas as pd
import os
from fpdf import FPDF
import matplotlib.pyplot as plt
import zipfile, io
import matplotlib
from datetime import datetime

matplotlib.use("Agg")
st.set_page_config(page_title="Receivables & Payables Report", layout="wide")
st.title("📊 Receivables & Payables Generator")

today = datetime.today()

# ---------------- Utility functions ---------------- #
def clean_num(x):
    try:
        if isinstance(x, str) and x.strip().lower() == "pending":
            return x
        return float(str(x).replace(",", "").strip())
    except:
        return x

def indian_format(n):
    """Format numbers in Indian comma style, handle integers & decimals"""
    try:
        n = float(n)
    except:
        return n
    s = f"{n:.2f}" if n % 1 else str(int(n))
    parts = s.split(".")
    s = parts[0]
    if len(s) > 3:
        last3, rest = s[-3:], s[:-3]
        rest = ",".join([rest[max(i - 2, 0):i] for i in range(len(rest), 0, -2)][::-1])
        s = rest + "," + last3
    return s + ("." + parts[1] if len(parts) > 1 and int(parts[1]) else "")

# ---------------- PNG Table Generation ---------------- #
def create_table_image(df, title, path, outstanding, overdue, overdue_rows):
    # Fixed page size (A4 landscape style)
    fig_width, fig_height = 20, max(6, len(df) * 0.5 + 3)
    fig, ax = plt.subplots(figsize=(fig_width, fig_height))
    ax.axis('off')

    headers = [h.upper() for h in df.columns]
    table = ax.table(
        cellText=df.values,
        colLabels=headers,
        loc='center',
        cellLoc='center',
        colColours=['#2F5597'] * len(df.columns)
    )

    # Auto-fit columns
    table.auto_set_column_width(list(range(len(df.columns))))
    table.auto_set_font_size(False)

    # Dynamic font size
    fontsize = 12
    if len(df.columns) > 7:
        fontsize = 10
    if len(df.columns) > 10:
        fontsize = 8
    table.set_fontsize(fontsize)

    # Scale table to fill page
    table.scale(1, 1.8)

    # Style header + TOTAL row
    for (row, col), cell in table.get_celld().items():
        if row == 0:
            cell.set_text_props(color='white', weight='bold')
        elif df.iloc[row - 1, 0] == "TOTAL":
            cell.set_facecolor("#2F5597")
            cell.set_text_props(color='white', weight='bold')

    # 🔴 Overdue rows inside table
    for r in overdue_rows:
        for c in range(len(df.columns)):
            key = (r + 1, c)  # +1 for header row
            if key in table.get_celld():
                table[key].set_text_props(color='red', weight='bold')

    # Title
    plt.title(title, fontsize=18, fontweight='bold', pad=25)

    # Totals in bold red - centered bottom
    plt.figtext(0.5, 0.06,
                f"Overdue (as of {today.strftime('%d-%m-%Y')}): ₹ {indian_format(overdue)}",
                fontsize=14, weight='bold', ha="center", color="red")
    plt.figtext(0.5, 0.02,
                f"Outstanding: ₹ {indian_format(outstanding)}",
                fontsize=14, weight='bold', ha="center", color="red")

    # Save full page
    plt.savefig(path, dpi=200)
    plt.close()

# ---------------- PDF Generation ---------------- #
def generate_summary_pdf(df, title, output_file, overdue_rows):
    pdf = FPDF(orientation="L", unit="mm", format="A4")
    pdf.add_page()
    pdf.set_font("Arial", "B", 12)
    pdf.cell(0, 10, title.upper(), ln=True, align="C")
    pdf.ln(5)

    epw = pdf.w - 20
    base = epw / len(df.columns)
    row_h = 8
    imp = ["buyer name", "suppliers"]

    widths = [base * 2.0 if c.lower() in imp else base * 0.85 for c in df.columns]
    scale = epw / sum(widths)
    widths = [w * scale for w in widths]

    # Header
    pdf.set_fill_color(47, 85, 151)
    pdf.set_text_color(255)
    pdf.set_font("Arial", "B", 10)
    for i, c in enumerate(df.columns):
        pdf.cell(widths[i], row_h, c.upper(), border=1, align="C", fill=True)
    pdf.ln()

    # Body
    for idx, row in df.iterrows():
        is_total = str(row.iloc[0]).strip().upper() == "TOTAL"
        is_overdue = idx in overdue_rows

        if is_total:
            pdf.set_fill_color(47, 85, 151)
            pdf.set_text_color(255)
            pdf.set_font("Arial", "B", 9)
        elif is_overdue:
            pdf.set_fill_color(255)
            pdf.set_text_color(255, 0, 0)
            pdf.set_font("Arial", "B", 9)
        else:
            pdf.set_fill_color(255)
            pdf.set_text_color(0)
            pdf.set_font("Arial", "", 9)

        for i, col in enumerate(df.columns):
            val = clean_num(row[col])
            txt = indian_format(val) if col.lower() in ["receivables", "payables", "paid", "received"] and isinstance(val, (int, float)) else str(row[col])
            align = "R" if any(k in col.lower() for k in ["amount", "paid", "received", "receivable", "payable"]) else "L"
            pdf.cell(widths[i], row_h, txt, border=1, align=align, fill=is_total)
        pdf.ln()
    pdf.output(output_file)

# ---------------- Section Processor ---------------- #
def process_section(df, group_col, selected_cols, output_dir, section_name):
    os.makedirs(output_dir, exist_ok=True)
    image_files, all_rows = [], []
    all_overdue_rows = []  # keep for PDF

    for grp in df[group_col].dropna().unique():
        sub = df[df[group_col] == grp][selected_cols].copy()
        if sub.empty:
            continue

        raw = sub.copy()
        money_col = "receivables" if section_name == "RECEIVABLES" else "payables"
        due_col = next((c for c in raw.columns if "due" in c.lower()), None)
        date_col = next((c for c in raw.columns if c in ["arrival date", "date"]), None)

        raw[money_col] = raw[money_col].apply(lambda x: clean_num(x) if isinstance(clean_num(x), (int, float, str)) else x)
        outstanding = sum(v for v in raw[money_col] if isinstance(v, (int, float)))
        overdue, overdue_rows = 0, []
        if due_col and date_col:
            for idx, val in raw[due_col].items():
                if idx == len(raw) - 1:
                    continue
                d = pd.to_datetime(raw.loc[idx, date_col] if str(val).strip().lower() == "immediate" else val, errors='coerce')
                if pd.notna(d) and d < today:
                    overdue += raw.loc[idx, money_col] if isinstance(raw.loc[idx, money_col], (int, float)) else 0
                    overdue_rows.append(idx)

        # --- Ensure TOTAL row always last ---
        totals = {col: "" for col in raw.columns}
        totals[group_col] = "TOTAL"
        if money_col in raw.columns:
            totals[money_col] = sum(v for v in raw[money_col] if isinstance(v, (int, float)))

        raw = raw[raw[group_col].str.upper() != "TOTAL"]
        raw = pd.concat([raw, pd.DataFrame([totals])], ignore_index=True)

        # --- Format values ---
        for c in raw.columns:
            if "date" in c.lower():
                raw[c] = raw[c].apply(lambda x: x if str(x).strip().lower() == "immediate"
                                      else (pd.to_datetime(x, errors='coerce').strftime('%d-%m-%Y')
                                            if pd.notna(pd.to_datetime(x, errors='coerce')) else ""))
            elif c.lower() in ["receivables", "payables", "paid", "received"]:
                raw[c] = raw[c].apply(lambda x: indian_format(x) if isinstance(x, (int, float)) else x)
            else:
                raw[c] = raw[c].astype(str).str.upper()

        all_rows.append(raw)
        all_overdue_rows.extend(overdue_rows)
        img = os.path.join(output_dir, f"{grp}.png")
        create_table_image(raw, f"{section_name} - {grp.upper()}", img, outstanding, overdue, overdue_rows)
        image_files.append(img)

    combined = pd.concat(all_rows) if all_rows else pd.DataFrame()
    pdf_path = os.path.join(output_dir, f"{section_name}_SUMMARY.pdf")
    if not combined.empty:
        generate_summary_pdf(combined, f"{section_name} SUMMARY", pdf_path, all_overdue_rows)

    return image_files, pdf_path

# ---------------- Streamlit Interface ---------------- #
uploaded_file = st.file_uploader("📂 Upload Excel File", type=["xlsx"])
if uploaded_file:
    df = pd.read_excel(uploaded_file, usecols="A:N", header=1)
    df.columns = df.columns.str.strip().str.lower()

    # Forward-fill merged SAQPS
    if 'saqps' in df.columns:
        df['saqps'] = df['saqps'].fillna(method='ffill')

    df.fillna("", inplace=True)

    idx_recv = df[df.iloc[:, 2].astype(str).str.contains("total material receivable", case=False)].index.min()
    idx_pay = df[df.iloc[:, 11].astype(str).str.contains("total material payable", case=False)].index.min()
    cutoff = min([i for i in [idx_recv, idx_pay] if pd.notna(i)], default=len(df))
    df = df.iloc[:cutoff]

    recv = df[df["buyer name"].astype(str).str.strip() != ""]
    pay = df[df["suppliers"].astype(str).str.strip() != ""]

    all_cols = df.columns.tolist()
    default_recv = [c for c in ["saqps", "invoice", "buyer name", "arrival date", "receivables", "duedate", "received"] if c in all_cols]
    default_pay = [c for c in ["saqps", "date", "pur invoice", "payables", "pur duedate", "suppliers", "paid"] if c in all_cols]

    st.success("✅ File uploaded successfully")
    sel_r = st.multiselect("Select Receivables Columns", all_cols, default=default_recv)
    sel_p = st.multiselect("Select Payables Columns", all_cols, default=default_pay)

    if st.button("Generate Reports"):
        with st.spinner("Processing..."):
            recv_pngs, recv_pdf = process_section(recv, "buyer name", sel_r, "output/receivables", "RECEIVABLES")
            pay_pngs, pay_pdf = process_section(pay, "suppliers", sel_p, "output/payables", "PAYABLES")

            zip_buf = io.BytesIO()
            with zipfile.ZipFile(zip_buf, "w", zipfile.ZIP_DEFLATED) as zipf:
                for f in recv_pngs + pay_pngs:
                    zipf.write(f, arcname=os.path.join("receivables" if f in recv_pngs else "payables", os.path.basename(f)))
                if recv_pdf: zipf.write(recv_pdf, arcname=os.path.basename(recv_pdf))
                if pay_pdf: zipf.write(pay_pdf, arcname=os.path.basename(pay_pdf))

            zip_buf.seek(0)

        st.success("🎉 Reports generated!")
        st.download_button("⬇️ Download All Reports", data=zip_buf,
                           file_name="Receivables_Payables_Reports.zip", mime="application/zip")
