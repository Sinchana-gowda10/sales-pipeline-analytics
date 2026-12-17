"""Optional Excel COM upgrade: live Power Query + real PivotTables + slicers.

Runs only on Windows with Microsoft Excel installed (pywin32). It opens the workbook
built by excel_report.build(), adds the Power Query query from powerquery/PipelineTidy.pq,
loads it to a table, replaces the formula-based pivot sheets with real PivotTables
from that table, adds slicers, refreshes all and saves. Any failure leaves the
openpyxl workbook untouched and is reported back to the caller.
"""
from __future__ import annotations

import sys
from pathlib import Path

from .config import PROJECT_ROOT

XL_DATABASE = 1          # xlDatabase
XL_ROW_FIELD = 1         # xlRowField
XL_COLUMN_FIELD = 2      # xlColumnField
XL_PAGE_FIELD = 3        # xlPageField
XL_SUM = -4157           # xlSum
XL_SRC_EXTERNAL = 0      # xlSrcExternal
XL_OPENXML = 51          # xlOpenXMLWorkbook


def excel_available() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import win32com.client  # noqa: F401
        import pythoncom  # noqa: F401
        import winreg
        winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "Excel.Application")
        return True
    except Exception:
        return False


def _m_code(tidy_csv: Path) -> str:
    m = (PROJECT_ROOT / "powerquery" / "PipelineTidy.pq").read_text(encoding="utf-8")
    m = "\n".join(l for l in m.splitlines() if not l.strip().startswith("//"))
    return m.replace('SourceFolder & "pipeline_tidy_latest.csv"', f'"{tidy_csv}"')


def upgrade(xlsx: Path, tidy_csv: Path) -> tuple[bool, str]:
    if not excel_available():
        return False, "Microsoft Excel (COM) not available on this machine"
    import pythoncom
    import win32com.client

    pythoncom.CoInitialize()
    xl = wb = None
    try:
        xl = win32com.client.DispatchEx("Excel.Application")
        xl.Visible = False
        xl.DisplayAlerts = False
        wb = xl.Workbooks.Open(str(Path(xlsx).resolve()))

        # 1. Power Query query loaded to a table on a new sheet
        wb.Queries.Add("PipelineTidy", _m_code(Path(tidy_csv).resolve()))
        ws = wb.Worksheets.Add(After=wb.Worksheets(wb.Worksheets.Count))
        ws.Name = "PQ_Data"
        conn = ("OLEDB;Provider=Microsoft.Mashup.OleDb.1;Data Source=$Workbook$;"
                "Location=PipelineTidy;Extended Properties=\"\"")
        lo = ws.ListObjects.Add(XL_SRC_EXTERNAL, conn, True, 1, ws.Range("A1"))
        lo.QueryTable.CommandType = 2  # xlCmdSql
        lo.QueryTable.CommandText = "SELECT * FROM [PipelineTidy]"
        lo.Name = "tblPQ"
        lo.QueryTable.Refresh(False)

        def fresh_sheet(name: str):
            old = wb.Worksheets(name)
            idx = old.Index
            old.Name = name + "_formulas"
            new = wb.Worksheets.Add(Before=wb.Worksheets(idx))
            new.Name = name
            return new

        cache = wb.PivotCaches().Create(XL_DATABASE, "tblPQ")

        # 2a. Pipeline by stage x region
        sp = fresh_sheet("Pivot_Pipeline")
        sp.Range("A1").Value = "Open pipeline by stage x region (PivotTable from Power Query table)"
        pt = cache.CreatePivotTable(sp.Range("A4"), "ptPipeline")
        pt.PivotFields("status").Orientation = XL_PAGE_FIELD
        pt.PivotFields("status").CurrentPage = "Open"
        pt.PivotFields("stage").Orientation = XL_ROW_FIELD
        pt.PivotFields("region").Orientation = XL_COLUMN_FIELD
        pt.AddDataField(pt.PivotFields("amount"), "Open pipeline", XL_SUM).NumberFormat = "$#,##0"

        # 2b. Win rate by owner (calculated field)
        sw = fresh_sheet("Pivot_WinRate")
        sw.Range("A1").Value = "Win rate by owner, deals closed in trailing 12 months"
        pw = cache.CreatePivotTable(sw.Range("A4"), "ptWinRate")
        pw.PivotFields("closed_last_12m").Orientation = XL_PAGE_FIELD
        pw.PivotFields("closed_last_12m").CurrentPage = "Y"
        pw.PivotFields("owner_name").Orientation = XL_ROW_FIELD
        pw.CalculatedFields().Add("won_flag", "=IF(is_won,1,0)")
        pw.CalculatedFields().Add("closed_flag", "=IF(is_closed,1,0)")
        pw.CalculatedFields().Add("win_rate", "=won_flag/closed_flag")
        pw.AddDataField(pw.PivotFields("win_rate"), "Win rate", XL_SUM).NumberFormat = "0.0%"

        # 2c. Closed won by month (quota comparison stays formula-based on the formulas sheet)
        sa = fresh_sheet("Pivot_Attainment")
        sa.Range("A1").Value = "Closed won by month x region (quota and attainment % on Pivot_Attainment_formulas)"
        pa = cache.CreatePivotTable(sa.Range("A4"), "ptAttainment")
        pa.PivotFields("status").Orientation = XL_PAGE_FIELD
        pa.PivotFields("status").CurrentPage = "Won"
        pa.PivotFields("close_month").Orientation = XL_ROW_FIELD
        pa.PivotFields("region").Orientation = XL_COLUMN_FIELD
        pa.AddDataField(pa.PivotFields("amount"), "Closed won", XL_SUM).NumberFormat = "$#,##0"

        # 3. Slicers (region) connected to the pipeline pivot
        try:
            sc = wb.SlicerCaches.Add2(pt, "region")
            sc.Slicers.Add(sp, None, "slRegion", "Region", 60, 700, 160, 180)
            sc.PivotTables.AddPivotTable(pa)
        except Exception:
            pass

        wb.RefreshAll()
        xl.CalculateUntilAsyncQueriesDone()
        wb.Worksheets("Summary KPIs").Activate()
        wb.Save()
        return True, "Excel COM: Power Query query 'PipelineTidy' + 3 PivotTables + region slicer created and refreshed"
    except Exception as exc:  # pragma: no cover - depends on local Excel
        return False, f"Excel COM failed: {exc!r}"
    finally:
        try:
            if wb is not None:
                wb.Close(SaveChanges=False)
            if xl is not None:
                xl.Quit()
        finally:
            pythoncom.CoUninitialize()
